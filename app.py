"""CreatorFlow - Quản lý và đối soát vòng đời thu nhập đa nền tảng.
Chạy:  streamlit run app.py"""
import functools
import html
import io
import json
import re
import time
import uuid
from datetime import date, datetime, timedelta, timezone

import pandas as pd
import plotly.express as px
import streamlit as st

import admin_ui
import auth
import db
import services as sv
import ui
from db import STATUS_LABEL, TRANSITIONS
from services import vnd
from ui import status_txt

try:  # ép giao diện sáng kể cả khi trình duyệt hoặc hệ điều hành đang ở chế độ tối
    from streamlit import config as _cfg
    for _k, _v in {"theme.base": "light", "theme.primaryColor": "#7c4dff", "theme.backgroundColor": "#f6f3ff",
                   "theme.secondaryBackgroundColor": "#ffffff", "theme.textColor": "#1f1b2e"}.items():
        _cfg.set_option(_k, _v)
except Exception:
    pass

st.set_page_config(page_title="CreatorFlow – One Place, All Income", page_icon=ui.logo_pil(), layout="wide",
                   initial_sidebar_state="auto")

P_DASH, P_SRC, P_INC, P_PAY = "Tổng quan", "Nguồn thu", "Khoản thu", "Thanh toán"
P_REC, P_REP, P_GUIDE, P_SET = "Đối soát", "Báo cáo", "Hướng dẫn", "Cài đặt"
PAGES = [P_DASH, P_SRC, P_INC, P_PAY, P_REC, P_REP, P_GUIDE, P_SET]
ICONS = {P_DASH: "home", P_SRC: "account_balance_wallet", P_INC: "swap_horiz", P_PAY: "schedule",
         P_REC: "fact_check", P_REP: "bar_chart", P_GUIDE: "help", P_SET: "settings"}
A_DASH, A_USERS, A_LOGS, A_SYS = "Tổng quan quản trị", "Người dùng", "Nhật ký", "Hệ thống"
ADMIN_PAGES = [A_DASH, A_USERS, A_LOGS, A_SYS]
ICONS.update({A_DASH: "dashboard", A_USERS: "group", A_LOGS: "history", A_SYS: "dns"})
GROUPS = ["Tháng", "Tuần", "Ngày", "Nguồn thu", "Trạng thái"]
KINDS = ["Cột", "Đường", "Vùng"]


def apply_context():
    """Thiết lập CSDL, chủ đề và tiền tệ của người đang đăng nhập.
    Phải gọi ở đầu mỗi lần chạy, và cả bên trong hộp thoại (hộp thoại chạy riêng, không qua main())."""
    user = st.session_state.get("user")
    if not user:
        return False
    db.use_path(db.session_path(user["sid"]) if user["guest"] else db.user_db_path(user["id"]))
    ui.set_theme(db.get_setting("theme", ui.DEFAULT_THEME))
    ccode = db.get_setting("currency", "VND")
    sv.set_currency(ccode, db.get_setting("rate", str(sv.CURRENCIES.get(ccode, sv.CURRENCIES["VND"])["rate"])))
    return True


def ctx_dialog(title, **kw):
    """Giống st.dialog nhưng luôn thiết lập ngữ cảnh người dùng trước khi chạy."""
    def deco(fn):
        @functools.wraps(fn)
        def wrapped(*a, **k):
            apply_context()
            return fn(*a, **k)
        return st.dialog(title, **kw)(wrapped)
    return deco


def ensure_db():
    """Chỉ tạo bảng một lần cho mỗi phiên (tránh làm lại ở mọi lần chạy)."""
    key = str(db.current_path())
    if st.session_state.get("_db_ready") != key:
        db.init_db()
        st.session_state["_db_ready"] = key


def get_df():
    """Bảng khoản thu, chỉ đọc CSDL một lần cho mỗi lần chạy."""
    df = st.session_state.get("_run_df")
    return df if df is not None else get_df()


def flash(msg, kind="success"):
    st.session_state.setdefault("_flash", []).append((kind, msg))


def show_flash():
    cel = st.session_state.pop("_celebrate", None)
    if cel:
        st.balloons()
        st.toast(cel, icon="🎉")
    for kind, msg in st.session_state.pop("_flash", []):
        getattr(st, kind)(msg, icon={"success": "✅", "error": "⛔", "warning": "⚠️", "info": "ℹ️"}.get(kind))


def go(page):
    st.session_state["nav"] = page


def bump(name):
    st.session_state[name] = st.session_state.get(name, 0) + 1


def income_label(r):
    return f"{r['code']} · {r['source']} · {vnd(r['amount'])} · {status_txt(r['status'])}"


def pick_income(df, key, label="Chọn khoản thu"):
    if df.empty:
        return None
    rows = {int(r["id"]): income_label(r) for _, r in df.iterrows()}
    return int(st.selectbox(label, list(rows), format_func=lambda i: rows[i], key=key))


def start_guest():
    st.session_state["user"] = {"id": None, "name": "Khách", "email": "", "role": "user", "guest": True, "sid": uuid.uuid4().hex[:12]}
    st.session_state["guest_seed"] = True


def logout(mode="Đăng nhập", keep_email=False, notice=None):
    """Đăng xuất: xóa toàn bộ trạng thái phiên. Chỉ giữ email gợi ý khi 'Chuyển tài khoản'."""
    last = (st.session_state.get("user") or {}).get("email", "")
    for k in list(st.session_state.keys()):
        del st.session_state[k]
    st.session_state["auth_mode"] = mode
    if keep_email and last:
        st.session_state["last_email"] = last
    if notice:
        st.session_state["auth_notice"] = notice


def set_mode(mode):
    """Quản trị viên chuyển qua lại giữa giao diện quản trị và giao diện người dùng."""
    st.session_state["mode"] = mode
    st.session_state["nav"] = ADMIN_PAGES[0] if mode == "admin" else P_DASH


def enter(user):
    """Bắt đầu phiên đăng nhập; quản trị viên vào thẳng giao diện quản trị."""
    st.session_state["user"] = user
    st.session_state["last_email"] = user["email"]
    st.session_state["mode"] = "admin" if user.get("role") == "admin" else "user"
    st.session_state["nav"] = ADMIN_PAGES[0] if user.get("role") == "admin" else P_DASH


@st.dialog("Quên mật khẩu")
def dlg_forgot():
    sent = st.session_state.get("_forgot_sent")
    if sent:
        st.success(sent, icon="📨")
        if st.button("Đã hiểu", type="primary", width="stretch", key="fg_done"):
            st.session_state.pop("_forgot_sent", None)
            st.rerun()
        return
    st.caption("Vì lý do bảo mật, CreatorFlow không lưu và không ai xem được mật khẩu của bạn, kể cả quản trị viên. "
               "Hãy gửi yêu cầu, quản trị viên sẽ cấp cho bạn một mật khẩu tạm.")
    em = st.text_input("Email đã đăng ký", value=st.session_state.get("last_email", ""), placeholder="ten@email.com", key="fg_email")
    note = st.text_input("Cách liên hệ với bạn (không bắt buộc)", max_chars=120, key="fg_note",
                         placeholder="Ví dụ: Zalo 09xx…, hoặc nhắn qua nhóm lớp")
    if st.button("Gửi yêu cầu", type="primary", width="stretch", key="fg_send"):
        msg = auth.request_reset(em, note)
        if msg in (auth.RESET_SENT,):
            st.session_state["_forgot_sent"] = msg
            st.rerun(scope="fragment")
        else:
            st.error(msg)


def force_change_screen(user):
    """Bắt buộc đổi mật khẩu sau khi đăng nhập bằng mật khẩu tạm do quản trị viên cấp."""
    ui.inject_css()
    st.markdown(f'<div class="cf-logo">{ui.logo_img(46)}<div>CreatorFlow<small>{ui.SLOGAN}</small></div></div>',
                unsafe_allow_html=True)
    _, mid, _ = st.columns([1, 1.3, 1])
    with mid:
        st.write("")
        with st.container(border=True):
            st.markdown("### 🔐 Đặt mật khẩu mới")
            st.caption(f"Bạn vừa đăng nhập bằng mật khẩu tạm cho **{html.escape(user['email'])}**. "
                       "Hãy đặt mật khẩu mới của riêng bạn để tiếp tục.")
            with st.form("force_pw", border=False):
                o = st.text_input("Mật khẩu tạm", type="password", autocomplete="current-password")
                n1 = st.text_input("Mật khẩu mới", type="password", autocomplete="new-password",
                                   help="Ít nhất 8 ký tự, gồm cả chữ và số.")
                n2 = st.text_input("Nhập lại mật khẩu mới", type="password", autocomplete="new-password")
                ok = st.form_submit_button("Lưu và vào ứng dụng", type="primary", width="stretch")
            if ok:
                err = auth.change_password(user["id"], o, n1, n2)
                if err:
                    st.error(err)
                else:
                    user["must_change"] = False
                    st.session_state["user"] = user
                    flash("Đã đặt mật khẩu mới. Lần sau hãy đăng nhập bằng mật khẩu này.")
                    st.rerun()
            if st.button("Đăng xuất", key="force_out", type="tertiary"):
                logout()
                st.rerun()


def auth_screen():
    ui.inject_css()
    st.markdown(f'<div class="cf-logo">{ui.logo_img(46)}<div>CreatorFlow<small>{ui.SLOGAN}</small></div></div>',
                unsafe_allow_html=True)
    left, right = st.columns([1.25, 1], gap="large")
    with left:
        st.markdown('<div class="cf-big">Mọi khoản thu,<br>về đúng một nơi.</div>'
                    '<div class="cf-lead">Gom thu nhập từ nhiều nền tảng và đối soát với tiền thực nhận trong ngân hàng.</div>'
                    '<ul class="cf-points"><li>Gom về một chỗ</li><li>Đối soát tự động</li><li>Báo cáo sẵn sàng</li></ul>',
                    unsafe_allow_html=True)
    with right:
        st.write("")
        st.write("")
        with st.container(border=True):
            notice = st.session_state.pop("auth_notice", None)
            if notice:
                st.warning(notice, icon="⚠️")
            ann = auth.announcement()
            if ann:
                st.info(ann, icon="📣")
            mode = st.radio("Chế độ", ["Đăng nhập", "Tạo tài khoản"], horizontal=True, key="auth_mode",
                            label_visibility="collapsed")
            if mode == "Tạo tài khoản" and not auth.registration_open():
                st.info("Hệ thống đang tạm đóng đăng ký tài khoản mới. Bạn vẫn có thể dùng thử không cần tài khoản.", icon="🔒")
            elif mode == "Đăng nhập":
                with st.form("login_form", border=False):
                    email = st.text_input("Email", value=st.session_state.get("last_email", ""),
                                          placeholder="ten@email.com", autocomplete="email")
                    pw = st.text_input("Mật khẩu", type="password", autocomplete="current-password")
                    go_ = st.form_submit_button("Đăng nhập", type="primary", width="stretch")
                if go_:
                    user, err = auth.login(email, pw)
                    if err:
                        st.error(err)
                    else:
                        enter(user)
                        st.rerun()
                if st.button("Quên mật khẩu?", key="forgot_pw", type="tertiary"):
                    dlg_forgot()
            else:
                with st.form("signup_form", border=False):
                    name = st.text_input("Tên hiển thị", max_chars=40, autocomplete="name")
                    email = st.text_input("Email", placeholder="ten@email.com", autocomplete="email")
                    pw = st.text_input("Mật khẩu", type="password", autocomplete="new-password",
                                       help="Ít nhất 8 ký tự, gồm cả chữ và số.")
                    pw2 = st.text_input("Nhập lại mật khẩu", type="password", autocomplete="new-password")
                    go_ = st.form_submit_button("Tạo tài khoản", type="primary", width="stretch")
                if go_:
                    user, err = auth.register(name, email, pw, pw2)
                    if err:
                        st.error(err)
                    else:
                        enter(user)
                        flash(f"Chào mừng {user['name']}!" + (" Bạn đang ở giao diện quản trị." if user["role"] == "admin"
                                                              else " Hãy bắt đầu với khoản thu đầu tiên."))
                        st.rerun()
            st.button("Dùng thử không cần tài khoản", width="stretch", on_click=start_guest, key="guest_btn")
        st.caption("Bản demo: mật khẩu được băm và lưu phía máy chủ. Không nên dùng mật khẩu quan trọng.")


