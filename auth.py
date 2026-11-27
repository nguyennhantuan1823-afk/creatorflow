"""Tài khoản người dùng: lưu phía máy chủ, mật khẩu băm bằng scrypt (có muối riêng), khóa tạm khi nhập sai nhiều lần."""
import hashlib
import hmac
import re
import secrets
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime

import db

N, R, P = 2 ** 14, 8, 1
MAX_FAILS = 5
LOCK_SECONDS = 300
EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
WEAK = {"12345678", "123456789", "1234567890", "password", "matkhau123", "qwerty123", "11111111", "abc12345"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    pwd TEXT NOT NULL,
    created_at TEXT NOT NULL,
    last_login TEXT,
    fail_count INTEGER NOT NULL DEFAULT 0,
    locked_until REAL NOT NULL DEFAULT 0
);
"""


@contextmanager
def _conn():
    db.DATA_DIR.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(db.DATA_DIR / "users.db")
    c.row_factory = sqlite3.Row
    try:
        c.executescript(SCHEMA)
        yield c
        c.commit()
    except Exception:
        c.rollback()
        raise
    finally:
        c.close()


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


def _public(row):
    return {"id": int(row["id"]), "email": row["email"], "name": row["name"], "created_at": row["created_at"],
            "guest": False}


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
    with _conn() as c:
        if c.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
            return None, "Email này đã có tài khoản. Hãy chuyển sang Đăng nhập."
        cur = c.execute("INSERT INTO users(email,name,pwd,created_at,last_login) VALUES(?,?,?,?,?)",
                        (email, name, _hash(pw), datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                         datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
        row = c.execute("SELECT * FROM users WHERE id=?", (cur.lastrowid,)).fetchone()
    return _public(row), None


GENERIC = "Email hoặc mật khẩu chưa đúng."


def login(email, pw):
    email = norm_email(email)
    if not email or not pw:
        return None, "Nhập email và mật khẩu."
    with _conn() as c:
        row = c.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        if not row:
            _dummy_verify(pw)
            return None, GENERIC
        if row["locked_until"] > time.time():
            mins = int((row["locked_until"] - time.time()) // 60) + 1
            return None, f"Nhập sai quá nhiều lần. Thử lại sau khoảng {mins} phút."
        if not _verify(pw, row["pwd"]):
            fails = row["fail_count"] + 1
            locked = time.time() + LOCK_SECONDS if fails >= MAX_FAILS else 0
            c.execute("UPDATE users SET fail_count=?, locked_until=? WHERE id=?",
                      (0 if locked else fails, locked, row["id"]))
            return None, GENERIC
        c.execute("UPDATE users SET fail_count=0, locked_until=0, last_login=? WHERE id=?",
                  (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), row["id"]))
        return _public(row), None


def update_name(uid, name):
    name = (name or "").strip()
    if not (2 <= len(name) <= 40):
        return "Tên hiển thị cần từ 2 đến 40 ký tự."
    with _conn() as c:
        c.execute("UPDATE users SET name=? WHERE id=?", (name, uid))
    return None


def change_password(uid, old, new, new2):
    with _conn() as c:
        row = c.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
        if not row or not _verify(old, row["pwd"]):
            return "Mật khẩu hiện tại chưa đúng."
        errs = password_errors(new, row["email"])
        if errs:
            return errs[0]
        if new != new2:
            return "Hai lần nhập mật khẩu mới chưa giống nhau."
        c.execute("UPDATE users SET pwd=? WHERE id=?", (_hash(new), uid))
    return None
