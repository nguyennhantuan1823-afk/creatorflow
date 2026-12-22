"""Giao diện quản trị: tổng quan, người dùng, nhật ký, hệ thống. Chỉ dành cho vai trò admin."""
import html
import sys
from datetime import date, datetime, timedelta

import pandas as pd
import plotly.express as px
import streamlit as st

import auth
import db
import ui


def actor():
    """Id của quản trị viên đang đăng nhập; ném PermissionError nếu không phải admin (kiểm tra lại ở phía máy chủ)."""
    u = st.session_state.get("user") or {}
    if u.get("guest") or u.get("role") != "admin":
        raise PermissionError("Bạn không có quyền quản trị.")
    return u["id"]


def flash(msg, kind="success"):
    st.session_state.setdefault("_flash", []).append((kind, msg))


def _bump(name):
    st.session_state[name] = st.session_state.get(name, 0) + 1


def _load_users():
    """Danh sách người dùng dạng bảng; gặp lỗi kho lưu thì báo và trả None."""
    try:
        rows = auth.list_users(actor())
    except auth.StorageError as e:
        st.error(f"Không đọc được kho lưu tài khoản: {e}", icon="⛔")
        return None
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    df["created_day"] = df["created_at"].astype(str).str[:10]
    df["login_day"] = df["last_login"].astype(str).str[:10]
    return df


ROLE_TXT = {"admin": "🛡️ Quản trị viên", "user": "👤 Người dùng"}
STATUS_TXT = {"active": "🟢 Hoạt động", "disabled": "🔴 Đã khóa"}


# ---------------------------------------------------------------- tổng quan
def _donut(names, values, colors=None):
    g = pd.DataFrame({"n": names, "v": values})
    g = g[g["v"] > 0]
    if g.empty:
        st.info("Chưa có số liệu.", icon="ℹ️")
        return
    fig = px.pie(g, names="n", values="v", hole=0.62, color="n", color_discrete_map=colors, color_discrete_sequence=ui.palette())
    fig.update_traces(textposition="inside", textinfo="value", insidetextfont=dict(color="#fff", size=13), marker=dict(line=dict(color="#fff", width=2)),
                      hovertemplate="%{label}: <b>%{value}</b> (%{percent})<extra></extra>")
    fig.update_layout(legend=dict(orientation="h", y=-0.12, x=0.5, xanchor="center"),
                      annotations=[dict(text=f"<b>{int(g['v'].sum())}</b><br><span style='font-size:11px'>tài khoản</span>", x=0.5, y=0.5,
                                        showarrow=False, font=dict(size=20, color="#3b3550"))])
    ui.plot(ui.style_fig(fig, unit="", height=290))


def _user_rows(df, col, limit=5, empty="Chưa có dữ liệu."):
    d = df[df[col].astype(str).str.len() > 0].sort_values(col, ascending=False).head(limit)
    if d.empty:
        st.caption(empty)
        return
    rows = ""
    for _, r in d.iterrows():
        role = "Quản trị viên" if r["role"] == "admin" else "Người dùng"
        cls = "red" if r["status"] == "disabled" else ("amb" if r["role"] == "admin" else "gry")
        rows += (f'<div class="cf-up-row"><span class="dot" style="background:{"#ef4444" if r["status"] == "disabled" else "#22c55e"}"></span>'
                 f'<div class="m"><b>{html.escape(r["name"])}</b><div class="s">{html.escape(r["email"])}</div></div>'
                 f'<div class="r"><span style="font-size:.8rem;opacity:.7">{str(r[col])[:16]}</span>'
                 f'<span class="cf-chip {cls}">{role}</span></div></div>')
    st.markdown(rows, unsafe_allow_html=True)


