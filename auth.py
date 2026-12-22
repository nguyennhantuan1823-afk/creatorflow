"""Tài khoản, phân quyền (quản trị viên / người dùng) và kho lưu tài khoản.

Kho lưu có hai kiểu, tự chọn theo cấu hình:
  - Google Sheets (bền vững, miễn phí): khi có cấu hình `gsheets` trong Streamlit Secrets hoặc biến môi trường.
  - SQLite trên máy chủ (tạm thời): mặc định khi chưa cấu hình.
Mật khẩu luôn được băm bằng scrypt; không bao giờ lưu mật khẩu gốc."""
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import string
import threading
import time
from contextlib import contextmanager
from datetime import datetime

import db

N, R, P = 2 ** 14, 8, 1
MAX_FAILS = 5
LOCK_SECONDS = 300
EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
WEAK = {"12345678", "123456789", "1234567890", "password", "matkhau123", "qwerty123", "11111111", "abc12345"}
ROLES = ("admin", "user")
STATUSES = ("active", "disabled")
USER_HEADER = ["id", "email", "name", "pwd_hash", "role", "status", "created_at", "last_login"]
LOG_HEADER = ["time", "actor", "action", "target", "detail"]
SET_HEADER = ["key", "value"]
GENERIC = "Email hoặc mật khẩu chưa đúng."
STORE_DOWN = ("Không kết nối được kho lưu tài khoản. Hãy thử lại sau ít phút, "
              "hoặc dùng thử không cần tài khoản.")


class StorageError(Exception):
    """Kho lưu tài khoản (Google Sheets hoặc SQLite) không dùng được."""


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# ---------------------------------------------------------------- băm mật khẩu
def _hash(password, salt=None):
    salt = salt or secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=N, r=R, p=P, dklen=32)
    return f"scrypt${N}${R}${P}${salt.hex()}${dk.hex()}"


def _verify(password, stored):
    try:
        _, n, r, p, salt, dk = stored.split("$")
        calc = hashlib.scrypt(password.encode("utf-8"), salt=bytes.fromhex(salt), n=int(n), r=int(r), p=int(p), dklen=32)
        return hmac.compare_digest(calc.hex(), dk)
    except Exception:
        return False


_DUMMY = None


def _dummy_verify(password):
    """Tốn thời gian tương đương khi email không tồn tại, tránh lộ email nào đã đăng ký qua độ trễ."""
    global _DUMMY
    if _DUMMY is None:
        _DUMMY = _hash("dummy-password")
    _verify(password, _DUMMY)


def norm_email(email):
    return (email or "").strip().lower()


def password_errors(pw, email=""):
    errs = []
    if len(pw or "") < 8:
        errs.append("Mật khẩu cần ít nhất 8 ký tự.")
    elif len(pw) > 128:
        errs.append("Mật khẩu tối đa 128 ký tự.")
    else:
        if not (re.search(r"[A-Za-z]", pw) and re.search(r"\d", pw)):
            errs.append("Mật khẩu cần có cả chữ và số.")
        if pw.lower() in WEAK or pw.lower() == norm_email(email):
            errs.append("Mật khẩu quá dễ đoán, hãy chọn mật khẩu khác.")
    return errs


def temp_password():
    """Mật khẩu tạm 10 ký tự, luôn có cả chữ và số."""
    letters, digits = string.ascii_letters, string.digits
    chars = [secrets.choice(letters) for _ in range(6)] + [secrets.choice(digits) for _ in range(3)] + [secrets.choice(letters)]
    secrets.SystemRandom().shuffle(chars)
    return "".join(chars)


# ---------------------------------------------------------------- cấu hình
def _secret(name, default=None):
    try:
        import streamlit as st
        return st.secrets.get(name, default)
    except Exception:
        return default


def admin_emails():
    """Email quản trị viên cố định, khai báo trong Secrets (admin_emails) hoặc biến môi trường."""
    raw = _secret("admin_emails") or os.environ.get("CREATORFLOW_ADMIN_EMAILS", "")
    items = re.split(r"[,;\s]+", raw) if isinstance(raw, str) else list(raw or [])
    return {norm_email(x) for x in items if x}


def _sheet_id(value):
    m = re.search(r"/d/([A-Za-z0-9_\-]+)", value or "")
    return m.group(1) if m else (value or "").strip()