def data_tools(prefix):
    ok = st.checkbox("Tôi hiểu dữ liệu hiện tại sẽ bị thay thế", key=f"{prefix}_ok")
    c = st.columns(2)
    if c[0].button("Nạp dữ liệu mẫu", disabled=not ok, key=f"{prefix}_s", width="stretch"):
        db.reset_all(True)
        flash("Đã nạp dữ liệu mẫu.")
        st.rerun()
    if c[1].button("Xóa toàn bộ dữ liệu", disabled=not ok, key=f"{prefix}_c", width="stretch"):
        db.reset_all(False)
        flash("Đã xóa toàn bộ dữ liệu.", "warning")
        st.rerun()


@ctx_dialog("Tài khoản")
def dlg_profile():
    u = st.session_state["user"]
    if u["guest"]:
        st.caption("Bạn đang dùng thử. Dữ liệu chỉ tồn tại trong phiên này.")
        data_tools("dp")
        return
    t1, t2, t3 = st.tabs(["Thông tin", "Mật khẩu", "Dữ liệu"])
    with t1:
        st.markdown(f"**Email:** {u['email']}  \n**Tham gia:** {u['created_at'][:10]}")
        new = st.text_input("Tên hiển thị", u["name"], max_chars=40, key="pf_name")
        if st.button("Lưu tên", key="pf_save"):
            err = auth.update_name(u["id"], new)
            if err:
                st.error(err)
            else:
                st.session_state["user"]["name"] = new.strip()
                flash("Đã cập nhật tên hiển thị.")
                st.rerun()
    with t2:
        o = st.text_input("Mật khẩu hiện tại", type="password", key="pf_o")
        n1 = st.text_input("Mật khẩu mới", type="password", key="pf_n1", help="Ít nhất 8 ký tự, gồm cả chữ và số.")
        n2 = st.text_input("Nhập lại mật khẩu mới", type="password", key="pf_n2")
        if st.button("Đổi mật khẩu", key="pf_pw", type="primary"):
            err = auth.change_password(u["id"], o, n1, n2)
            if err:
                st.error(err)
            else:
                flash("Đã đổi mật khẩu.")
                st.rerun()
    with t3:
        data_tools("dp")


@ctx_dialog("Xác nhận xóa")
def dlg_delete(kind, rid, label, extra=""):
    st.warning(f"Bạn sắp xóa **{label}**. {extra} Không thể hoàn tác.", icon="⚠️")
    c1, c2 = st.columns(2)
    if c1.button("Xóa", type="primary", key="dlg_yes"):
        try:
            if kind == "income":
                db.delete_income(rid)
                bump("tbl_ver")
            elif kind == "source":
                db.delete_source(rid, cascade=True)
            elif kind == "txn":
                db.delete_bank_txn(rid)
            flash(f"Đã xóa {label}.")
        except ValueError as e:
            flash(str(e), "error")
        st.rerun()
    if c2.button("Hủy", key="dlg_no"):
        st.rerun()


MANUAL_BLOCKED = {"RECONCILED", "PARTIALLY_PAID"}  # chỉ đến từ bước đối soát sao kê


def status_actions(iid, key):
    inc = db.get_income(iid)
    opts = [s for s in TRANSITIONS[inc["status"]] if s not in MANUAL_BLOCKED]
    st.markdown(f"Trạng thái: **{status_txt(inc['status'])}**")
    if not opts:
        if inc["status"] in ("RECONCILED", "CANCELLED"):
            st.caption("Đây là trạng thái cuối.")
        else:
            st.caption("Bước tiếp theo được cập nhật ở trang Đối soát khi có giao dịch ngân hàng.")
        return
    c1, c2, c3 = st.columns([2.2, 3, 1.1], vertical_alignment="bottom")
    new = c1.selectbox("Chuyển sang", opts, format_func=status_txt, key=f"{key}_new")
    note = c2.text_input("Ghi chú", key=f"{key}_note", max_chars=200, placeholder="Không bắt buộc")
    if c3.button("Cập nhật", key=f"{key}_btn", type="primary"):
        try:
            db.change_status(iid, new, note)
            flash(f"Đã chuyển **{inc['code']}** sang '{STATUS_LABEL[new]}'.")
        except ValueError as e:
            flash(str(e), "error")
        st.rerun()


def load_sample():
    db.reset_all(True)
    flash("Đã nạp dữ liệu mẫu.")


def income_import_flow(df, srcs, key):
    """Ánh xạ cột, xem trước từng dòng, nhập. Dùng chung cho file và dữ liệu dán."""
    cols = ["(không có)"] + list(df.columns)
    g = lambda k_: sv.guess_column(df.columns, sv.INCOME_ALIASES[k_])
    idx = lambda k_: cols.index(g(k_)) if g(k_) in cols else 0
    c = st.columns(4)
    m_amt = c[0].selectbox("Cột số tiền", cols, idx("amount"), key=f"{key}_amt")
    m_date = c[1].selectbox("Cột ngày", cols, idx("generated_date"), key=f"{key}_date")
    m_id = c[2].selectbox("Cột mã", cols, idx("external_id"), key=f"{key}_id")
    m_title = c[3].selectbox("Cột nội dung", cols, idx("title"), key=f"{key}_title")
    c2 = st.columns(2)
    sid = c2[0].selectbox("Thuộc nguồn thu", [s["id"] for s in srcs],
                          format_func=lambda i: next(s["name"] for s in srcs if s["id"] == i), key=f"{key}_src")
    st0 = c2[1].selectbox("Trạng thái ban đầu", ["GENERATED", "UNDER_REVIEW", "APPROVED", "PENDING_PAYMENT"],
                          format_func=status_txt, key=f"{key}_status")
    if m_amt == "(không có)":
        st.warning("Hãy chọn cột chứa số tiền.", icon="👆")
        return
    nn = lambda v_: None if v_ == "(không có)" else v_
    cmap = dict(amount=nn(m_amt), generated_date=nn(m_date), external_id=nn(m_id), title=nn(m_title))
    pv = sv.preview_income_rows(df, cmap, sid)
    ok = int(pv["Kết quả"].str.startswith("✅").sum())
    dup = int(pv["Kết quả"].str.startswith("⏭️").sum())
    bad = int(pv["Kết quả"].str.startswith("❌").sum())
    st.caption(f"✅ {ok} hợp lệ · ⏭️ {dup} trùng (bỏ qua) · ❌ {bad} lỗi (bỏ qua)")
    st.dataframe(pv, hide_index=True, column_config={"Số tiền": st.column_config.NumberColumn(format="localized")})
    if st.button(f"Nhập {ok} dòng hợp lệ", key=f"{key}_commit", type="primary", disabled=ok == 0):
        a_, d_, b_, _ = sv.import_income_rows(df, cmap, sid, st0)
        bump("tbl_ver")
        flash(f"Đã nhập {a_} khoản thu" + (f", bỏ qua {d_} trùng" if d_ else "") + (f", {b_} lỗi" if b_ else "") + ".")
        st.rerun()


def import_section(srcs):
    mode = st.radio("Nguồn dữ liệu", ["API giả lập", "File hoặc dán từ Excel"], horizontal=True, key="imp_mode",
                    label_visibility="collapsed")
    if mode == "API giả lập":
        sv.ensure_api()
        c1, c2, c3 = st.columns([2, 3, 1], vertical_alignment="bottom")
        plat = c1.selectbox("Nền tảng", list(sv.PLATFORMS), key="api_plat")
        rnd = c2.checkbox("Tạo dữ liệu ngẫu nhiên mới (để thử nhiều lần)", key="api_rnd")
        n = c3.number_input("Số bản ghi", 1, 10, 2, key="api_n", disabled=not rnd)
        if st.button("Lấy dữ liệu", key="api_call"):
            try:
                raw, norm = sv.fetch_platform(plat, rnd, int(n))
                st.session_state["api_preview"] = (plat, raw, norm)
            except Exception as e:
                st.error(f"Lỗi gọi API: {e}")
        prev = st.session_state.get("api_preview")
        if prev:
            plat_p, raw, norm = prev
            cfg = sv.PLATFORMS[plat_p]
            nd = pd.DataFrame(norm)
            nd["Trùng?"] = [("⏭️ Đã có" if (db.source_by_name(r["source_name"]) and db.external_exists(
                db.source_by_name(r["source_name"])["id"], r["external_id"])) else "✅ Mới") for r in norm]
            st.caption(f"Đã chuẩn hóa về đơn vị đồng. Trường `{cfg['amount']}` ({cfg['raw_label']}) → {cfg['norm_label']}.")
            st.dataframe(nd.rename(columns={"external_id": "Mã ngoài", "amount": "Số tiền (đ)", "generated_date": "Ngày",
                                            "title": "Nội dung", "source_name": "Nguồn thu"}), hide_index=True,
                         column_config={"Số tiền (đ)": st.column_config.NumberColumn(format="localized")})
            with st.expander("Xem dữ liệu thô từ API"):
                st.code(json.dumps(raw, ensure_ascii=False, indent=2), language="json")
            if st.button("Nhập vào hệ thống", key="api_commit", type="primary"):
                a_, d_ = sv.import_normalized(norm, "API giả lập")
                st.session_state.pop("api_preview", None)
                bump("tbl_ver")
                flash(f"Đã nhập {a_} khoản thu từ API" + (f" (bỏ qua {d_} trùng)" if d_ else "") + ".")
                st.rerun()
    else:
        t1, t2 = st.tabs(["Tải file", "Dán từ Excel"])
        df = None
        with t1:
            files = sv.sample_files()
            up = st.file_uploader("Chọn file (.csv, .xlsx)", type=["csv", "xlsx", "xls"], key="inc_file")
            with st.expander("Chưa có file? Tải file mẫu"):
                cc = st.columns(2)
                for col, name in zip(cc, ["tiktok_revenue.csv", "freelancer_projects.xlsx"]):
                    col.download_button(name, files[name][0], name, files[name][1], key=f"dl_{name}")
            if up:
                try:
                    df = sv.read_table(up)
                except Exception as e:
                    st.error(str(e))
        with t2:
            txt = st.text_area("Dán dữ liệu (có dòng tiêu đề)", key="inc_paste", height=130,
                               placeholder="Nội dung\tSố tiền\tNgày\nDoanh thu tháng 10\t8000000\t28/10/2026")
            if txt.strip() and df is None:
                try:
                    df = sv.parse_pasted(txt)
                except ValueError as e:
                    st.error(str(e))
        if df is not None:
            income_import_flow(df, srcs, "imp")



# ---------- Khung giao diện: thanh bên và thanh trên ----------
def todo_items(df_all):
    bd = sv.bank_df()
    n_bank = int(bd["match_status"].isin(["REVIEW", "UNMATCHED"]).sum()) if not bd.empty else 0
    cnt = (lambda s: int((df_all["status"] == s).sum())) if not df_all.empty else (lambda s: 0)
    items = [
        (cnt("OVERDUE"), "khoản trễ hạn thanh toán", P_PAY),
        (cnt("PAID_UNRECONCILED"), "khoản chờ đối soát", P_REC),
        (n_bank, "giao dịch ngân hàng cần kiểm tra", P_REC),
        (cnt("APPROVED"), "khoản đã duyệt, chưa lên lịch", P_PAY),
        (cnt("UNDER_REVIEW"), "khoản chờ xác nhận", P_INC),
    ]
    return [i for i in items if i[0] > 0]


def do_search():
    st.session_state["l_q"] = st.session_state.get("top_q", "")
    st.session_state["nav"] = P_INC


def sidebar(pages=None, admin=False):
    pages = pages or PAGES
    with st.sidebar:
        badge = '<div style="font-size:.7rem;font-weight:700;letter-spacing:1.5px;opacity:.9;margin-top:4px">QUẢN TRỊ VIÊN</div>' if admin else ""
        st.markdown(f'<div class="cf-brand"><div class="lg">{ui.logo_img(72)}</div>CREATORFLOW{badge}</div>', unsafe_allow_html=True)
        st.radio("Điều hướng", pages, key="nav", label_visibility="collapsed",
                 format_func=lambda p: f":material/{ICONS[p]}: {p}")
        st.markdown(f'<div class="cf-foot">{ui.SLOGAN}.</div>', unsafe_allow_html=True)