def page_dashboard():
    ui.page_title("Tổng quan quản trị", "Theo dõi người dùng và tình trạng hệ thống.")
    st.write("")
    df = _load_users()
    if df is None:
        return
    if df.empty:
        st.info("Chưa có tài khoản nào.", icon="👋")
        return
    week = (date.today() - timedelta(days=7)).isoformat()
    th = ui.theme()
    g = st.columns(4, gap="medium")
    ui.gradient_kpi(g[0], "👥", "Tổng người dùng", str(len(df)), th["g1"], th["g2"])
    ui.gradient_kpi(g[1], "🆕", "Đăng ký 7 ngày qua", str(int((df["created_day"] >= week).sum())), "#3b82f6", "#93c5fd")
    ui.gradient_kpi(g[2], "⚡", "Hoạt động 7 ngày", str(int((df["login_day"] >= week).sum())), "#fb923c", "#fdba74")
    ui.gradient_kpi(g[3], "🛡️", "Quản trị viên", str(int((df["role"] == "admin").sum())), "#22c55e", "#86efac")
    st.write("")
    r1 = st.columns([2, 1, 1], gap="medium")
    with r1[0], st.container(border=True):
        ui.card_title("Đăng ký mới trong 30 ngày")
        days = [(date.today() - timedelta(days=i)).isoformat() for i in range(29, -1, -1)]
        counts = df["created_day"].value_counts()
        s = pd.DataFrame({"Ngày": [d[5:] for d in days], "Lượt đăng ký": [int(counts.get(d, 0)) for d in days]})
        fig = px.bar(s, x="Ngày", y="Lượt đăng ký", color_discrete_sequence=[ui.theme()["main"]])
        fig.update_traces(hovertemplate="%{x}: <b>%{y}</b> lượt<extra></extra>")
        try:
            fig.update_traces(marker_cornerradius=5)
        except Exception:
            pass
        fig.update_xaxes(type="category", tickangle=-60, nticks=10)
        fig.update_yaxes(dtick=1, rangemode="tozero")
        ui.plot(ui.style_fig(fig, unit="Lượt", height=290))
    with r1[1], st.container(border=True):
        ui.card_title("Theo vai trò")
        _donut(["Quản trị viên", "Người dùng"], [int((df["role"] == "admin").sum()), int((df["role"] == "user").sum())],
               {"Quản trị viên": "#f59e0b", "Người dùng": ui.theme()["main"]})
    with r1[2], st.container(border=True):
        ui.card_title("Theo trạng thái")
        _donut(["Hoạt động", "Đã khóa"], [int((df["status"] == "active").sum()), int((df["status"] == "disabled").sum())],
               {"Hoạt động": "#22c55e", "Đã khóa": "#ef4444"})
    st.write("")
    r2 = st.columns(2, gap="medium")
    with r2[0], st.container(border=True):
        ui.card_title("Đăng ký gần đây")
        _user_rows(df, "created_at")
    with r2[1], st.container(border=True):
        ui.card_title("Đăng nhập gần đây")
        _user_rows(df, "last_login", empty="Chưa có lượt đăng nhập.")


# ---------------------------------------------------------------- người dùng
@st.dialog("Thêm người dùng")
def dlg_add_user():
    state = st.session_state.get("_new_user_pw")
    if state:
        st.success(f"Đã tạo tài khoản **{state['email']}**.", icon="✅")
        st.markdown("Mật khẩu tạm (chỉ hiện **một lần**, hãy chuyển cho người dùng và nhắc họ đổi mật khẩu):")
        st.code(state["pw"], language=None)
        if st.button("Xong", type="primary", key="nu_done"):
            st.session_state.pop("_new_user_pw", None)
            st.rerun()
        return
    name = st.text_input("Tên hiển thị", key="nu_name", max_chars=40)
    email = st.text_input("Email", key="nu_email", placeholder="ten@email.com")
    role = st.selectbox("Vai trò", ["user", "admin"], format_func=lambda r: ROLE_TXT[r], key="nu_role")
    b = st.columns([1, 1, 2])
    if b[0].button("Hủy", key="nu_cancel", width="stretch"):
        st.rerun()
    if b[1].button("Tạo", type="primary", key="nu_ok", width="stretch", disabled=not (name.strip() and email.strip())):
        try:
            pw = auth.create_user(actor(), name, email, role)
            st.session_state["_new_user_pw"] = {"email": email.strip().lower(), "pw": pw}
            st.rerun(scope="fragment")
        except (auth.AdminError, PermissionError) as e:
            st.error(str(e))
        except auth.StorageError:
            st.error(auth.STORE_DOWN)