def sheets_config():
    """Trả về (sheet_id, thông tin service account) nếu đã cấu hình Google Sheets, ngược lại None."""
    sheet_id, info = None, None
    g = _secret("gsheets")
    if g:
        sheet_id = g.get("sheet_id")
        sj, sa = g.get("service_account_json"), g.get("service_account")
        if sj:
            info = json.loads(sj) if isinstance(sj, str) else dict(sj)
        elif sa:
            info = dict(sa)
    sheet_id = sheet_id or os.environ.get("CREATORFLOW_GSHEET_ID")
    env_sa = os.environ.get("CREATORFLOW_GSHEET_SA")
    if not info and env_sa:
        info = json.load(open(env_sa, encoding="utf-8")) if os.path.exists(env_sa) else json.loads(env_sa)
    if sheet_id and info:
        return _sheet_id(sheet_id), info
    return None


# ---------------------------------------------------------------- kho SQLite (mặc định)
class LocalStore:
    name = "Máy chủ (SQLite, tạm thời)"
    persistent = False

    def __init__(self, path=None):
        self.path = path

    @contextmanager
    def _c(self):
        path = self.path or (db.DATA_DIR / "users.db")
        os.makedirs(os.path.dirname(str(path)), exist_ok=True)
        c = sqlite3.connect(path)
        c.row_factory = sqlite3.Row
        try:
            c.executescript("""
CREATE TABLE IF NOT EXISTS users(
    id INTEGER PRIMARY KEY AUTOINCREMENT, email TEXT NOT NULL UNIQUE, name TEXT NOT NULL, pwd TEXT NOT NULL,
    created_at TEXT NOT NULL, last_login TEXT, fail_count INTEGER NOT NULL DEFAULT 0, locked_until REAL NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS logs(id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, actor TEXT, action TEXT, target TEXT, detail TEXT);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);""")
            cols = {r["name"] for r in c.execute("PRAGMA table_info(users)")}
            if "role" not in cols:
                c.execute("ALTER TABLE users ADD COLUMN role TEXT NOT NULL DEFAULT 'user'")
            if "status" not in cols:
                c.execute("ALTER TABLE users ADD COLUMN status TEXT NOT NULL DEFAULT 'active'")
            yield c
            c.commit()
        except sqlite3.Error as e:
            c.rollback()
            raise StorageError(str(e))
        finally:
            c.close()

    @staticmethod
    def _row(r):
        return {"id": int(r["id"]), "email": r["email"], "name": r["name"], "pwd_hash": r["pwd"], "role": r["role"] or "user",
                "status": r["status"] or "active", "created_at": r["created_at"], "last_login": r["last_login"] or ""}

    def users(self):
        with self._c() as c:
            return [self._row(r) for r in c.execute("SELECT * FROM users ORDER BY id")]

    def get(self, uid):
        with self._c() as c:
            r = c.execute("SELECT * FROM users WHERE id=?", (int(uid),)).fetchone()
        return self._row(r) if r else None

    def get_by_email(self, email):
        with self._c() as c:
            r = c.execute("SELECT * FROM users WHERE lower(email)=lower(?)", (email,)).fetchone()
        return self._row(r) if r else None

    def add(self, row):
        try:
            with self._c() as c:
                cur = c.execute("INSERT INTO users(email,name,pwd,role,status,created_at,last_login) VALUES(?,?,?,?,?,?,?)",
                                (row["email"], row["name"], row["pwd_hash"], row["role"], row["status"], row["created_at"],
                                 row.get("last_login", "")))
                return cur.lastrowid
        except StorageError as e:
            if "UNIQUE" in str(e):
                raise ValueError("duplicate")
            raise

    def update(self, uid, **f):
        m = {"name": "name", "pwd_hash": "pwd", "role": "role", "status": "status", "last_login": "last_login"}
        sets = [(m[k], v) for k, v in f.items() if k in m]
        if not sets:
            return
        with self._c() as c:
            c.execute(f"UPDATE users SET {','.join(k + '=?' for k, _ in sets)} WHERE id=?", [v for _, v in sets] + [int(uid)])

    def delete(self, uid):
        with self._c() as c:
            c.execute("DELETE FROM users WHERE id=?", (int(uid),))

    def log(self, actor, action, target="", detail=""):
        with self._c() as c:
            c.execute("INSERT INTO logs(ts,actor,action,target,detail) VALUES(?,?,?,?,?)", (now(), actor, action, target, detail))

    def logs(self, limit=300):
        with self._c() as c:
            rows = c.execute("SELECT ts,actor,action,target,detail FROM logs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(zip(LOG_HEADER, tuple(r))) for r in rows]

    def get_setting(self, key, default=None):
        with self._c() as c:
            r = c.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return r["value"] if r else default

    def set_setting(self, key, value):
        with self._c() as c:
            c.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, str(value)))

    def health(self):
        t = time.time()
        try:
            n = len(self.users())
            return {"ok": True, "name": self.name, "detail": f"Đọc được {n} tài khoản", "latency_ms": int((time.time() - t) * 1000)}
        except Exception as e:
            return {"ok": False, "name": self.name, "detail": str(e)[:300], "latency_ms": 0}