def topbar_admin(u):
    with st.container(key="topbar"):
        c = st.columns([5, 2.8, 0.9], vertical_alignment="center", gap="small")
        c[0].markdown('<div class="cf-hello" style="text-align:left"><span class="cf-guest" style="background:rgba(124,77,255,.15);color:#5b21b6">'
                      'Chế độ quản trị</span></div>', unsafe_allow_html=True)
        c[1].markdown(f'<div class="cf-hello">Xin chào, <b>{html.escape(u["name"])}</b></div>', unsafe_allow_html=True)
        with c[2].popover("👤", help="Tài khoản", width="stretch"):
            if st.button("Thông tin tài khoản", key="ma_prof", width="stretch"):
                dlg_profile()
            st.button("Dùng như người dùng", key="ma_user", width="stretch", on_click=set_mode, args=("user",))
            st.button("Chuyển tài khoản", key="ma_switch", width="stretch", on_click=logout, args=("Đăng nhập", True))
            st.button("Đăng xuất", key="ma_out", width="stretch", on_click=logout)


def topbar(df_all):
    u = st.session_state["user"]
    items = todo_items(df_all)
    n = sum(i[0] for i in items)
    badge = '<span class="cf-guest">Dùng thử</span>' if u["guest"] else ""
    with st.container(key="topbar"):
        c = st.columns([4, 2.6, 0.9, 0.9], vertical_alignment="center", gap="small")
        c[0].text_input("Tìm", key="top_q", placeholder="🔍  Tìm khoản thu...", label_visibility="collapsed", on_change=do_search)
        c[1].markdown(f'<div class="cf-hello">Xin chào, <b>{html.escape(u["name"])}</b>{badge}</div>', unsafe_allow_html=True)
        with c[2].popover("🔔" + (f" {n}" if n else ""), help="Việc cần làm", width="stretch"):
            if not items:
                st.caption("Không có việc tồn đọng 🎉")
            for i, (cnt, label, page) in enumerate(items):
                st.button(f"{cnt} {label}", key=f"bell_{i}", on_click=go, args=(page,), width="stretch")
        with c[3].popover("👤", help="Tài khoản", width="stretch"):
            if u["guest"]:
                st.button("Tạo tài khoản", key="m_signup", width="stretch", on_click=logout, args=("Tạo tài khoản",))
                st.button("Đăng nhập", key="m_login", width="stretch", on_click=logout)
            else:
                if st.button("Thông tin tài khoản", key="m_prof", width="stretch"):
                    dlg_profile()
                if u.get("role") == "admin":
                    st.button("Về giao diện quản trị", key="m_admin", width="stretch", on_click=set_mode, args=("admin",))
                st.button("Chuyển tài khoản", key="m_switch", width="stretch", on_click=logout, args=("Đăng nhập", True))
                st.button("Đăng xuất", key="m_out", width="stretch", on_click=logout)


# ---------- Hộp thoại thêm / sửa ----------
SRC_ICONS = {"youtube": "▶️", "tiktok": "🎵", "facebook": "📘", "shopee": "🛍️", "lazada": "🛒", "instagram": "📸"}
TYPE_ICONS = {"Content Creator": "🎬", "Affiliate Marketer": "🛒", "Freelancer": "💼", "Hợp đồng quảng cáo": "📝", "Khác": "💰"}


def src_icon(s):
    n = s["name"].lower()
    return next((v for k, v in SRC_ICONS.items() if k in n), TYPE_ICONS.get(s["source_type"], "💰"))


def source_form(sid=None):
    s = next((x for x in db.list_sources() if x["id"] == sid), None) if sid else None
    v = st.session_state.get("src_ver", 0)
    k = lambda n: f"ds_{n}_{sid or 'new'}_{v}"
    name = st.text_input("Tên nguồn thu", s["name"] if s else "", key=k("n"), max_chars=40, placeholder="VD: Shopee Affiliate")
    c = st.columns(2)
    types = db.SOURCE_TYPES
    typ = c[0].selectbox("Loại hình", types, index=types.index(s["source_type"]) if s and s["source_type"] in types else 0, key=k("t"))
    days = c[1].number_input("Hạn thanh toán (ngày)", 0, 365, int(s["pay_days"]) if s else 14, key=k("d"),
                             help="Số ngày sau khi duyệt thì nhận tiền; dùng để tự tính ngày dự kiến nhận tiền cho các khoản thu của nguồn này.")
    rule = st.text_input("Ghi chú điều kiện nhận tiền", (s["pay_rule"] or "") if s else "", key=k("r"), max_chars=120,
                         placeholder="Không bắt buộc")
    errs = sv.validate_source(name, days, exclude_id=sid) if name.strip() else []
    ui.show_msgs(errs)
    b = st.columns([1, 1, 2.2])
    if b[0].button("Hủy", key=k("cancel"), width="stretch"):
        st.rerun()
    if b[1].button("Lưu", type="primary", key=k("save"), width="stretch", disabled=not name.strip() or bool(errs)):
        try:
            if sid:
                db.update_source(sid, name, typ, days, rule)
                flash("Đã lưu nguồn thu.")
            else:
                db.add_source(name, typ, days, rule)
                flash(f"Đã thêm nguồn **{name.strip()}**.")
            bump("src_ver")
        except ValueError as e:
            flash(str(e), "error")
        st.rerun()


@ctx_dialog("Thêm nguồn thu")
def dlg_source_new():
    source_form(None)


@ctx_dialog("Sửa nguồn thu")
def dlg_source_edit(sid):
    source_form(sid)


@ctx_dialog("Thêm khoản thu", width="large")
def dlg_income_add():
    income_add_form(db.list_sources())


@ctx_dialog("Nhập dữ liệu", width="large")
def dlg_import():
    import_section(db.list_sources())


@ctx_dialog("Sửa khoản thu", width="large")
def dlg_income_edit(iid):
    inc = db.get_income(iid)
    srcs = db.list_sources()
    c1, c2 = st.columns(2)
    ids = [s["id"] for s in srcs]
    sid = c1.selectbox("Nguồn thu", ids, index=ids.index(inc["source_id"]), key=f"ei_src_{iid}",
                       format_func=lambda i: next(s["name"] for s in srcs if s["id"] == i))
    amount = c2.number_input("Số tiền (VND)", 0, sv.MAX_AMOUNT, int(inc["amount"]), 100_000, key=f"ei_amt_{iid}")
    ui.words_box(amount)
    title = c1.text_input("Nội dung", inc["title"] or "", key=f"ei_title_{iid}", max_chars=120)
    gd = c2.date_input("Ngày phát sinh", date.fromisoformat(inc["generated_date"]), max_value=date.today(),
                       format="DD/MM/YYYY", key=f"ei_gd_{iid}")
    ex = c1.date_input("Hạn thanh toán dự kiến", date.fromisoformat(inc["expected_pay_date"] or inc["generated_date"]),
                       format="DD/MM/YYYY", key=f"ei_ex_{iid}")
    note = c2.text_input("Ghi chú", inc["note"] or "", key=f"ei_note_{iid}", max_chars=200)
    errs, warns = sv.validate_income(sid, amount, gd, ex, "", title, exclude_id=iid)
    if amount < inc["received_amount"]:
        errs.append(f"Số tiền không được nhỏ hơn số đã thực nhận ({sv.vnd_base(inc['received_amount'])}).")
    ui.show_msgs(errs, warns)
    b = st.columns([1, 1, 2.2])
    if b[0].button("Hủy", key=f"ei_cancel_{iid}", width="stretch"):
        st.rerun()
    if b[1].button("Lưu", type="primary", key=f"ei_save_{iid}", width="stretch", disabled=bool(errs)):
        db.update_income(iid, sid, title, amount, gd, ex, note)
        flash(f"Đã lưu khoản thu **{inc['code']}**.")
        bump("tbl_ver")
        st.rerun()


# ---------- Tổng quan ----------
def empty_state():
    with st.container(border=True):
        st.markdown('<div class="cf-empty"><div class="t">Chưa có dữ liệu</div>'
                    '<div class="s">Bắt đầu bằng khoản thu đầu tiên, hoặc nạp dữ liệu mẫu để xem thử.</div></div>',
                    unsafe_allow_html=True)
        _, a, b, c3, _ = st.columns([0.6, 1.3, 1.3, 1.3, 0.6])
        has_src = bool(db.list_sources())
        a.button("Thêm khoản thu" if has_src else "Tạo nguồn thu đầu tiên", type="primary", width="stretch",
                 on_click=go, args=(P_INC if has_src else P_SRC,), key="es_add")
        if not has_src and b.button("Nạp dữ liệu mẫu", width="stretch", key="es_sample"):
            load_sample()  # gọi trong thân script (không dùng on_click) để dùng đúng CSDL của tài khoản
            st.rerun()
        c3.button("Xem ví dụ có hướng dẫn", width="stretch", on_click=go, args=(P_GUIDE,), key="es_guide")