@st.dialog("Đặt lại mật khẩu")
def dlg_reset(uid, email):
    state = st.session_state.get(f"_reset_{uid}")
    if state:
        st.success("Đã đặt mật khẩu tạm mới.", icon="✅")
        st.markdown(f"Mật khẩu tạm của **{html.escape(email)}** (chỉ hiện một lần):")
        st.code(state, language=None)
        st.caption("Gửi riêng cho đúng người dùng (tin nhắn trực tiếp), không đăng lên nhóm chung. "
                   "Ở lần đăng nhập tới, họ sẽ phải đổi sang mật khẩu mới; bạn cũng không xem lại được mật khẩu đó.")
        if st.button("Xong", type="primary", key=f"rs_done_{uid}"):
            st.session_state.pop(f"_reset_{uid}", None)
            st.rerun()
        return
    st.warning(f"Mật khẩu hiện tại của **{email}** sẽ mất hiệu lực. Hệ thống tạo một mật khẩu tạm để bạn gửi riêng cho người dùng; "
               "khi đăng nhập bằng mật khẩu tạm, họ bắt buộc phải đặt mật khẩu mới của riêng mình.", icon="⚠️")
    b = st.columns([1, 1, 2])
    if b[0].button("Hủy", key=f"rs_cancel_{uid}", width="stretch"):
        st.rerun()
    if b[1].button("Đặt lại", type="primary", key=f"rs_ok_{uid}", width="stretch"):
        try:
            st.session_state[f"_reset_{uid}"] = auth.reset_password(actor(), uid)
            st.rerun(scope="fragment")
        except (auth.AdminError, PermissionError) as e:
            st.error(str(e))
        except auth.StorageError:
            st.error(auth.STORE_DOWN)


@st.dialog("Xác nhận xóa tài khoản")
def dlg_delete_user(uid, email):
    st.warning(f"Bạn sắp xóa tài khoản **{email}** cùng toàn bộ dữ liệu thu nhập của họ. Không thể hoàn tác.", icon="⚠️")
    b = st.columns([1, 1, 2])
    if b[0].button("Hủy", key=f"du_cancel_{uid}", width="stretch"):
        st.rerun()
    if b[1].button("Xóa", type="primary", key=f"du_ok_{uid}", width="stretch"):
        try:
            auth.delete_user(actor(), uid)
            flash(f"Đã xóa tài khoản {email}.")
            _bump("users_ver")
        except (auth.AdminError, PermissionError) as e:
            flash(str(e), "error")
        except auth.StorageError:
            flash(auth.STORE_DOWN, "error")
        st.rerun()


def _act(fn, ok_msg):
    """Chạy một thao tác quản trị, báo kết quả bằng thông báo rồi tải lại."""
    try:
        fn()
        flash(ok_msg)  # giữ nguyên dòng đang chọn để thao tác tiếp
    except (auth.AdminError, PermissionError) as e:
        flash(str(e), "error")
    except auth.StorageError:
        flash(auth.STORE_DOWN, "error")
    st.rerun()