# ---------------------------------------------------------------- kho Google Sheets
class SheetsStore:
    """Mỗi bảng dữ liệu là một tab: users, logs, settings. Có bộ nhớ đệm để tiết kiệm hạn mức API (60 lần đọc/phút)."""
    name = "Google Sheets"
    persistent = True

    def __init__(self, spreadsheet, ttl=20):
        self.sh = spreadsheet
        self.ttl = ttl
        self._lock = threading.RLock()
        self._ws_cache = {}
        self._cache = {}

    def _ws(self, title, header):
        if title in self._ws_cache:
            return self._ws_cache[title]
        import gspread
        try:
            try:
                ws = self.sh.worksheet(title)
            except gspread.exceptions.WorksheetNotFound:
                ws = self.sh.add_worksheet(title=title, rows=1000, cols=max(len(header), 8))
            vals = ws.get_all_values()
            if not vals or not any(vals[0]):
                ws.append_row(header, value_input_option="RAW")
            elif [x.strip() for x in vals[0][:len(header)]] != header:
                raise StorageError(f"Tab '{title}' trong Google Sheet có dòng tiêu đề không đúng. Cần: {', '.join(header)}")
        except StorageError:
            raise
        except Exception as e:
            raise StorageError(f"Google Sheets: {e}")
        self._ws_cache[title] = ws
        return ws

    def _read(self, title, header, fresh=False):
        with self._lock:
            c = self._cache.get(title)
            if c and not fresh and time.time() - c[0] < self.ttl:
                return c[1]
            ws = self._ws(title, header)
            try:
                vals = ws.get_all_values()
            except Exception as e:
                raise StorageError(f"Google Sheets: {e}")
            rows = []
            for i, r in enumerate(vals[1:], start=2):
                if not any(str(x).strip() for x in r):
                    continue
                r = list(r) + [""] * (len(header) - len(r))
                d = dict(zip(header, r[:len(header)]))
                d["_row"] = i
                rows.append(d)
            self._cache[title] = (time.time(), rows)
            return rows

    def _invalidate(self, title):
        self._cache.pop(title, None)

    @staticmethod
    def _user(d):
        return {"id": int(d["id"]), "email": d["email"], "name": d["name"], "pwd_hash": d["pwd_hash"],
                "role": d["role"] or "user", "status": d["status"] or "active", "created_at": d["created_at"],
                "last_login": d["last_login"] or ""}

    def users(self):
        return [self._user(d) for d in self._read("users", USER_HEADER)]

    def get(self, uid):
        return next((u for u in self.users() if str(u["id"]) == str(uid)), None)

    def get_by_email(self, email):
        e = norm_email(email)
        return next((u for u in self.users() if u["email"].lower() == e), None)

    def add(self, row):
        with self._lock:
            rows = self._read("users", USER_HEADER, fresh=True)
            if any(r["email"].lower() == row["email"].lower() for r in rows):
                raise ValueError("duplicate")
            new_id = max([int(r["id"] or 0) for r in rows] + [0]) + 1
            ws = self._ws("users", USER_HEADER)
            try:
                ws.append_row([str(new_id), row["email"], row["name"], row["pwd_hash"], row["role"], row["status"],
                               row["created_at"], row.get("last_login", "")], value_input_option="RAW")
            except Exception as e:
                raise StorageError(f"Google Sheets: {e}")
            self._invalidate("users")
            return new_id

    def update(self, uid, **f):
        with self._lock:
            rows = self._read("users", USER_HEADER, fresh=True)
            r = next((x for x in rows if str(x["id"]) == str(uid)), None)
            if not r:
                raise KeyError(uid)
            for k, v in f.items():
                if k in USER_HEADER and k != "id":
                    r[k] = str(v)
            ws = self._ws("users", USER_HEADER)
            last = chr(64 + len(USER_HEADER))
            try:
                ws.batch_update([{"range": f"A{r['_row']}:{last}{r['_row']}", "values": [[r.get(h, "") for h in USER_HEADER]]}],
                                value_input_option="RAW")
            except Exception as e:
                raise StorageError(f"Google Sheets: {e}")
            self._invalidate("users")

    def delete(self, uid):
        with self._lock:
            rows = self._read("users", USER_HEADER, fresh=True)
            r = next((x for x in rows if str(x["id"]) == str(uid)), None)
            if not r:
                return
            try:
                self._ws("users", USER_HEADER).delete_rows(r["_row"])
            except Exception as e:
                raise StorageError(f"Google Sheets: {e}")
            self._invalidate("users")

    def log(self, actor, action, target="", detail=""):
        with self._lock:
            ws = self._ws("logs", LOG_HEADER)
            try:
                ws.append_row([now(), actor, action, target, detail], value_input_option="RAW")
            except Exception as e:
                raise StorageError(f"Google Sheets: {e}")
            self._invalidate("logs")

    def logs(self, limit=300):
        rows = self._read("logs", LOG_HEADER)
        return [{k: r[k] for k in LOG_HEADER} for r in reversed(rows[-limit:])]

    def get_setting(self, key, default=None):
        for r in self._read("settings", SET_HEADER):
            if r["key"] == key:
                return r["value"]
        return default

    def set_setting(self, key, value):
        with self._lock:
            rows = self._read("settings", SET_HEADER, fresh=True)
            ws = self._ws("settings", SET_HEADER)
            r = next((x for x in rows if x["key"] == key), None)
            try:
                if r:
                    ws.batch_update([{"range": f"A{r['_row']}:B{r['_row']}", "values": [[key, str(value)]]}], value_input_option="RAW")
                else:
                    ws.append_row([key, str(value)], value_input_option="RAW")
            except Exception as e:
                raise StorageError(f"Google Sheets: {e}")
            self._invalidate("settings")

    def health(self):
        t = time.time()
        try:
            n = len(self._read("users", USER_HEADER, fresh=True))
            self._read("logs", LOG_HEADER, fresh=True)
            self._read("settings", SET_HEADER, fresh=True)
            return {"ok": True, "name": f"{self.name} · {getattr(self.sh, 'title', '')}", "detail": f"Đọc được {n} tài khoản",
                    "latency_ms": int((time.time() - t) * 1000)}
        except Exception as e:
            return {"ok": False, "name": self.name, "detail": str(e)[:300], "latency_ms": 0}