def cashflow_chart(df):
    w = df[df["status"].isin(db.WAITING_PAY_SET)].copy()
    w["remaining"] = (w["amount"] - w["received_amount"]) / ui.unit_div()
    w = w[w["remaining"] > 0]
    if w.empty:
        st.info("Không có khoản nào đang chờ tiền về.", icon="🎉")
        return
    days = (pd.to_datetime(w["expected_pay_date"]) - pd.Timestamp(date.today())).dt.days

    def idx(d):
        return -1 if d < 0 else (6 if d >= 42 else d // 7)

    def lab(k):
        if k == -1:
            return "Đã quá hạn"
        if k == 6:
            return "Sau 6 tuần"
        return f"{(date.today() + timedelta(days=k * 7)):%d/%m}"
    w["Thời điểm"] = days.map(lambda d: lab(idx(d)))
    order = [lab(k) for k in sorted(set(days.map(idx)))]
    cf = w.groupby("Thời điểm", as_index=False)["remaining"].sum()
    cf["color"] = cf["Thời điểm"].map(lambda t: "Quá hạn" if t == "Đã quá hạn" else "Đúng hạn")
    fig = px.bar(cf, x="Thời điểm", y="remaining", color="color", category_orders={"Thời điểm": order},
                 color_discrete_map={"Quá hạn": "#ef4444", "Đúng hạn": ui.theme()["main"]}, labels={"remaining": ui.unit_label()})
    fig.update_traces(hovertemplate="%{x}<br><b>%{y:,.2f} " + ui.unit_label() + "</b> dự kiến về<extra></extra>")
    fig.update_layout(bargap=0.4, showlegend=False)
    fig.update_xaxes(tickangle=0)
    try:
        fig.update_traces(marker_cornerradius=7)
    except Exception:
        pass
    ui.plot(ui.style_fig(fig, height=300))


def period_range_ui(prefix, host=None):
    host = host or st
    period = host.radio("Kỳ xem", sv.PERIODS, horizontal=True, key=f"{prefix}_period", label_visibility="collapsed")
    custom = None
    if period == "Tùy chọn":
        custom = st.date_input("Chọn khoảng ngày", (date.today() - timedelta(days=30), date.today()),
                               format="DD/MM/YYYY", key=f"{prefix}_custom")
    return sv.period_range(period, custom)



# ---------- Phần sinh động của trang Tổng quan ----------
GOAL_DEFAULT = 20_000_000


def _greeting():
    h = datetime.now(timezone(timedelta(hours=7))).hour
    return "Chào buổi sáng" if 5 <= h < 11 else "Chào buổi trưa" if h < 14 else "Chào buổi chiều" if h < 18 else "Chào buổi tối"


def health_score(k):
    """Điểm 0-100: 60% tỷ lệ tiền đã thực nhận + 40% mức độ không trễ hạn (tính trên doanh thu phát sinh)."""
    g = k["generated"]
    if g <= 0:
        return 0, "Chưa có dữ liệu"
    s = round(100 * (0.6 * min(k["received"] / g, 1) + 0.4 * (1 - min(k["overdue"] / g, 1))))
    return s, "Khỏe mạnh 💪" if s >= 75 else "Cần chú ý 👀" if s >= 50 else "Báo động 🚨"


def month_received(df_all):
    m = date.today().strftime("%Y-%m")
    if df_all.empty:
        return 0.0
    d = df_all[(df_all["status"] != "CANCELLED") & (df_all["paid_date"].fillna("").str[:7] == m)]
    return float(d["received_amount"].sum())


def insight_text(df_all, k):
    n_over = int((df_all["status"] == "OVERDUE").sum())
    n_rec = int((df_all["status"] == "PAID_UNRECONCILED").sum())
    rate = k["received"] / k["generated"] * 100 if k["generated"] else 0
    parts = [f"Bạn đã thực nhận <b>{vnd(k['received'])}</b>, tương đương <b>{rate:.0f}%</b> doanh thu phát sinh."]
    if n_over:
        parts.append(f"Có <b>{n_over} khoản trễ hạn</b> nên nhắc đối tác sớm.")
    elif n_rec:
        parts.append(f"Có <b>{n_rec} khoản</b> đã trả nhưng chưa đối soát.")
    else:
        parts.append("Không có khoản nào trễ hạn, dòng tiền đang rất gọn gàng ✨")
    return " ".join(parts)


@ctx_dialog("Đặt mục tiêu thu nhập tháng")
def dlg_goal():
    cur = float(db.get_setting("monthly_goal", GOAL_DEFAULT) or GOAL_DEFAULT)
    v = st.number_input("Số tiền muốn thực nhận mỗi tháng (đ)", min_value=0.0, value=cur, step=1_000_000.0, format="%.0f")
    st.caption("Mục tiêu tính trên số tiền đã thực sự về tài khoản trong tháng.")
    if st.button("Lưu mục tiêu", type="primary", width="stretch"):
        db.set_setting("monthly_goal", str(v))
        flash("Đã cập nhật mục tiêu tháng 🎯")
        st.rerun()


def dashboard_hero(df_all):
    u = st.session_state["user"]
    k = sv.kpis(df_all)
    score, label = health_score(k)
    with st.container(key="cf_hero"):
        c = st.columns([3.6, 1.2], vertical_alignment="center")
        with c[0]:
            st.markdown(f'<div class="cf-hi">{_greeting()}, {html.escape(u["name"])} <span class="wave">👋</span></div>'
                        f'<div class="cf-insight">{insight_text(df_all, k)}</div>', unsafe_allow_html=True)
            b = st.columns([1.3, 1.1, 1.1, 2], gap="small")
            if b[0].button("＋ Thêm khoản thu", key="hero_add"):
                dlg_income_add()
            b[1].button("Đối soát", key="hero_rec", icon=":material/fact_check:", on_click=go, args=(P_REC,))
            b[2].button("Báo cáo", key="hero_rep", icon=":material/bar_chart:", on_click=go, args=(P_REP,))
        c[1].markdown(ui.health_ring(score, label), unsafe_allow_html=True)


def dashboard_goal_badges(df_all):
    goal = float(db.get_setting("monthly_goal", GOAL_DEFAULT) or GOAL_DEFAULT)
    rec_m = month_received(df_all)
    live = df_all[df_all["status"] != "CANCELLED"]
    items = [
        ("🚀", "Khởi động", "Tạo khoản thu đầu tiên", len(live) >= 1),
        ("🌐", "Đa nền tảng", "Có từ 3 nguồn thu", live["source"].nunique() >= 3),
        ("🔍", "Thám tử đối soát", "Đối soát xong 3 khoản", int((live["status"] == "RECONCILED").sum()) >= 3),
        ("💰", "Chục triệu", "Thực nhận từ 10 triệu", live["received_amount"].sum() >= 10_000_000),
        ("🛡️", "Không trễ hạn", "Không còn khoản quá hạn", int((live["status"] == "OVERDUE").sum()) == 0),
        ("🎯", "Về đích", "Đạt mục tiêu tháng", goal > 0 and rec_m >= goal),
    ]
    g = st.columns([1, 2.2], gap="medium")
    with g[0], st.container(border=True):
        a = st.columns([3, 1], vertical_alignment="center")
        with a[0]:
            ui.card_title(f"Mục tiêu tháng {date.today().month}")
        if a[1].button("", key="goal_edit", icon=":material/edit:", help="Đổi mục tiêu"):
            dlg_goal()
        st.markdown(ui.goal_card(rec_m, goal, f"tháng {date.today().month}"), unsafe_allow_html=True)
    with g[1], st.container(border=True):
        n = sum(1 for i in items if i[3])
        ui.card_title(f"Huy hiệu của bạn · {n}/{len(items)}")
        st.markdown(ui.badges_html(items), unsafe_allow_html=True)


def page_dashboard():
    df_all = get_df()
    if not df_all.empty:
        dashboard_hero(df_all)
        st.write("")
    ui.page_title("Tổng quan thu nhập")
    t = st.columns([4.6, 1.9], vertical_alignment="center")
    sources = t[1].multiselect("Nguồn thu", sorted(df_all["source"].unique()) if not df_all.empty else [], key="d_src",
                               placeholder="Tất cả nguồn thu", label_visibility="collapsed")
    start, end = period_range_ui("d", t[0])
    st.write("")
    if df_all.empty:
        empty_state()
        return
    df = sv.filter_df(df_all, start, end, sources)
    k = sv.kpis(df)
    ps, pe = sv.prev_period(start, end)
    kp = sv.kpis(sv.filter_df(df_all, ps, pe, sources)) if ps else None
    th = ui.theme()
    g = st.columns(4, gap="medium")
    ui.gradient_kpi(g[0], "🪙", "Doanh thu phát sinh", vnd(k["generated"]), th["g1"], th["g2"],
                    ui.pct_change(k["generated"], kp["generated"]) if kp else None)
    ui.gradient_kpi(g[1], "✅", "Thu nhập được duyệt", vnd(k["approved"]), "#3b82f6", "#93c5fd")
    ui.gradient_kpi(g[2], "⏳", "Còn chờ thanh toán", vnd(k["waiting"]), "#fb923c", "#fdba74")
    ui.gradient_kpi(g[3], "🐷", "Đã thực nhận", vnd(k["received"]), "#22c55e", "#86efac",
                    ui.pct_change(k["received"], kp["received"]) if kp else None)
    st.write("")
    dashboard_goal_badges(df_all)
    st.write("")
    if df.empty:
        ui.empty_chart_note()
        return
    r1 = st.columns(3, gap="medium")
    with r1[0], st.container(border=True):
        ui.card_title("Thu nhập theo tháng", unit=True)
        ui.chart_monthly(df)
    with r1[1], st.container(border=True):
        ui.card_title("Cơ cấu nguồn thu")
        ui.share_chart(df, "Doanh thu phát sinh")
    with r1[2], st.container(border=True):
        ui.card_title("Trạng thái khoản thu")
        ui.chart_status(df)
    st.write("")
    r2 = st.columns(3, gap="medium")
    with r2[0], st.container(border=True):
        ui.card_title("Thu nhập theo nguồn", unit=True)
        ui.chart_by_source(df)
    with r2[1], st.container(border=True):
        ui.card_title("Tiến độ thu tiền", unit=True)
        parts = ui.chart_collection(df)
        st.markdown(f"**Còn phải thu:** {vnd(parts['Chờ đối soát'] + parts['Còn chờ'] + parts['Trễ hạn'])}")
    with r2[2], st.container(border=True):
        ui.card_title("Dòng tiền dự kiến", unit=True)
        cashflow_chart(df)
    st.write("")
    r3 = st.columns(2, gap="medium")
    with r3[0], st.container(border=True):
        a = st.columns([3, 1.2], vertical_alignment="center")
        with a[0]:
            ui.card_title("Sắp đến hạn")
        a[1].button("Xem tất cả", key="d_all_pay", on_click=go, args=(P_PAY,))
        ui.upcoming_list(df)
    with r3[1], st.container(border=True):
        a = st.columns([3, 1.2], vertical_alignment="center")
        with a[0]:
            ui.card_title("Khoản thu gần đây")
        a[1].button("Xem tất cả", key="d_all_inc", on_click=go, args=(P_INC,))
        ui.recent_list(df)


# ---------- Nguồn thu ----------
def open_source_incomes(name):
    st.session_state["l_src"] = [name]
    st.session_state["nav"] = P_INC


def page_sources():
    t = st.columns([4, 1.5], vertical_alignment="center")
    with t[0]:
        ui.page_title("Nguồn thu")
    if t[1].button("＋ Thêm nguồn thu", type="primary", key="src_add", width="stretch"):
        dlg_source_new()
    srcs = db.list_sources()
    df = get_df()
    st.write("")
    if not srcs:
        with st.container(border=True):
            st.markdown('<div class="cf-empty"><div class="t">Chưa có nguồn thu</div>'
                        '<div class="s">Nguồn thu là nơi tiền đến từ đâu: YouTube, TikTok, khách hàng freelance...</div></div>',
                        unsafe_allow_html=True)
        return
    live = df[df["status"] != "CANCELLED"] if not df.empty else df
    with st.container(border=True):
        c = st.columns(3)
        c[0].markdown(f"**Số nguồn thu:** {len(srcs)}")
        c[1].markdown(f"**Tổng doanh thu:** {vnd(live['amount'].sum() if len(live) else 0)}")
        c[2].markdown(f"**Đã thực nhận:** {vnd(live['received_amount'].sum() if len(live) else 0)}")
    st.write("")
    for i in range(0, len(srcs), 3):
        cols = st.columns(3, gap="medium")
        for col, s in zip(cols, srcs[i:i + 3]):
            d = live[live["source"] == s["name"]] if len(live) else live
            with col, st.container(border=True):
                st.markdown(
                    f'<div class="cf-src"><div class="top"><div class="ic">{src_icon(s)}</div><div><div class="nm">{html.escape(s["name"])}</div>'
                    f'<div class="tp">{html.escape(s["source_type"])} · hạn {s["pay_days"]} ngày</div></div></div>'
                    f'<div class="amt">{vnd(d["amount"].sum() if len(d) else 0)}</div>'
                    f'<div class="sub">Đã nhận {vnd(d["received_amount"].sum() if len(d) else 0)} · {len(d)} khoản</div></div>',
                    unsafe_allow_html=True)
                st.button("Xem khoản thu", key=f"srcgo_{s['id']}", on_click=open_source_incomes, args=(s["name"],),
                          type="primary", width="stretch")
                b = st.columns(2)
                if b[0].button("Chỉnh sửa", key=f"srcedit_{s['id']}", width="stretch"):
                    dlg_source_edit(s["id"])
                if b[1].button("Xóa", key=f"srcdel_{s['id']}", width="stretch"):
                    n = db.count_incomes_of_source(s["id"])
                    dlg_delete("source", s["id"], f"nguồn '{s['name']}'",
                               f"{n} khoản thu thuộc nguồn này sẽ bị xóa theo." if n else "")


# ---------- Khoản thu ----------
def page_incomes():
    t = st.columns([3.2, 1.4, 1.6], vertical_alignment="center")
    with t[0]:
        ui.page_title("Quản lý khoản thu")
    srcs = db.list_sources()
    if t[1].button("Nhập dữ liệu", key="inc_import", width="stretch", disabled=not srcs):
        dlg_import()
    if t[2].button("＋ Thêm khoản thu", type="primary", key="inc_add", width="stretch", disabled=not srcs):
        dlg_income_add()
    st.write("")
    if not srcs:
        st.warning("Hãy tạo ít nhất một nguồn thu ở trang **Nguồn thu** trước.", icon="👉")
        st.button("Tới trang Nguồn thu", on_click=go, args=(P_SRC,), key="inc_goto_src")
        return
    df = get_df()
    if df.empty:
        with st.container(border=True):
            st.markdown('<div class="cf-empty"><div class="t">Chưa có khoản thu nào</div>'
                        '<div class="s">Bấm <b>＋ Thêm khoản thu</b> hoặc <b>Nhập dữ liệu</b> để bắt đầu.</div></div>',
                        unsafe_allow_html=True)
        return
    with st.container(border=True):
        c = st.columns([4.6, 1.5, 1.5, 2.1], vertical_alignment="center")
        with c[0]:
            start, end = period_range_ui("l", c[0])
        fst = c[1].multiselect("Trạng thái", list(STATUS_LABEL), format_func=status_txt, key="l_st",
                               placeholder="Tất cả trạng thái", label_visibility="collapsed")
        fs = c[2].multiselect("Nguồn", sorted(df["source"].unique()), key="l_src", placeholder="Tất cả nguồn thu",
                              label_visibility="collapsed")
        q = c[3].text_input("Tìm kiếm", key="l_q", placeholder="🔍  Tìm theo mã, nội dung...", label_visibility="collapsed")
    f = sv.filter_df(df, start, end, fs, fst)
    if q.strip():
        m = (f["code"].str.contains(q.strip(), case=False, na=False, regex=False)
             | f["title"].fillna("").str.contains(q.strip(), case=False, na=False, regex=False))
        f = f[m]
    f = f.sort_values(["generated_date", "id"], ascending=False)
    live = f[f["status"] != "CANCELLED"]
    st.write("")
    with st.container(border=True):
        st.caption(f"Hiển thị {len(f)} khoản · Tổng {vnd(live['amount'].sum())} · Còn phải thu "
                   f"{vnd((live['amount'] - live['received_amount']).sum())}")
        ev = ui.income_table(f, f"inc_tbl_{st.session_state.get('tbl_ver', 0)}", selectable=True)
    sel = ev.selection.rows if ev is not None else []
    if sel and sel[0] < len(f):
        income_detail(int(f.iloc[sel[0]]["id"]))
    elif not f.empty:
        st.caption("Bấm vào một dòng trong bảng để xem chi tiết, đổi trạng thái, sửa hoặc xóa.")


def income_detail(iid):
    inc = db.get_income(iid)
    if not inc:
        return
    remaining = max(inc["amount"] - inc["received_amount"], 0)
    exp = date.fromisoformat(inc["expected_pay_date"]).strftime("%d/%m/%Y") if inc["expected_pay_date"] else "-"
    st.write("")
    with st.container(border=True):
        c = st.columns([4, 0.9, 0.9], vertical_alignment="center")
        c[0].markdown(f"#### {inc['code']} · {inc['source_name']}" + (f" · {inc['title']}" if inc["title"] else ""))
        if c[1].button("Sửa", key=f"ei_edit_{iid}", width="stretch"):
            dlg_income_edit(iid)
        if c[2].button("Xóa", key=f"ei_del_{iid}", width="stretch"):
            dlg_delete("income", iid, f"khoản thu {inc['code']}")
        st.markdown(f"Số tiền **{vnd(inc['amount'])}** · Đã nhận **{vnd(inc['received_amount'])}** · "
                    f"Còn lại **{vnd(remaining)}** · Hạn dự kiến **{exp}**")
        st.progress(min(inc["received_amount"] / inc["amount"], 1.0) if inc["amount"] else 0)
        status_actions(iid, f"inc_{iid}")
        with st.expander("Lịch sử thay đổi trạng thái"):
            h = pd.DataFrame(db.history_of(iid))
            h["from_status"] = h["from_status"].map(lambda s_: status_txt(s_) if isinstance(s_, str) and s_ else "—")
            h["to_status"] = h["to_status"].map(status_txt)
            st.dataframe(h[["changed_at", "from_status", "to_status", "note"]].rename(columns={
                "changed_at": "Thời điểm", "from_status": "Từ", "to_status": "Sang", "note": "Ghi chú"}), hide_index=True)


def income_add_form(srcs):
    v = st.session_state.get("inc_ver", 0)
    k = lambda n: f"ia_{n}_{v}"
    ids = [s["id"] for s in srcs]
    c1, c2 = st.columns(2)
    sid = c1.selectbox("Nguồn thu", ids, format_func=lambda i: next(s["name"] for s in srcs if s["id"] == i), key=k("src"))
    src = next(s for s in srcs if s["id"] == sid)
    amount = c2.number_input("Số tiền (VND)", 0, sv.MAX_AMOUNT, 0, 100_000, key=k("amt"),
                             help="Nhập số nguyên bằng VND, không dùng dấu chấm hay phẩy. VD: 8000000")
    if amount > 0:
        ui.words_box(amount)
    gdate = c1.date_input("Ngày phát sinh", date.today(), max_value=date.today(), format="DD/MM/YYYY", key=k("gd"))
    title = c2.text_input("Nội dung", max_chars=120, key=k("title"), placeholder="VD: Doanh thu quảng cáo tháng 10")
    with st.expander("Tùy chọn khác"):
        o1, o2, o3 = st.columns(3)
        code = o1.text_input("Mã khoản thu", max_chars=20, key=k("code"),
                             placeholder=f"Để trống = {db.next_code(src['name'])}",
                             help="Mã dùng để đối soát. Nên ghi mã này vào nội dung chuyển khoản.")
        status = o2.selectbox("Trạng thái ban đầu", ["GENERATED", "UNDER_REVIEW", "APPROVED"], format_func=status_txt,
                              key=k("status"))
        auto = o3.toggle(f"Tự tính hạn ({src['pay_days']} ngày)", value=True, key=k("auto"))
        if auto:
            exp = gdate + timedelta(days=int(src["pay_days"]))
            st.caption(f"Hạn thanh toán dự kiến: {exp:%d/%m/%Y}")
        else:
            exp = st.date_input("Hạn thanh toán dự kiến", gdate + timedelta(days=14), format="DD/MM/YYYY", key=k("exp"))
    errs, warns = sv.validate_income(sid, amount, gdate, exp, code, title)
    if amount == 0:
        errs = [e for e in errs if e != "Số tiền phải lớn hơn 0."]
    dups = sv.find_duplicate_incomes(sid, amount, gdate) if amount > 0 else []
    ui.show_msgs(errs, warns)
    confirm = True
    if dups:
        st.warning(f"Đã có khoản cùng nguồn, số tiền và ngày: {', '.join(dups)}. Có thể bạn đang nhập trùng.", icon="🔁")
        confirm = st.checkbox("Không phải khoản trùng, vẫn thêm", key=k("dup"))
    ready = amount > 0 and not errs and confirm
    b = st.columns([1, 1, 2.2])
    if b[0].button("Hủy", key=k("cancel"), width="stretch"):
        st.rerun()
    if b[1].button("Lưu", type="primary", disabled=not ready, key=k("btn"), width="stretch"):
        try:
            iid = db.add_income(sid, amount, gdate, title, "GENERATED", code.strip().upper() or None, exp.isoformat())
            if status != "GENERATED":
                db.change_status(iid, status, "Trạng thái ban đầu")
                with db.conn() as c:
                    c.execute("UPDATE incomes SET expected_pay_date=? WHERE id=?", (exp.isoformat(), iid))
            flash(f"Đã thêm khoản thu **{db.get_income(iid)['code']}** · {sv.vnd_base(amount)}.")
            bump("inc_ver")
            bump("tbl_ver")
        except ValueError as e:
            flash(str(e), "error")
        st.rerun()


# ---------- Cài đặt ----------
def page_settings():
    ui.page_title("Cài đặt")
    st.write("")
    code, rate = sv.cur()
    with st.container(border=True):
        ui.card_title("Cài đặt chung")
        codes = list(sv.CURRENCIES)
        new_code = st.selectbox("Đơn vị tiền tệ hiển thị", codes, index=codes.index(code), key="set_cur",
                                format_func=lambda c_: sv.CURRENCIES[c_]["label"])
        if new_code != "VND":
            saved = db.get_setting(f"rate_{new_code}", str(sv.CURRENCIES[new_code]["rate"]))
            new_rate = st.number_input(f"Tỷ giá: 1 {new_code} = ... VND", min_value=1.0, value=float(saved), step=100.0,
                                       key=f"set_rate_{new_code}", help="Bạn tự đặt tỷ giá. Hệ thống chỉ quy đổi để hiển thị.")
            if abs(new_rate - float(saved)) > 1e-9:
                db.set_setting(f"rate_{new_code}", new_rate)
                db.set_setting("rate", new_rate)
                st.rerun()
        if new_code != code:
            db.set_setting("currency", new_code)
            if new_code != "VND":
                db.set_setting("rate", db.get_setting(f"rate_{new_code}", str(sv.CURRENCIES[new_code]["rate"])))
            st.rerun()
        st.caption("Số liệu nhập và lưu bằng **VND**. Khi chọn đơn vị khác, hệ thống chỉ quy đổi để hiển thị theo tỷ giá bạn đặt. "
                   "Ô nhập số tiền luôn tính bằng VND.")
    st.write("")
    with st.container(border=True):
        ui.card_title("Giao diện")
        st.markdown("Màu sắc chủ đề")
        names = list(ui.THEMES)
        cur_theme = db.get_setting("theme", ui.DEFAULT_THEME)
        pick = st.radio("Màu chủ đề", names, index=names.index(cur_theme) if cur_theme in names else 0, horizontal=True,
                        key="set_theme", label_visibility="collapsed", format_func=lambda n: f"{ui.THEMES[n]['emoji']} {n}")
        st.markdown('<div class="cf-swatch"></div>', unsafe_allow_html=True)
        if pick != cur_theme:
            db.set_setting("theme", pick)
            st.rerun()
    st.write("")
    with st.container(border=True):
        ui.card_title("Dữ liệu")
        data_tools("set")


def page_payments():
    ui.page_title("Thanh toán")
    st.write("")
    n = db.refresh_overdue()
    if n:
        st.warning(f"Hệ thống vừa đánh dấu {n} khoản **trễ hạn** do quá ngày dự kiến.", icon="🚨")
    df = get_df()
    if df.empty:
        st.info("Chưa có khoản thu nào.", icon="📭")
        return
    fs = st.multiselect("Nguồn thu", sorted(df["source"].unique()), key="p_src", placeholder="Tất cả nguồn thu",
                        label_visibility="collapsed")
    f = df[df["source"].isin(fs)] if fs else df
    g_wait = f[f["status"].isin(db.WAITING_PAY_SET)].sort_values("expected_pay_date")
    g_appr = f[f["status"] == "APPROVED"]
    g_pend = f[f["status"].isin(["PENDING_PAYMENT", "PARTIALLY_PAID"])]
    g_over = f[f["status"] == "OVERDUE"]
    tabs = st.tabs([f"Lịch dự kiến ({len(g_wait)})", f"Đã duyệt ({len(g_appr)})",
                    f"Chờ thanh toán ({len(g_pend)})", f"Trễ hạn ({len(g_over)})"])
    with tabs[0]:
        if g_wait.empty:
            st.success("Không có khoản nào đang chờ tiền về.", icon="🎉")
        else:
            cashflow_chart(f)
            ui.income_table(g_wait, "pay_sched", days_left=True)
    for tab, d, key in zip(tabs[1:], [g_appr, g_pend, g_over], ["pay_a", "pay_p", "pay_o"]):
        with tab:
            if d.empty:
                st.success("Không có khoản nào.", icon="🎉")
            else:
                ui.income_table(d, key)
    with st.expander("Cập nhật nhanh trạng thái"):
        open_df = df[~df["status"].isin(["RECONCILED", "CANCELLED"])]
        iid = pick_income(open_df, "pay_pick")
        if iid:
            status_actions(iid, f"pay_{iid}")


# ---------- Đối soát ----------
def page_recon():
    ui.page_title("Đối soát", "Khớp khoản thu với giao dịch trên sao kê ngân hàng.")
    st.write("")
    bd = sv.bank_df()
    n_new = int((bd["match_status"] == "NEW").sum()) if not bd.empty else 0
    n_rev = int(bd["match_status"].isin(["REVIEW", "UNMATCHED"]).sum()) if not bd.empty else 0
    n_ok = int((bd["match_status"] == "MATCHED").sum()) if not bd.empty else 0
    pending = n_new + n_rev

    c = st.columns([1.5, 1.5, 4], vertical_alignment="center")
    if c[0].button("Dùng sao kê mẫu", key="use_sample_bank"):
        a, d, _ = sv.import_bank_rows(sv.sample_bank_df(), dict(txn_date="Ngày giao dịch", amount="Ghi có",
                                                                description="Nội dung giao dịch"))
        flash(f"Đã nạp {a} giao dịch tiền vào" + (f" (bỏ qua {d} trùng)" if d else "") + ". Bấm Chạy đối soát.")
        st.rerun()
    if c[1].button("Chạy đối soát", type="primary", disabled=pending == 0, key="run_recon"):
        r = sv.run_auto_reconcile(st.session_state.get("rc_tol", 3.0), st.session_state.get("rc_win", 10))
        flash(f"**{r['matched']}** tự ghép · **{r['review']}** cần kiểm tra · **{r['unmatched']}** không khớp khoản nào.")
        if r["matched"]:
            st.session_state["_celebrate"] = f"Tự ghép thành công {r['matched']} khoản 🎉"
        st.rerun()
    c[2].caption(f"{n_new} chờ đối soát · {n_rev} cần kiểm tra · {n_ok} đã khớp")

    with st.expander("Thêm sao kê"):
        t1, t2 = st.tabs(["Tải file", "Nhập tay một giao dịch"])
        with t1:
            up = st.file_uploader("Chọn sao kê (.csv, .xlsx)", type=["csv", "xlsx", "xls"], key="bank_file")
            st.download_button("Tải sao kê mẫu", sv.sample_files()["bank_statement.csv"][0], "bank_statement.csv",
                               "text/csv", key="dl_bank")
            if up:
                try:
                    df = sv.read_table(up)
                except Exception as e:
                    st.error(str(e))
                    df = None
                if df is not None:
                    cols = list(df.columns)
                    g = lambda k_: sv.guess_column(df.columns, sv.BANK_ALIASES[k_])
                    idx = lambda k_: cols.index(g(k_)) if g(k_) in cols else 0
                    cc = st.columns(3)
                    m_date = cc[0].selectbox("Cột ngày", cols, idx("txn_date"), key="b_date")
                    m_amt = cc[1].selectbox("Cột tiền vào", cols, idx("amount"), key="b_amt")
                    m_desc = cc[2].selectbox("Cột nội dung", cols, idx("description"), key="b_desc")
                    cmap = dict(txn_date=m_date, amount=m_amt, description=m_desc)
                    pv = sv.preview_bank_rows(df, cmap)
                    ok = int(pv["Kết quả"].str.startswith("✅").sum())
                    st.caption(f"✅ {ok} tiền vào hợp lệ · ⏭️ {int(pv['Kết quả'].str.startswith('⏭️').sum())} trùng · "
                               f"➖ {int(pv['Kết quả'].str.startswith(('➖', '❌')).sum())} bỏ qua")
                    st.dataframe(pv, hide_index=True,
                                 column_config={"Số tiền": st.column_config.NumberColumn(format="localized")})
                    if st.button(f"Đọc {ok} giao dịch tiền vào", type="primary", key="bank_commit", disabled=ok == 0):
                        a, d, s_ = sv.import_bank_rows(df, cmap)
                        flash(f"Đã đọc {a} giao dịch tiền vào (bỏ qua {s_} dòng, {d} trùng).")
                        st.rerun()
        with t2:
            v = st.session_state.get("txn_ver", 0)
            cc = st.columns([1, 1.4, 3])
            d = cc[0].date_input("Ngày", date.today(), max_value=date.today(), format="DD/MM/YYYY", key=f"tx_d_{v}")
            a = cc[1].number_input("Số tiền (đồng)", 0, sv.MAX_AMOUNT, 0, 100_000, key=f"tx_a_{v}")
            desc = cc[2].text_input("Nội dung chuyển khoản", key=f"tx_s_{v}", max_chars=200,
                                    placeholder="VD: GOOGLE ADSENSE YT001")
            errs = ["x"]
            if a > 0:
                ui.words_box(a)
                errs, warns = sv.validate_txn(a, d, desc)
                ui.show_msgs(errs, warns)
            if st.button("Thêm giao dịch", key=f"tx_b_{v}", type="primary", disabled=bool(errs)):
                db.add_bank_txn(d, a, desc)
                flash(f"Đã thêm giao dịch {vnd(a)}.")
                bump("txn_ver")
                st.rerun()
    with st.expander("Tùy chỉnh đối soát"):
        cc = st.columns(2)
        cc[0].slider("Ngưỡng trừ phí (%)", 0.0, 10.0, 3.0, 0.5, key="rc_tol",
                     help="Ngưỡng nhận thiếu có thể do phí: giao dịch thấp hơn số phải thu trong ngưỡng này được gợi ý là 'trừ phí'.")
        cc[1].slider("Lệch ngày cho phép (± ngày)", 1, 30, 10, key="rc_win",
                     help="Chỉ ghép giao dịch nằm trong khoảng ngày quanh hạn dự kiến nhận tiền.")
        st.caption("Hệ thống chỉ tự xác nhận khi khớp duy nhất và đúng số tiền. Các trường hợp còn lại để bạn quyết định.")

    bd = sv.bank_df()
    if bd.empty:
        st.info("Chưa có sao kê. Bấm **Dùng sao kê mẫu** hoặc mở **Thêm sao kê**.", icon="🏦")
        return
    todo = bd[bd["match_status"].isin(["REVIEW", "UNMATCHED"])]
    ui.section(f"Cần kiểm tra ({len(todo)})")
    if todo.empty:
        st.success("Không có giao dịch nào cần kiểm tra.", icon="🎉")
    incs = get_df()
    open_incs = incs[incs["status"].isin(db.AWAITING_MONEY_SET)] if not incs.empty else incs
    for _, t in todo.iterrows():
        with st.container(border=True):
            st.markdown(f"**{pd.to_datetime(t['txn_date']):%d/%m/%Y} · {vnd(t['amount'])}** — "
                        f"{t['description'] or '(không có nội dung)'}")
            if t["suggestion"]:
                st.caption(f"💡 {t['suggestion']}")
            if open_incs.empty:
                st.caption("Chưa có khoản thu nào đang chờ tiền để ghép.")
                continue
            opts = {int(r["id"]): f"{income_label(r)} · còn {vnd(r['amount'] - r['received_amount'])}"
                    for _, r in open_incs.iterrows()}
            cc = st.columns([4, 1, 1, 1, 1])
            hint = re.search(r"Gợi ý: (\w+)", t["suggestion"] or "")
            keys = list(opts)
            default = next((i for i, kk in enumerate(keys)
                            if hint and opts[kk].startswith(hint.group(1) + " ·")), 0)  # chọn sẵn khoản được gợi ý
            sel = cc[0].selectbox("Ghép với", keys, index=default, format_func=lambda i: opts[i], key=f"sel_{t['id']}",
                                  label_visibility="collapsed")
            if cc[1].button("Nhận đủ", key=f"full_{t['id']}", help="Số tiền khớp, xác nhận đã nhận"):
                db.apply_match(int(t["id"]), sel, "full", "Người dùng xác nhận")
                st.rerun()
            if cc[2].button("Trừ phí", key=f"fee_{t['id']}", help="Nhận thiếu do phí: chấp nhận chênh lệch"):
                db.apply_match(int(t["id"]), sel, "fee", "Người dùng chấp nhận chênh lệch (phí)")
                st.rerun()
            if cc[3].button("Một phần", key=f"part_{t['id']}", help="Chỉ là một phần, vẫn chờ phần còn lại"):
                db.apply_match(int(t["id"]), sel, "partial", "Người dùng ghi nhận thanh toán một phần")
                st.rerun()
            if cc[4].button("Bỏ qua", key=f"ign_{t['id']}", help="Giao dịch không liên quan đến thu nhập"):
                db.set_txn_status(int(t["id"]), "IGNORED", "Người dùng bỏ qua")
                st.rerun()

    matched = bd[bd["match_status"] == "MATCHED"]
    with st.expander(f"Đã khớp ({len(matched)})"):
        if matched.empty:
            st.caption("Chưa có giao dịch nào được ghép.")
        for _, t in matched.iterrows():
            cc = st.columns([5, 1])
            cc[0].write(f"{pd.to_datetime(t['txn_date']):%d/%m/%Y} · {vnd(t['amount'])} → **{t['income_code']}** · {t['description']}")
            if cc[1].button("Hủy ghép", key=f"un_{t['id']}"):
                db.unmatch(int(t["id"]))
                flash("Đã hủy ghép, khoản thu được hoàn về trạng thái trước.")
                st.rerun()
    with st.expander("Tất cả giao dịch và nhật ký"):
        lab = {"NEW": "⚪ Chưa đối soát", "MATCHED": "🟢 Đã ghép", "REVIEW": "🟠 Cần kiểm tra",
               "UNMATCHED": "🔴 Không khớp", "IGNORED": "⚫ Đã bỏ qua"}
        show = pd.DataFrame({"#": bd["id"], "Ngày": pd.to_datetime(bd["txn_date"]), "Số tiền (đ)": bd["amount"],
                             "Nội dung": bd["description"], "Kết quả": bd["match_status"].map(lab), "Khớp với": bd["income_code"]})
        st.dataframe(show, hide_index=True, column_config={
            "Số tiền (đ)": st.column_config.NumberColumn(format="localized"),
            "Ngày": st.column_config.DateColumn(format="DD/MM/YYYY")})
        tid = st.selectbox("Xóa giao dịch", bd["id"].tolist(), key="del_txn_pick", format_func=lambda i: (
            f"#{i} · {bd[bd['id'] == i]['txn_date'].iloc[0]} · {vnd(bd[bd['id'] == i]['amount'].iloc[0])}"))
        if st.button("Xóa giao dịch đã chọn", key="del_txn_btn"):
            dlg_delete("txn", int(tid), f"giao dịch #{tid}", "Nếu đã ghép, khoản thu sẽ được hoàn về trạng thái trước.")
        lg = sv.recon_log_df()
        if not lg.empty:
            st.markdown("**Nhật ký đối soát**")
            st.dataframe(lg[["ts", "income_code", "action", "amount", "diff", "note"]].rename(columns={
                "ts": "Thời điểm", "income_code": "Khoản thu", "action": "Hành động", "amount": "Số tiền (đ)",
                "diff": "Chênh lệch / còn lại (đ)", "note": "Ghi chú"}), hide_index=True,
                column_config={"Số tiền (đ)": st.column_config.NumberColumn(format="localized"),
                               "Chênh lệch / còn lại (đ)": st.column_config.NumberColumn(format="localized")})


# ---------- Báo cáo ----------
def build_excel(df, live, k):
    summary = pd.DataFrame({"Chỉ tiêu": ["Doanh thu phát sinh", "Thu nhập được duyệt", "Còn chờ thanh toán",
                                          "Chờ đối soát", "Tiền đã thực nhận"],
                            "Giá trị (đ)": [k["generated"], k["approved"], k["waiting"], k["unreconciled"], k["received"]]})
    monthly = live.groupby(["month", "source"], as_index=False)["amount"].sum()
    by_src = live.groupby("source", as_index=False)["amount"].sum()
    out = df.assign(status=df["status"].map(STATUS_LABEL)).drop(columns=["id"])
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        summary.to_excel(xw, sheet_name="Tong hop", index=False)
        out.to_excel(xw, sheet_name="Khoan thu", index=False)
        by_src.rename(columns={"source": "Nguon", "amount": "Doanh thu"}).to_excel(xw, sheet_name="Theo nguon", index=False)
        monthly.to_excel(xw, sheet_name="Theo thang", index=False)
        sv.bank_df().to_excel(xw, sheet_name="Sao ke", index=False)
        sv.recon_log_df().to_excel(xw, sheet_name="Lich su doi soat", index=False)
    return buf.getvalue(), out


def page_reports():
    df_all = get_df()
    if df_all.empty:
        ui.page_title("Báo cáo")
        st.info("Chưa có dữ liệu để lập báo cáo.", icon="📭")
        return
    ui.page_title("Báo cáo")
    c = st.columns([4.6, 1.9], vertical_alignment="center")
    period = c[0].radio("Kỳ báo cáo", sv.PERIODS, horizontal=True, key="r_period", label_visibility="collapsed")
    sources = c[1].multiselect("Nguồn thu", sorted(df_all["source"].unique()), key="r_src",
                               placeholder="Tất cả nguồn thu", label_visibility="collapsed")
    custom = None
    if period == "Tùy chọn":
        custom = st.date_input("Chọn khoảng ngày", (date.today() - timedelta(days=30), date.today()),
                               format="DD/MM/YYYY", key="r_custom")
    start, end = sv.period_range(period, custom)
    df = sv.filter_df(df_all, start, end, sources)
    if df.empty:
        ui.empty_chart_note()
        return
    live = df[df["status"] != "CANCELLED"]
    k = sv.kpis(df)
    st.write("")
    cc = st.columns(4)
    ui.kpi(cc[0], "Doanh thu phát sinh", vnd(k["generated"]), f"{len(live)} khoản thu")
    ui.kpi(cc[1], "Được duyệt", vnd(k["approved"]))
    ui.kpi(cc[2], "Đã thực nhận", vnd(k["received"]), "", "#10b981")
    ui.kpi(cc[3], "Chờ thanh toán", vnd(k["waiting"]))

    st.write("")
    xl, out = build_excel(df, live, k)
    bar = st.columns([1.7, 1.2, 1.7, 3.4], vertical_alignment="bottom")
    metric = bar[0].selectbox("Chỉ số", sv.METRICS, key="r_metric")
    bar[1].download_button("Tải Excel", xl, f"creatorflow_bao_cao_{date.today()}.xlsx",
                           "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", type="primary")
    bar[2].download_button("Tải CSV", out.to_csv(index=False).encode("utf-8-sig"), f"khoan_thu_{date.today()}.csv", "text/csv")

    t1, t2, t3 = st.tabs(["Xu hướng", "Nguồn và trạng thái", "Tăng trưởng và trả chậm"])
    with t1:
        x = st.columns([2.6, 2, 1.8], vertical_alignment="bottom")
        gran = x[0].segmented_control("Độ chi tiết", ["Tháng", "Tuần", "Ngày"], default="Tháng", key="r_gran") or "Tháng"
        kind = x[1].segmented_control("Kiểu", KINDS, default="Cột", key="r_kind") or "Cột"
        split = x[2].toggle("Chia màu theo nguồn", value=True, key="r_split")
        ui.main_chart(df, metric, gran, kind, split)
    with t2:
        a, b = st.columns(2)
        with a:
            ui.share_chart(df, metric)
        with b:
            ui.main_chart(df, metric, "Trạng thái", "Cột", False)
    with t3:
        l, r = st.columns(2)
        with l:
            g, _ = ui.build_chart_df(df, metric, "Tháng", False)
            tm = g.groupby(["key", "x"], as_index=False)["value"].sum().sort_values("key")
            tm["Tăng trưởng (%)"] = (tm["value"].pct_change() * 100).round(1)
            if len(tm) >= 2:
                fig = px.line(tm.dropna(), x="x", y="Tăng trưởng (%)", markers=True, color_discrete_sequence=ui.palette())
                fig.update_traces(hovertemplate="%{x}<br><b>%{y:+.1f}%</b> so với tháng trước<extra></extra>")
                ui.plot(ui.style_fig(fig, "Tăng trưởng theo tháng", unit="%"))
            else:
                st.info("Cần dữ liệu từ 2 tháng trở lên để tính tăng trưởng.", icon="ℹ️")
            tshow = tm[["x", "value", "Tăng trưởng (%)"]].copy()
            tshow["value"] = tshow["value"].round(1)
            tshow["Tăng trưởng (%)"] = tshow["Tăng trưởng (%)"].map(lambda v_: "—" if pd.isna(v_) else f"{v_:+.1f}%")
            st.dataframe(tshow.rename(columns={"x": "Tháng", "value": f"Giá trị ({ui.unit_label()})"}), hide_index=True)
        with r:
            d = live.dropna(subset=["paid_date", "expected_pay_date"]).copy()
            d["delay"] = (pd.to_datetime(d["paid_date"]) - pd.to_datetime(d["expected_pay_date"])).dt.days
            slow = d.groupby("source", as_index=False).agg(delay=("delay", "mean"))
            od = live[live["status"] == "OVERDUE"].groupby("source").size().rename("od")
            slow = slow.merge(od, left_on="source", right_index=True, how="outer").fillna(0)
            if slow.empty:
                st.info("Chưa có dữ liệu về độ trễ thanh toán.", icon="ℹ️")
            else:
                slow["Mức"] = slow["delay"].map(lambda d_: "Đúng hạn / sớm" if d_ <= 0 else "Trễ nhẹ (1–7 ngày)" if d_ <= 7 else "Trễ nhiều (>7 ngày)")
                fig = px.bar(slow, x="source", y="delay", color="Mức", labels={"source": "", "delay": "Số ngày"},
                             color_discrete_map={"Đúng hạn / sớm": "#10b981", "Trễ nhẹ (1–7 ngày)": "#f59e0b", "Trễ nhiều (>7 ngày)": "#ef4444"})
                fig.update_traces(hovertemplate="%{x}<br><b>%{y:.1f} ngày</b> so với hạn dự kiến<extra></extra>")
                ui.plot(ui.style_fig(fig, "Số ngày trễ trung bình (âm = trả sớm)", unit="ngày"))
                st.dataframe(slow.rename(columns={"source": "Nguồn", "delay": "Số ngày trễ TB", "od": "Khoản đang trễ"}).drop(columns=["Mức"]).round(1),
                             hide_index=True)


# ---------- Hướng dẫn và ví dụ mẫu ----------
SCENARIOS = {
    "Ví dụ 1: tiền về đúng và đủ": dict(code="VD001", source="YouTube (ví dụ)", platform="YouTube", amount=8_000_000,
                                        title="Doanh thu quảng cáo YouTube tháng 11 (ví dụ)", bank=8_000_000,
                                        desc="GOOGLE ADSENSE VD001 THANH TOAN", fee=False),
    "Ví dụ 2: tiền về thiếu do phí": dict(code="VD002", source="TikTok (ví dụ)", platform="TikTok", amount=4_000_000,
                                          title="Hoa hồng TikTok Affiliate (ví dụ)", bank=3_880_000,
                                          desc="TIKTOK SHOP VD002 (da tru phi)", fee=True),
}


def scen_rows(sc):
    with db.conn() as c:
        inc = c.execute("SELECT id, status FROM incomes WHERE code=?", (sc["code"],)).fetchone()
        txn = c.execute("SELECT * FROM bank_txns WHERE description LIKE ? ORDER BY id DESC LIMIT 1",
                        (f"%{sc['code']}%",)).fetchone()
    return (dict(inc) if inc else None), (dict(txn) if txn else None)


def scen_stage(sc):
    """Suy ra bước hiện tại từ dữ liệu thật trong CSDL (0..4, 5 = cần quyết định, 6 = hoàn tất, -1 = trạng thái khác)."""
    inc, txn = scen_rows(sc)
    if not inc:
        return 0
    s_ = inc["status"]
    if s_ in ("GENERATED", "UNDER_REVIEW"):
        return 1
    if s_ == "APPROVED":
        return 2
    if s_ in ("PENDING_PAYMENT", "OVERDUE"):
        return 3
    if s_ == "PAID_UNRECONCILED":
        return 5 if (txn and txn["match_status"] in ("REVIEW", "UNMATCHED", "NEW")) else 4
    if s_ in ("RECONCILED", "PARTIALLY_PAID"):
        return 6
    return -1


def scen_steps(sc):
    P, A, B, code = sc["platform"], vnd(sc["amount"]), vnd(sc["bank"]), sc["code"]
    diff = sc["amount"] - sc["bank"]
    steps = [
        ("Ghi nhận khoản thu", f"Cuối tháng, {P} báo Minh kiếm được {A}. Minh ghi khoản này vào CreatorFlow để không bỏ sót.",
         "Làm thật: trang Khoản thu → Thêm khoản thu.", f"Thêm khoản thu {A}",
         f"Khoản {code} xuất hiện ở trạng thái Phát sinh: mới là con số trên báo cáo của {P}, chưa phải tiền trong tay."),
        (f"{P} xác nhận sẽ trả", f"Sau khi kiểm tra, {P} xác nhận sẽ thanh toán khoản này.",
         "Làm thật: bấm vào khoản thu, chọn chuyển sang Được duyệt.", "Chuyển sang Được duyệt",
         "Đã duyệt: có người hứa trả, nhưng tiền vẫn chưa về."),
        ("Đưa vào lịch chờ thanh toán", "Khoản đã duyệt được đặt hạn nhận tiền. Từ giờ hệ thống tự nhắc, và tự đánh dấu "
         "Trễ hạn nếu quá ngày mà tiền chưa về.", "Làm thật: trang Thanh toán, hoặc đổi trạng thái sang Chờ thanh toán.",
         "Chuyển sang Chờ thanh toán", "Đã có hạn thanh toán dự kiến."),
        (f"{P} báo đã chuyển tiền", f"{P} thông báo đã chuyển tiền. Nhưng Minh chưa kiểm tra ngân hàng nên chưa chắc tiền đã về.",
         "Làm thật: đổi trạng thái sang Đã thanh toán / chờ đối soát.", f"Ghi nhận: {P} báo đã trả",
         "Chờ đối soát: đang đợi bằng chứng từ ngân hàng."),
        ("Sao kê ngân hàng có giao dịch mới",
         (f"Minh tải sao kê. Có một giao dịch tiền vào {B}, nội dung ghi {code}. Hệ thống so mã, số tiền và ngày để tự ghép."
          if not sc["fee"] else
          f"Minh tải sao kê. Có giao dịch tiền vào {B}, nội dung ghi {code}, ít hơn {A}. Hệ thống thử ghép."),
         "Làm thật: trang Đối soát → Thêm sao kê → Chạy đối soát.", "Thêm giao dịch và chạy đối soát",
         ("Hệ thống tự ghép vì mã, số tiền và ngày đều khớp." if not sc["fee"] else
          "Hệ thống không tự xác nhận vì tiền về thiếu.")),
    ]
    if sc["fee"]:
        steps.append(("Bạn quyết định",
                      f"Tiền về {B}, thiếu {vnd(diff)} so với {A} ({diff / sc['amount']:.0%}). Có thể đó là phí {P} đã trừ, "
                      f"hoặc mới trả một phần. Hệ thống không đoán bừa mà để bạn quyết định. Minh biết {P} có trừ phí nên chọn Trừ phí.",
                      "Làm thật: trang Đối soát → mục Cần kiểm tra.", "", "Bạn đã quyết định và khoản thu được chốt."))
    return steps


def scen_do(sc, stage):
    inc, txn = scen_rows(sc)
    iid = inc["id"] if inc else None
    if stage == 0:
        src = db.source_by_name(sc["source"])
        sid = src["id"] if src else db.add_source(sc["source"], "Khác", 21, "Ví dụ mẫu")
        db.add_income(sid, sc["amount"], date.today(), sc["title"], "GENERATED", sc["code"], None, "Ví dụ mẫu", None, "",
                      "Ví dụ mẫu: ghi nhận khoản thu")
    elif stage == 1:
        db.change_status(iid, "UNDER_REVIEW", "Ví dụ mẫu")
        db.change_status(iid, "APPROVED", "Ví dụ mẫu: nền tảng xác nhận")
    elif stage == 2:
        db.change_status(iid, "PENDING_PAYMENT", "Ví dụ mẫu")
    elif stage == 3:
        db.change_status(iid, "PAID_UNRECONCILED", "Ví dụ mẫu: nền tảng báo đã trả")
    elif stage == 4:
        db.add_bank_txn(date.today(), sc["bank"], sc["desc"])
        with db.conn() as c:
            t = dict(c.execute("SELECT * FROM bank_txns WHERE description=? ORDER BY id DESC LIMIT 1", (sc["desc"],)).fetchone())
        sv.reconcile_txn(t)


def scen_reset(codes):
    ids = []
    with db.conn() as c:
        for code in codes:
            ids += [r["id"] for r in c.execute("SELECT id FROM bank_txns WHERE description LIKE ?", (f"%{code}%",))]
    for i in ids:
        db.delete_bank_txn(i)
    with db.conn() as c:
        for code in codes:
            c.execute("DELETE FROM incomes WHERE code=?", (code,))
            c.execute("DELETE FROM recon_log WHERE income_code=?", (code,))
        c.execute("DELETE FROM sources WHERE name LIKE '%(ví dụ)' AND id NOT IN (SELECT DISTINCT source_id FROM incomes)")


def guide_example():
    ui.section("Ví dụ mẫu: một khoản thu đi từ lúc phát sinh đến lúc tiền về",
               "Bấm từng bước để xem hệ thống phản ứng thế nào. Ví dụ thêm khoản mã VD001/VD002 vào dữ liệu của bạn, có thể xóa bất cứ lúc nào.")
    pick = st.radio("Chọn ví dụ", list(SCENARIOS), horizontal=True, key="sc_pick", label_visibility="collapsed")
    sc = SCENARIOS[pick]
    steps = scen_steps(sc)
    stage = scen_stage(sc)
    n = len(steps)
    done = n if stage == 6 else (min(stage, n) if stage >= 0 else 0)
    inc, txn = scen_rows(sc)

    st.markdown(f'<div class="cf-story"><b>Nhân vật: Minh, người làm nội dung.</b> '
                + ("Minh có một khoản từ YouTube và mọi thứ diễn ra suôn sẻ." if not sc["fee"] else
                   "Minh có một khoản hoa hồng từ TikTok, nhưng nền tảng đã trừ phí trước khi chuyển.")
                + '</div>', unsafe_allow_html=True)
    st.progress(done / n, text=f"Đã hoàn thành {done}/{n} bước")

    if stage == -1:
        st.warning("Khoản ví dụ đang ở một trạng thái khác (có thể do bạn đã đổi tay). Bấm **Làm lại ví dụ** để bắt đầu lại.", icon="⚠️")
    for i, (title, story, real, btn, result) in enumerate(steps):
        if i < done:
            st.markdown(f'<div class="cf-st done"><span class="n">✓</span><div><b>{title}</b>'
                        f'<div class="s">{result}</div></div></div>', unsafe_allow_html=True)
        elif i == done and stage != -1 and stage != 6:
            with st.container(border=True):
                st.markdown(f'<div class="cf-st cur" style="padding:0"><span class="n">{i + 1}</span><div><b>{title}</b></div></div>',
                            unsafe_allow_html=True)
                st.markdown(f'<div class="cf-story">{story}</div><div class="cf-real">{real}</div>', unsafe_allow_html=True)
                if i == 5 and sc["fee"]:
                    c = st.columns([1.3, 1.6, 3])
                    if c[0].button("Trừ phí", type="primary", key=f"sc_fee_{sc['code']}",
                                   help="Chấp nhận khoản thiếu là phí, coi như đã nhận đủ"):
                        db.apply_match(txn["id"], inc["id"], "fee", "Ví dụ mẫu: người dùng chọn Trừ phí")
                        st.rerun()
                    if c[1].button("Mới trả một phần", key=f"sc_part_{sc['code']}",
                                   help="Vẫn chờ phần còn lại"):
                        db.apply_match(txn["id"], inc["id"], "partial", "Ví dụ mẫu: người dùng chọn một phần")
                        st.rerun()
                elif st.button(btn, type="primary", key=f"sc_go_{sc['code']}_{stage}"):
                    scen_do(sc, stage)
                    st.rerun()
        else:
            st.markdown(f'<div class="cf-st todo"><span class="n">{i + 1}</span><div><b>{title}</b></div></div>',
                        unsafe_allow_html=True)

    if inc:
        d1 = get_df()
        d1 = d1[d1["code"] == sc["code"]]
        k = sv.kpis(d1)
        st.markdown("**Con số của riêng khoản ví dụ này** (cùng một khoản tiền, di chuyển qua từng bước)")
        c = st.columns(5)
        ui.kpi(c[0], "Phát sinh", vnd(k["generated"]))
        ui.kpi(c[1], "Được duyệt", vnd(k["approved"]))
        ui.kpi(c[2], "Chờ thanh toán", vnd(k["waiting"]))
        ui.kpi(c[3], "Chờ đối soát", vnd(k["unreconciled"]))
        ui.kpi(c[4], "Đã thực nhận", vnd(k["received"]), "", "#10b981" if k["received"] > 0 else None)
    if stage == 6:
        final = db.get_income(inc["id"])
        if not sc["fee"]:
            msg = "Khoản đã về đúng và khớp sao kê. Đây mới là **tiền thật** của Minh, và là con số **Đã thực nhận** trên trang Tổng quan."
        elif final["status"] == "RECONCILED":
            msg = (f"Minh chốt đây là phí. Khoản được ghi **Đã nhận & đối soát** với số tiền thực nhận {vnd(final['received_amount'])}. "
                   "Phần chênh lệch đã được ghi lại trong Nhật ký đối soát.")
        else:
            msg = (f"Minh chọn trả một phần: đã nhận {vnd(final['received_amount'])}, hệ thống vẫn nhắc "
                   f"còn thiếu {vnd(final['amount'] - final['received_amount'])}.")
        st.success(msg, icon="🎉")
    st.write("")
    b = st.columns([1.3, 1.6, 1.6, 3])
    if b[0].button("Làm lại ví dụ này", key=f"sc_reset_{sc['code']}"):
        scen_reset([sc["code"]])
        st.rerun()
    if b[1].button("Xóa mọi dữ liệu ví dụ", key="sc_reset_all"):
        scen_reset([v["code"] for v in SCENARIOS.values()])
        flash("Đã xóa dữ liệu ví dụ.")
        st.rerun()
    b[2].button("Xem ở Tổng quan", key="sc_dash", on_click=go, args=(P_DASH,))


def page_guide():
    ui.hero("", "Hướng dẫn")
    ui.section("CreatorFlow dùng để làm gì?")
    st.markdown("Người làm nội dung thường kiếm tiền từ nhiều nơi: YouTube, TikTok, Facebook, quảng cáo, freelance. "
                "Mỗi nơi báo một con số, trả tiền vào một ngày khác nhau, đôi khi trừ phí hoặc trả thiếu. "
                "Rất khó trả lời hai câu hỏi: **\"Tháng này mình thật sự nhận được bao nhiêu?\"** và **\"Ai còn chưa trả mình?\"**")
    c = st.columns(3, gap="medium")
    for col, (e, t, s_) in zip(c, [
            ("🗂️", "Gom về một chỗ", "Mọi khoản thu từ mọi nền tảng nằm chung một danh sách, thay vì rải rác khắp nơi."),
            ("⏳", "Theo dõi đến khi tiền về", "Mỗi khoản có trạng thái rõ ràng: mới phát sinh, được duyệt, đang chờ, trễ hạn hay đã nhận."),
            ("🏦", "Đối chiếu với ngân hàng", "So khoản thu với sao kê để biết tiền đã thật sự vào tài khoản, không chỉ tin vào báo cáo của nền tảng.")]):
        col.markdown(f'<div class="cf-why"><div class="e">{e}</div><div class="t">{t}</div><div class="s">{s_}</div></div>',
                     unsafe_allow_html=True)
    st.write("")
    st.markdown("**Vì sao có nhiều con số khác nhau?** Vì một khoản tiền đi qua nhiều chặng. Hình dung như đặt hàng: "
                "*Phát sinh* là bạn được báo sẽ có tiền, *Được duyệt* là họ hứa sẽ trả, *Chờ thanh toán* là đang đợi, "
                "còn *Đã thực nhận* mới là tiền đã nằm trong tài khoản. Các số này **không cộng với nhau** vì chúng là "
                "cùng một khoản tiền ở những chặng khác nhau.")

    ui.section("Cách dùng trong 3 bước")
    c = st.columns(3, gap="medium")
    for col, (n, t, s_) in zip(c, [
            ("1", "Thêm khoản thu", "Vào trang Khoản thu: nhập tay, lấy từ API giả lập, tải file hoặc dán từ Excel."),
            ("2", "Theo dõi thanh toán", "Vào trang Thanh toán: xem khoản nào sắp đến hạn hoặc đã trễ."),
            ("3", "Đối soát", "Vào trang Đối soát: nạp sao kê, hệ thống tự ghép, bạn quyết định các trường hợp khó.")]):
        col.markdown(f'<div class="cf-why"><span class="cf-step">{n}</span><div class="t">{t}</div><div class="s">{s_}</div></div>',
                     unsafe_allow_html=True)
    st.write("")
    guide_example()

    ui.section("Các từ bạn sẽ gặp")
    st.table(pd.DataFrame([
        ["Phát sinh", "Bạn vừa kiếm được một khoản, đã ghi vào hệ thống."],
        ["Được duyệt", "Nền tảng hoặc khách hàng đã xác nhận sẽ trả."],
        ["Chờ thanh toán", "Đã duyệt, đang chờ họ chuyển tiền."],
        ["Chờ đối soát", "Nền tảng báo đã chuyển, bạn chưa kiểm tra sao kê."],
        ["Đối soát", "So khớp khoản thu với giao dịch trên sao kê ngân hàng."],
        ["Đã nhận", "Tiền đã về tài khoản và khớp sao kê. Đây mới là tiền thực nhận."],
        ["Trễ hạn", "Quá ngày dự kiến mà tiền chưa về."],
    ], columns=["Từ", "Nghĩa là"]).set_index("Từ"))
    st.caption("CreatorFlow không phải ví điện tử hay cổng thanh toán: hệ thống không giữ tiền và không chuyển tiền.")



# ---------- Điều hướng ----------
SPLASH_SECONDS = 5


def splash():
    """Màn hình chào (logo + slogan) hiện một lần mỗi phiên, khoảng 5 giây rồi vào màn hình đăng nhập."""
    holder = st.empty()
    holder.markdown(ui.splash_html(), unsafe_allow_html=True)
    time.sleep(SPLASH_SECONDS)
    holder.empty()
    st.session_state["splash_done"] = True


def main():
    user = st.session_state.get("user")
    if not st.session_state.get("splash_done"):
        if user:
            st.session_state["splash_done"] = True
        else:
            splash()
            st.rerun()
    if not user:
        ui.set_theme(ui.DEFAULT_THEME)
        sv.set_currency("VND", 1.0)
        auth_screen()
        return
    if not user["guest"]:
        # Kiểm tra lại tài khoản ở mỗi lần chạy: bị khóa, xóa hoặc đổi quyền có hiệu lực ngay
        try:
            cur = auth.get_user(user["id"])
        except auth.StorageError:
            cur = user  # lỗi kết nối tạm thời thì giữ nguyên phiên
        if cur is None:
            logout(notice="Tài khoản của bạn đã bị khóa hoặc đã bị xóa. Hãy liên hệ quản trị viên.")
            st.rerun()
        if cur is not user:
            user["name"], user["role"] = cur["name"], cur["role"]
            st.session_state["user"] = user
    if not user["guest"] and user.get("must_change"):
        force_change_screen(user)
        return
    is_admin = (not user["guest"]) and user.get("role") == "admin"
    mode = st.session_state.get("mode") or ("admin" if is_admin else "user")
    if mode == "admin" and not is_admin:
        mode = "user"  # người không có quyền không thể vào giao diện quản trị, dù sửa trạng thái phiên
    st.session_state["mode"] = mode
    if user["guest"]:
        if not st.session_state.get("_cleaned"):
            db.cleanup_sessions()
            st.session_state["_cleaned"] = True
        db.use_path(db.session_path(user["sid"]))
        ensure_db()
        if st.session_state.pop("guest_seed", False):
            db.seed_sample()
    else:
        db.use_path(db.user_db_path(user["id"]))
        ensure_db()
    apply_context()
    ui.inject_css()
    pages = ADMIN_PAGES if mode == "admin" else PAGES
    if st.session_state.get("nav") not in pages:
        st.session_state["nav"] = pages[0]
    sidebar(pages, admin=(mode == "admin"))
    if mode == "admin":
        topbar_admin(user)
        show_flash()
        {A_DASH: admin_ui.page_dashboard, A_USERS: admin_ui.page_users, A_LOGS: admin_ui.page_logs,
         A_SYS: admin_ui.page_system}[st.session_state["nav"]]()
        return
    db.refresh_overdue()
    st.session_state["_run_df"] = sv.income_df()
    topbar(get_df())
    ann = auth.announcement()
    if ann:
        st.info(ann, icon="📣")
    show_flash()
    {P_DASH: page_dashboard, P_SRC: page_sources, P_INC: page_incomes, P_PAY: page_payments,
     P_REC: page_recon, P_REP: page_reports, P_GUIDE: page_guide, P_SET: page_settings}[st.session_state["nav"]]()


main()