def page_users():
    t = st.columns([3, 1.5, 1.5], vertical_alignment="center")
    with t[0]:
        ui.page_title("Quản lý người dùng")
    df = _load_users()
    if df is None:
        return
    if t[2].button("＋ Thêm người dùng", type="primary", key="au_add", width="stretch"):
        dlg_add_user()
    if not df.empty:
        t[1].download_button("Tải danh sách (CSV)", df[["id", "email", "name", "role", "status", "created_at", "last_login"]]
                             .to_csv(index=False).encode("utf-8-sig"), f"nguoi_dung_{date.today()}.csv", "text/csv", width="stretch")
    try:
        reqs = auth.pending_resets(actor())
    except Exception:
        reqs = []
    if reqs:
        with st.container(border=True):
            st.markdown(f"**🔑 Yêu cầu quên mật khẩu đang chờ xử lý · {len(reqs)}**")
            for r in reqs:
                cc = st.columns([3.2, 2.2, 1.2], vertical_alignment="center")
                cc[0].markdown(f"**{html.escape(r['name'])}** · {html.escape(r['email']).replace('@', '&#64;')}"
                               + (f"<br><small>Liên hệ: {html.escape(r['note'])}</small>" if r["note"] else ""),
                               unsafe_allow_html=True)
                cc[1].caption(f"Gửi lúc {r['ts'][:16]}")
                if cc[2].button("Cấp mật khẩu tạm", key=f"rq_{r['id']}", type="primary", width="stretch"):
                    dlg_reset(r["id"], r["email"])
            st.caption("Hãy xác minh đúng là chủ tài khoản (ví dụ hỏi qua kênh liên hệ quen) trước khi gửi mật khẩu tạm.")
    st.write("")
    c = st.columns([3, 1.6, 1.6], vertical_alignment="center")
    q = c[0].text_input("Tìm", key="au_q", placeholder="🔍  Tìm theo email hoặc tên...", label_visibility="collapsed")
    fr = c[1].selectbox("Vai trò", ["Tất cả vai trò", "admin", "user"], key="au_role", label_visibility="collapsed",
                        format_func=lambda r: r if r.startswith("Tất") else ROLE_TXT[r])
    fs = c[2].selectbox("Trạng thái", ["Tất cả trạng thái", "active", "disabled"], key="au_status", label_visibility="collapsed",
                        format_func=lambda r: r if r.startswith("Tất") else STATUS_TXT[r])
    f = df
    if q.strip():
        f = f[f["email"].str.contains(q.strip(), case=False, regex=False) | f["name"].str.contains(q.strip(), case=False, regex=False)]
    if not fr.startswith("Tất"):
        f = f[f["role"] == fr]
    if not fs.startswith("Tất"):
        f = f[f["status"] == fs]
    st.write("")
    with st.container(border=True):
        st.caption(f"{len(f)} / {len(df)} tài khoản")
        if f.empty:
            st.info("Không có tài khoản phù hợp.", icon="📭")
            return
        info = [auth.data_file_info(int(i)) for i in f["id"]]
        show = pd.DataFrame({
            "ID": f["id"], "Email": f["email"], "Tên": f["name"], "Vai trò": f["role"].map(ROLE_TXT),
            "Trạng thái": [("🔒 Bị khóa đăng nhập" if lk else STATUS_TXT[s]) for s, lk in zip(f["status"], f["locked"])],
            "Ngày tạo": f["created_day"], "Đăng nhập gần nhất": f["last_login"].astype(str).str[:16],
            "Dữ liệu (KB)": [round(sz / 1024, 1) if ex else 0 for ex, sz in info]})
        ev = st.dataframe(show, hide_index=True, on_select="rerun", selection_mode="single-row",
                          key=f"au_tbl_{st.session_state.get('users_ver', 0)}")
    sel = ev.selection.rows
    if not (sel and sel[0] < len(f)):
        st.caption("Bấm vào một dòng để xem chi tiết và thao tác với tài khoản.")
        return
    u = f.iloc[sel[0]]
    uid, email, is_me = int(u["id"]), u["email"], int(u["id"]) == int(st.session_state["user"]["id"])
    st.write("")
    with st.container(border=True):
        h = st.columns([4, 1.4], vertical_alignment="center")
        h[0].markdown(f"#### {html.escape(u['name'])} · {html.escape(email).replace('@', '&#64;')}" + (" (bạn)" if is_me else ""))
        h[1].markdown(f"{ROLE_TXT[u['role']]}")
        st.caption(f"Tạo lúc {u['created_at']} · Đăng nhập gần nhất: {u['last_login'] or '—'}"
                   + (" · Quản trị viên cố định theo cấu hình" if u["fixed_admin"] else ""))
        b = st.columns(5)
        new_role = "user" if u["role"] == "admin" else "admin"
        if b[0].button("Hạ xuống Người dùng" if new_role == "user" else "Nâng lên Quản trị", key=f"au_role_{uid}", width="stretch",
                       disabled=u["fixed_admin"]):
            _act(lambda: auth.set_role(actor(), uid, new_role), f"Đã đổi vai trò của {email}.")
        new_status = "active" if u["status"] == "disabled" else "disabled"
        if b[1].button("Mở khóa tài khoản" if new_status == "active" else "Khóa tài khoản", key=f"au_st_{uid}", width="stretch",
                       disabled=u["fixed_admin"] or is_me):
            _act(lambda: auth.set_status(actor(), uid, new_status), f"Đã cập nhật trạng thái của {email}.")
        if b[2].button("Đặt lại mật khẩu", key=f"au_pw_{uid}", width="stretch"):
            dlg_reset(uid, email)
        if b[3].button("Mở khóa đăng nhập", key=f"au_ul_{uid}", width="stretch", disabled=not u["locked"],
                       help="Dùng khi người dùng nhập sai mật khẩu quá nhiều lần."):
            _act(lambda: auth.unlock_login(actor(), uid), f"Đã mở khóa đăng nhập cho {email}.")
        if b[4].button("Xóa tài khoản", key=f"au_del_{uid}", width="stretch", disabled=u["fixed_admin"] or is_me):
            dlg_delete_user(uid, email)
        st.caption("Quản trị viên chỉ thấy thông tin tài khoản và dung lượng dữ liệu, không xem được nội dung thu nhập của người dùng.")