# ---------------------------------------------------------------- chọn kho
_STORE = None
_STORE_LOCK = threading.Lock()


def get_store():
    global _STORE
    if _STORE is not None:
        return _STORE
    with _STORE_LOCK:
        if _STORE is None:
            cfg = sheets_config()
            if cfg:
                try:
                    import gspread
                    gc = gspread.service_account_from_dict(cfg[1])
                    _STORE = SheetsStore(gc.open_by_key(cfg[0]))
                except Exception as e:
                    raise StorageError(f"Không mở được Google Sheet: {e}")
            else:
                _STORE = LocalStore()
    return _STORE


def set_store(store):
    """Dùng trong kiểm thử hoặc khi muốn ép một kho cụ thể."""
    global _STORE
    _STORE = store
    _FAILS.clear()


# ---------------------------------------------------------------- khóa tạm khi nhập sai (lưu trong bộ nhớ)
_FAILS = {}


def _locked_minutes(email):
    f = _FAILS.get(email)
    if f and f[1] > time.time():
        return int((f[1] - time.time()) // 60) + 1
    return 0


def _register_fail(email):
    cnt, _ = _FAILS.get(email, (0, 0))
    cnt += 1
    _FAILS[email] = (0, time.time() + LOCK_SECONDS) if cnt >= MAX_FAILS else (cnt, 0)


def is_locked(email):
    return _locked_minutes(norm_email(email)) > 0


# ---------------------------------------------------------------- vai trò
def effective_role(row):
    return "admin" if (row["role"] == "admin" or row["email"].lower() in admin_emails()) else "user"


def _must_key(uid):
    return f"must_change:{int(uid)}"


def _set_must_change(store, uid, on):
    """Đánh dấu tài khoản phải đổi mật khẩu ở lần đăng nhập tới (sau khi dùng mật khẩu tạm)."""
    try:
        store.set_setting(_must_key(uid), "1" if on else "0")
    except Exception:
        pass


def must_change(uid):
    try:
        return get_store().get_setting(_must_key(uid), "0") == "1"
    except Exception:
        return False


def _public(row):
    return {"id": int(row["id"]), "email": row["email"], "name": row["name"], "role": effective_role(row),
            "created_at": row["created_at"], "guest": False}


def _safe_log(store, actor, action, target="", detail=""):
    try:
        store.log(actor, action, target, detail)
    except Exception:
        pass


# ---------------------------------------------------------------- đăng ký, đăng nhập
def registration_open():
    try:
        return get_store().get_setting("registration_open", "1") != "0"
    except Exception:
        return True


def announcement():
    try:
        return (get_store().get_setting("announcement", "") or "").strip()
    except Exception:
        return ""


def register(name, email, pw, pw2):
    name = (name or "").strip()
    email = norm_email(email)
    if not (2 <= len(name) <= 40):
        return None, "Tên hiển thị cần từ 2 đến 40 ký tự."
    if len(email) > 254 or not EMAIL_RE.match(email):
        return None, "Email chưa đúng định dạng, ví dụ ten@email.com."
    errs = password_errors(pw, email)
    if errs:
        return None, errs[0]
    if pw != pw2:
        return None, "Hai lần nhập mật khẩu chưa giống nhau."
    try:
        store = get_store()
        if not registration_open() and email not in admin_emails():
            return None, "Hệ thống đang tạm đóng đăng ký tài khoản mới. Bạn có thể dùng thử không cần tài khoản."
        role = "admin" if email in admin_emails() else "user"
        try:
            uid = store.add({"email": email, "name": name, "pwd_hash": _hash(pw), "role": role, "status": "active",
                             "created_at": now(), "last_login": now()})
        except ValueError:
            return None, "Email này đã có tài khoản. Hãy chuyển sang Đăng nhập."
        _safe_log(store, email, "register", email, f"role={role}")
        return _public(store.get(uid)), None
    except StorageError:
        return None, STORE_DOWN


def login(email, pw):
    email = norm_email(email)
    if not email or not pw:
        return None, "Nhập email và mật khẩu."
    mins = _locked_minutes(email)
    if mins:
        return None, f"Nhập sai quá nhiều lần. Thử lại sau khoảng {mins} phút."
    try:
        store = get_store()
        row = store.get_by_email(email)
        if not row:
            _dummy_verify(pw)
            return None, GENERIC
        if not _verify(pw, row["pwd_hash"]):
            _register_fail(email)
            return None, GENERIC
        if row["status"] == "disabled" and email not in admin_emails():
            return None, "Tài khoản này đã bị khóa. Hãy liên hệ quản trị viên."
        _FAILS.pop(email, None)
        store.update(row["id"], last_login=now())
        _safe_log(store, email, "login", email)
        u = _public(row)
        u["must_change"] = store.get_setting(_must_key(row["id"]), "0") == "1"
        return u, None
    except StorageError:
        return None, STORE_DOWN


def get_user(uid):
    """Thông tin hiện tại của người dùng, hoặc None nếu đã bị xóa/khóa. Có thể ném StorageError."""
    row = get_store().get(uid)
    if not row or (row["status"] == "disabled" and row["email"].lower() not in admin_emails()):
        return None
    return _public(row)


def update_name(uid, name):
    name = (name or "").strip()
    if not (2 <= len(name) <= 40):
        return "Tên hiển thị cần từ 2 đến 40 ký tự."
    try:
        get_store().update(uid, name=name)
    except StorageError:
        return STORE_DOWN
    return None


def change_password(uid, old, new, new2):
    try:
        store = get_store()
        row = store.get(uid)
        if not row or not _verify(old, row["pwd_hash"]):
            return "Mật khẩu hiện tại chưa đúng."
        errs = password_errors(new, row["email"])
        if errs:
            return errs[0]
        if new != new2:
            return "Hai lần nhập mật khẩu mới chưa giống nhau."
        if _verify(new, row["pwd_hash"]):
            return "Mật khẩu mới phải khác mật khẩu hiện tại."
        store.update(uid, pwd_hash=_hash(new))
        _set_must_change(store, uid, False)
        _safe_log(store, row["email"], "change_password", row["email"])
    except StorageError:
        return STORE_DOWN
    return None


# ---------------------------------------------------------------- quên mật khẩu
_RESET_REQ = {}
RESET_SENT = ("Nếu email này có tài khoản, yêu cầu đặt lại mật khẩu đã được gửi tới quản trị viên. "
              "Quản trị viên sẽ liên hệ và gửi bạn một mật khẩu tạm; khi đăng nhập bằng mật khẩu tạm, bạn sẽ được yêu cầu đặt mật khẩu mới.")


def request_reset(email, note=""):
    """Người dùng quên mật khẩu gửi yêu cầu tới quản trị viên.
    Luôn trả về cùng một thông báo để không lộ email nào có tài khoản; mỗi email chỉ gửi được 1 lần / 10 phút."""
    email = norm_email(email)
    if not email or len(email) > 254 or not EMAIL_RE.match(email):
        return "Email chưa đúng định dạng, ví dụ ten@email.com."
    last = _RESET_REQ.get(email, 0)
    if time.time() - last < 600:
        return RESET_SENT
    _RESET_REQ[email] = time.time()
    try:
        store = get_store()
        row = store.get_by_email(email)
        if row and row["status"] != "disabled":
            _safe_log(store, email, "user.reset_request", email, (note or "").strip()[:120])
    except StorageError:
        return STORE_DOWN
    return RESET_SENT


def pending_resets(actor_id):
    """Các yêu cầu quên mật khẩu chưa được quản trị viên xử lý (mới nhất trước)."""
    store, _ = _require_admin(actor_id)
    seen, out = set(), []
    for r in store.logs(1000):  # từ mới đến cũ
        tgt = (r.get("target") or "").lower()
        if r["action"] not in ("user.reset_request", "admin.reset_password", "change_password") or tgt in seen:
            continue
        seen.add(tgt)
        if r["action"] == "user.reset_request":
            u = store.get_by_email(tgt)
            if u:
                out.append({"id": int(u["id"]), "email": tgt, "name": u["name"], "ts": str(r.get("time", "")), "note": r.get("detail", "") or ""})
    return out


# ---------------------------------------------------------------- chức năng quản trị
class AdminError(Exception):
    pass


def _require_admin(actor_id):
    store = get_store()
    row = store.get(actor_id)
    if not row or effective_role(row) != "admin" or (row["status"] == "disabled" and row["email"].lower() not in admin_emails()):
        raise PermissionError("Bạn không có quyền quản trị.")
    return store, row


def _target(store, uid):
    t = store.get(uid)
    if not t:
        raise AdminError("Không tìm thấy tài khoản.")
    return t


def _admin_count(store, excluding=None):
    return sum(1 for u in store.users() if u["id"] != excluding and effective_role(u) == "admin" and
               (u["status"] == "active" or u["email"].lower() in admin_emails()))


def list_users(actor_id):
    store, _ = _require_admin(actor_id)
    out = []
    for u in store.users():
        d = _public(u)
        d.update({"status": u["status"], "last_login": u["last_login"], "stored_role": u["role"],
                  "locked": is_locked(u["email"]), "fixed_admin": u["email"].lower() in admin_emails()})
        out.append(d)
    return out


def set_role(actor_id, uid, role):
    store, actor = _require_admin(actor_id)
    if role not in ROLES:
        raise AdminError("Vai trò không hợp lệ.")
    t = _target(store, uid)
    if t["email"].lower() in admin_emails():
        raise AdminError("Quản trị viên này được cố định theo cấu hình, không thể đổi vai trò tại đây.")
    if t["id"] == actor["id"] and role != "admin":
        raise AdminError("Bạn không thể tự hạ quyền của chính mình.")
    if role != "admin" and _admin_count(store, excluding=t["id"]) < 1:
        raise AdminError("Phải còn ít nhất một quản trị viên.")
    store.update(uid, role=role)
    _safe_log(store, actor["email"], "admin.set_role", t["email"], f"{effective_role(t)}→{role}")


def set_status(actor_id, uid, status):
    store, actor = _require_admin(actor_id)
    if status not in STATUSES:
        raise AdminError("Trạng thái không hợp lệ.")
    t = _target(store, uid)
    if t["email"].lower() in admin_emails():
        raise AdminError("Quản trị viên cố định theo cấu hình không thể bị khóa.")
    if t["id"] == actor["id"] and status == "disabled":
        raise AdminError("Bạn không thể tự khóa tài khoản của mình.")
    if status == "disabled" and effective_role(t) == "admin" and _admin_count(store, excluding=t["id"]) < 1:
        raise AdminError("Phải còn ít nhất một quản trị viên đang hoạt động.")
    store.update(uid, status=status)
    _safe_log(store, actor["email"], "admin.set_status", t["email"], status)


def reset_password(actor_id, uid):
    """Đặt mật khẩu tạm mới, trả về để quản trị viên chuyển cho người dùng (chỉ hiện một lần)."""
    store, actor = _require_admin(actor_id)
    t = _target(store, uid)
    pw = temp_password()
    store.update(uid, pwd_hash=_hash(pw))
    _FAILS.pop(t["email"].lower(), None)
    _set_must_change(store, uid, True)
    _safe_log(store, actor["email"], "admin.reset_password", t["email"])
    return pw


def unlock_login(actor_id, uid):
    store, actor = _require_admin(actor_id)
    t = _target(store, uid)
    _FAILS.pop(t["email"].lower(), None)
    _safe_log(store, actor["email"], "admin.unlock", t["email"])


def delete_user(actor_id, uid):
    store, actor = _require_admin(actor_id)
    t = _target(store, uid)
    if t["id"] == actor["id"]:
        raise AdminError("Bạn không thể tự xóa tài khoản của mình.")
    if t["email"].lower() in admin_emails():
        raise AdminError("Quản trị viên cố định theo cấu hình không thể bị xóa.")
    if effective_role(t) == "admin" and _admin_count(store, excluding=t["id"]) < 1:
        raise AdminError("Phải còn ít nhất một quản trị viên.")
    store.delete(uid)
    try:  # xóa luôn tệp dữ liệu thu nhập của người dùng (nếu có)
        p = db.user_db_path(uid)
        if p.exists():
            p.unlink()
    except Exception:
        pass
    _safe_log(store, actor["email"], "admin.delete_user", t["email"])


def create_user(actor_id, name, email, role="user"):
    store, actor = _require_admin(actor_id)
    name, email = (name or "").strip(), norm_email(email)
    if not (2 <= len(name) <= 40):
        raise AdminError("Tên hiển thị cần từ 2 đến 40 ký tự.")
    if not EMAIL_RE.match(email):
        raise AdminError("Email chưa đúng định dạng.")
    if role not in ROLES:
        raise AdminError("Vai trò không hợp lệ.")
    pw = temp_password()
    try:
        new_id = store.add({"email": email, "name": name, "pwd_hash": _hash(pw), "role": role, "status": "active",
                            "created_at": now(), "last_login": ""})
    except ValueError:
        raise AdminError("Email này đã có tài khoản.")
    _set_must_change(store, new_id, True)
    _safe_log(store, actor["email"], "admin.create_user", email, f"role={role}")
    return pw


def set_setting(actor_id, key, value):
    store, actor = _require_admin(actor_id)
    if key not in ("registration_open", "announcement"):
        raise AdminError("Thiết lập không hợp lệ.")
    store.set_setting(key, value)
    _safe_log(store, actor["email"], "admin.set_setting", key, str(value)[:80])


def get_logs(actor_id, limit=300):
    store, _ = _require_admin(actor_id)
    return store.logs(limit)


def health(actor_id):
    store, _ = _require_admin(actor_id)
    h = store.health()
    h["persistent"] = store.persistent
    return h


def data_file_info(uid):
    """Chỉ trả về siêu dữ liệu (có tệp hay không, dung lượng), không đọc nội dung thu nhập của người dùng."""
    try:
        p = db.user_db_path(uid)
        return (True, p.stat().st_size) if p.exists() else (False, 0)
    except Exception:
        return (False, 0)