# ---------------------------------------------------------------- nhật ký
def page_logs():
    ui.page_title("Nhật ký hoạt động", "Đăng ký, đăng nhập và thao tác của quản trị viên.")
    st.write("")
    try:
        logs = auth.get_logs(actor(), 500)
    except auth.StorageError as e:
        st.error(f"Không đọc được nhật ký: {e}", icon="⛔")
        return
    df = pd.DataFrame(logs)
    if df.empty:
        st.info("Chưa có sự kiện nào.", icon="📭")
        return
    names = {"register": "Đăng ký", "login": "Đăng nhập", "change_password": "Đổi mật khẩu", "admin.set_role": "Đổi vai trò",
             "admin.set_status": "Khóa / mở khóa", "admin.reset_password": "Đặt lại mật khẩu", "user.reset_request": "Yêu cầu quên mật khẩu", "admin.unlock": "Mở khóa đăng nhập",
             "admin.delete_user": "Xóa tài khoản", "admin.create_user": "Tạo tài khoản", "admin.set_setting": "Đổi thiết lập"}
    c = st.columns([3, 2], vertical_alignment="center")
    q = c[0].text_input("Tìm", key="lg_q", placeholder="🔍  Tìm theo email, hành động...", label_visibility="collapsed")
    acts = ["Tất cả hành động"] + sorted(df["action"].unique())
    fa = c[1].selectbox("Hành động", acts, key="lg_act", label_visibility="collapsed", format_func=lambda a: names.get(a, a))
    if q.strip():
        m = df.apply(lambda r: q.strip().lower() in " ".join(map(str, r.values)).lower(), axis=1)
        df = df[m]
    if not fa.startswith("Tất"):
        df = df[df["action"] == fa]
    out = pd.DataFrame({"Thời gian": df["time"], "Người thực hiện": df["actor"], "Hành động": df["action"].map(lambda a: names.get(a, a)),
                        "Đối tượng": df["target"], "Chi tiết": df["detail"]})
    with st.container(border=True):
        st.caption(f"{len(out)} sự kiện gần nhất")
        st.dataframe(out, hide_index=True)


# ---------------------------------------------------------------- hệ thống
GUIDE = """
**Bước 1. Tạo Google Sheet.** Vào sheets.google.com, tạo một bảng tính mới (ví dụ *CreatorFlow Accounts*). Sao chép **Sheet ID** nằm giữa `/d/` và `/edit` trong địa chỉ trang. Không cần tạo tab, ứng dụng tự tạo ba tab `users`, `logs`, `settings`.

**Bước 2. Tạo Service Account (miễn phí).** Vào console.cloud.google.com, tạo một dự án mới. Mở *APIs & Services → Library*, bật **Google Sheets API** (nên bật thêm **Google Drive API**). Mở *IAM & Admin → Service Accounts → Create service account*, đặt tên bất kỳ. Vào tài khoản vừa tạo, chọn *Keys → Add key → Create new key → JSON*, tệp JSON sẽ được tải về.

**Bước 3. Chia sẻ Sheet cho Service Account.** Mở tệp JSON, sao chép giá trị `client_email` (dạng `ten@du-an.iam.gserviceaccount.com`). Trong Google Sheet bấm *Share*, dán email đó và cấp quyền **Editor**. Không chia sẻ công khai cho ai khác.

**Bước 4. Dán cấu hình vào Streamlit Secrets.** Trên share.streamlit.io, bấm dấu ba chấm cạnh ứng dụng, chọn *Settings → Secrets*, dán nội dung mẫu trong tệp `secrets.toml.example` (điền `sheet_id`, thông tin từ tệp JSON và email quản trị viên của bạn vào `admin_emails`). Bấm Save rồi Reboot app.

**Bước 5. Kiểm tra.** Đăng ký tài khoản bằng email có trong `admin_emails`, vào trang *Hệ thống* và bấm *Kiểm tra kết nối*. Thấy trạng thái xanh và tên Google Sheet là thành công.

Lưu ý: tệp JSON là chìa khóa truy cập, **không** đưa lên GitHub và không gửi cho người khác. Sheet chứa email và mật khẩu đã băm, chỉ nên chia sẻ cho Service Account và chính bạn.
"""


def page_system():
    ui.page_title("Hệ thống", "Kho lưu tài khoản, thiết lập chung và dọn dẹp.")
    st.write("")
    try:
        h = auth.health(actor())
    except auth.StorageError as e:
        h = {"ok": False, "name": "Không xác định", "detail": str(e), "latency_ms": 0, "persistent": False}
    with st.container(border=True):
        c = st.columns([4, 1.4], vertical_alignment="center")
        with c[0]:
            ui.card_title("Kho lưu tài khoản")
        if c[1].button("Kiểm tra kết nối", key="sys_check", width="stretch"):
            st.rerun()
        if h["ok"]:
            st.success(f"**{h['name']}** · {h['detail']} · phản hồi {h['latency_ms']} ms", icon="✅")
        else:
            st.error(f"Không kết nối được **{h['name']}**: {h['detail']}", icon="⛔")
        if not h.get("persistent"):
            st.warning("Đang dùng kho **tạm thời** trên máy chủ: tài khoản có thể mất khi ứng dụng khởi động lại. "
                       "Hãy nối Google Sheets theo hướng dẫn bên dưới để lưu lâu dài.", icon="⚠️")
        with st.expander("Hướng dẫn nối Google Sheets (miễn phí)"):
            st.markdown(GUIDE)
    st.write("")
    with st.container(border=True):
        ui.card_title("Thiết lập chung")
        reg_open = auth.registration_open()
        new_open = st.toggle("Cho phép đăng ký tài khoản mới", value=reg_open, key="sys_reg")
        if new_open != reg_open:
            try:
                auth.set_setting(actor(), "registration_open", "1" if new_open else "0")
                flash("Đã mở đăng ký." if new_open else "Đã đóng đăng ký.")
            except (auth.AdminError, PermissionError, auth.StorageError) as e:
                flash(str(e), "error")
            st.rerun()
        ann = st.text_area("Thông báo hiển thị cho mọi người dùng", value=auth.announcement(), key="sys_ann", height=90, max_chars=300,
                           placeholder="Ví dụ: Hệ thống bảo trì từ 22h đến 23h tối nay. Để trống nếu không cần thông báo.")
        if st.button("Lưu thông báo", key="sys_ann_save", type="primary"):
            try:
                auth.set_setting(actor(), "announcement", ann.strip())
                flash("Đã lưu thông báo.")
            except (auth.AdminError, PermissionError, auth.StorageError) as e:
                flash(str(e), "error")
            st.rerun()
    st.write("")
    with st.container(border=True):
        ui.card_title("Dữ liệu và dọn dẹp")
        udir = db.DATA_DIR / "users"
        files = list(udir.glob("*.db")) if udir.exists() else []
        sess = list(db.SESSION_DIR.glob("*.db")) if db.SESSION_DIR.exists() else []
        m = st.columns(3)
        m[0].metric("Tệp dữ liệu người dùng", len(files))
        m[1].metric("Dung lượng", f"{sum(f.stat().st_size for f in files) / 1024:,.0f} KB")
        m[2].metric("Phiên dùng thử đang lưu", len(sess))
        st.caption("Dữ liệu thu nhập của từng người dùng nằm riêng trong máy chủ và có thể mất khi ứng dụng khởi động lại; "
                   "quản trị viên không xem nội dung các tệp này.")
        if st.button("Dọn phiên dùng thử quá 24 giờ", key="sys_clean"):
            db.cleanup_sessions(24)
            flash("Đã dọn các phiên dùng thử cũ.")
            st.rerun()
    st.write("")
    with st.container(border=True):
        ui.card_title("Thông tin ứng dụng")
        import streamlit as _st
        st.caption(f"Python {sys.version.split()[0]} · Streamlit {_st.__version__} · "
                   f"quản trị viên cố định theo cấu hình: {', '.join(sorted(auth.admin_emails())) or 'chưa khai báo'}")
