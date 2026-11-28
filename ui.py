"""Thành phần giao diện dùng chung: CSS, thẻ số liệu, biểu đồ, bảng."""
import pandas as pd
import plotly.express as px
import streamlit as st

import services as sv
from db import STATUS_LABEL
from services import vnd

STATUS_EMOJI = {
    "GENERATED": "⚪", "UNDER_REVIEW": "🟡", "APPROVED": "🔵", "PENDING_PAYMENT": "🟣",
    "PAID_UNRECONCILED": "🔷", "RECONCILED": "🟢", "PARTIALLY_PAID": "🟩", "OVERDUE": "🔴",
    "DISPUTED": "🟠", "CANCELLED": "⚫",
}
STATUS_COLORS = {
    "Phát sinh doanh thu": "#94a3b8", "Chờ xác nhận / nghiệm thu": "#f59e0b", "Được duyệt": "#3b82f6",
    "Chờ thanh toán": "#8b5cf6", "Đã thanh toán / chờ đối soát": "#06b6d4", "Đã nhận & đối soát": "#10b981",
    "Nhận một phần": "#84cc16", "Trễ hạn thanh toán": "#ef4444", "Tranh chấp": "#f97316", "Đã hủy": "#6b7280",
}
PALETTE = ["#4f46e5", "#0ea5e9", "#14b8a6", "#f59e0b", "#a855f7", "#64748b", "#ec4899", "#84cc16"]


def status_txt(code):
    return f"{STATUS_EMOJI.get(code, '')} {STATUS_LABEL.get(code, code)}"


CSS = """
<style>
.block-container{padding-top:3.4rem;padding-bottom:3rem;max-width:1320px}
#MainMenu{visibility:hidden} footer{visibility:hidden}
.stAppDeployButton,[data-testid="stAppDeployButton"]{display:none}
.cf-head{margin:0 0 16px}
.cf-head .t{font-size:1.75rem;font-weight:800;line-height:1.2;letter-spacing:-.3px}
.cf-head .s{margin-top:4px;font-size:.98rem;opacity:.68}
.cf-asof{padding-top:8px;font-size:.92rem;opacity:.7}
.cf-card{border:1px solid rgba(128,128,128,.26);border-radius:12px;padding:14px 16px;background:rgba(128,128,128,.055);height:100%}
.cf-card .l{font-size:.86rem;opacity:.78;font-weight:600}
.cf-card .v{font-size:1.5rem;font-weight:800;line-height:1.3;margin-top:3px}
.cf-card .h{font-size:.78rem;opacity:.62;margin-top:3px;line-height:1.35}
.cf-card.good{background:rgba(16,185,129,.1);border-color:rgba(16,185,129,.5)}
.cf-card.good .v{color:#059669}
.cf-card.bad{background:rgba(239,68,68,.08);border-color:rgba(239,68,68,.45)}
.cf-card.bad .v{color:#dc2626}
.cf-up{color:#059669;font-weight:700;font-size:.78rem;margin-top:3px} .cf-down{color:#dc2626;font-weight:700;font-size:.78rem;margin-top:3px}
.cf-sec{font-size:1.15rem;font-weight:700;margin:26px 0 2px}
.cf-sec-s{font-size:.88rem;opacity:.65;margin-bottom:8px}
.cf-fun{margin:10px 0}.cf-fun-h{display:flex;justify-content:space-between;font-size:.9rem}
.cf-bar{height:10px;border-radius:99px;background:rgba(128,128,128,.2);overflow:hidden;margin-top:5px}
.cf-bar>div{height:100%;border-radius:99px}
.cf-todo{display:flex;align-items:center;gap:12px;padding:9px 2px;border-bottom:1px solid rgba(128,128,128,.2);font-size:.93rem}
.cf-todo .n{font-size:1.35rem;font-weight:800;min-width:30px;text-align:center}
.cf-step{display:inline-block;background:#4f46e5;color:#fff;border-radius:99px;padding:1px 10px;font-size:.78rem;font-weight:700;margin-right:6px}
.cf-words{background:rgba(16,185,129,.12);border-left:4px solid #10b981;border-radius:8px;padding:8px 12px;font-size:.92rem;margin:2px 0 8px}
[data-testid="stSidebar"] .stRadio label{padding:6px 2px;font-size:1rem}
div[data-testid="stMetric"]{background:rgba(128,128,128,.055);border-radius:12px;padding:10px 14px;border:1px solid rgba(128,128,128,.22)}
button[kind="primary"]{font-weight:700}
[data-testid="stSidebar"],[data-testid="stSidebarCollapsedControl"],[data-testid="collapsedControl"]{display:none !important}
.cf-logo{font-weight:800;font-size:1.2rem;letter-spacing:-.3px;padding-top:4px}
.cf-logo i{display:inline-block;width:11px;height:11px;border-radius:50%;background:#2450e6;margin-right:9px}
.cf-hello{text-align:right;font-size:.98rem;padding-top:6px}
.cf-big{font-size:clamp(2.2rem,5vw,3.4rem);font-weight:800;line-height:1.08;letter-spacing:-1.2px;margin:46px 0 16px}
.cf-lead{font-size:1.1rem;opacity:.7;max-width:34ch;margin:0 0 22px;line-height:1.55}
.cf-points{list-style:none;padding:0;margin:0;font-size:1rem;opacity:.85}
.cf-points li{margin:8px 0}.cf-points li:before{content:"✓";color:#059669;font-weight:800;margin-right:10px}
.cf-guest{display:inline-block;background:rgba(245,158,11,.15);color:#b45309;border-radius:99px;padding:2px 10px;font-size:.78rem;font-weight:700;margin-left:8px}
.cf-empty{text-align:center;padding:28px 10px}
.cf-empty .t{font-size:1.25rem;font-weight:800;margin-bottom:4px}.cf-empty .s{opacity:.65;margin-bottom:14px}
[data-testid="stRadioGroup"]{gap:6px;flex-wrap:wrap}
label[data-testid="stRadioOption"]{padding:7px 16px;border:1px solid rgba(128,128,128,.3);border-radius:999px;margin:0;cursor:pointer}
label[data-testid="stRadioOption"]>div>div:first-child{display:none}
label[data-testid="stRadioOption"][data-selected="true"]{background:#2450e6;border-color:#2450e6}
label[data-testid="stRadioOption"][data-selected="true"] p{color:#fff;font-weight:700}
label[data-testid="stRadioOption"] p{font-size:.95rem;margin:0}
[data-testid="stToolbar"]{display:none}
button[kind^="primary"],button[data-testid^="stBaseButton-primary"]{background-color:#2450e6 !important;border-color:#2450e6 !important;color:#fff !important}
button[kind^="primary"]:hover,button[data-testid^="stBaseButton-primary"]:hover{filter:brightness(1.1)}
button[data-variant="segmented_control"][data-selected="true"]{background:rgba(36,80,230,.14) !important;border-color:#2450e6 !important}
button[data-variant="segmented_control"][data-selected="true"] p{color:#2450e6 !important;font-weight:700}
[data-testid="stTab"][data-selected="true"],[data-testid="stTab"][data-selected="true"] p{color:#2450e6 !important}
.react-aria-SelectionIndicator{background-color:#2450e6 !important}
.cf-h{position:relative;overflow:hidden;color:#fff;border-radius:20px;padding:22px 24px;min-height:236px;
  background:linear-gradient(135deg,#1e3a8a 0%,#2450e6 52%,#7c3aed 100%);box-shadow:0 14px 34px rgba(36,80,230,.28)}
.cf-h:after{content:"";position:absolute;right:-60px;top:-60px;width:210px;height:210px;border-radius:50%;background:rgba(255,255,255,.09)}
.cf-h .l{font-size:.92rem;opacity:.85;font-weight:600}
.cf-h .v{font-size:2.35rem;font-weight:800;letter-spacing:-.8px;line-height:1.15;margin:4px 0 8px}
.cf-h .chip{display:inline-block;background:rgba(255,255,255,.18);border-radius:99px;padding:2px 11px;font-size:.8rem;font-weight:700;margin-right:6px}
.cf-h .pbar{height:9px;border-radius:99px;background:rgba(255,255,255,.25);margin:16px 0 6px;overflow:hidden}
.cf-h .pbar>div{height:100%;border-radius:99px;background:#fff}
.cf-h .sub{font-size:.84rem;opacity:.88}
.cf-h .foot{display:flex;gap:18px;margin-top:14px;font-size:.84rem}
.cf-h .foot b{display:block;font-size:1.02rem}
.cf-h .sp{position:absolute;right:18px;bottom:16px;opacity:.9}
.cf-grid{display:grid;grid-template-columns:1fr 1fr;gap:16px;min-height:236px}
.cf-k{position:relative;border:1px solid rgba(128,128,128,.22);border-radius:16px;padding:14px 16px;min-height:110px;
  background:rgba(128,128,128,.045);box-shadow:0 2px 8px rgba(0,0,0,.04);transition:transform .15s,box-shadow .15s}
.cf-k:hover{transform:translateY(-2px);box-shadow:0 10px 22px rgba(0,0,0,.1)}
.cf-k .top{display:flex;align-items:center;gap:9px;font-size:.86rem;font-weight:600;opacity:.88}
.cf-k .ic{width:30px;height:30px;border-radius:10px;display:inline-flex;align-items:center;justify-content:center;font-size:1rem}
.cf-k .val{font-size:1.4rem;font-weight:800;margin-top:8px;letter-spacing:-.3px}
.cf-k .sp{position:absolute;right:12px;bottom:10px}
.cf-up-row{display:flex;align-items:center;gap:12px;padding:11px 4px;border-bottom:1px solid rgba(128,128,128,.18)}
.cf-up-row:last-child{border-bottom:0}
.cf-up-row .dot{width:10px;height:10px;border-radius:50%;flex:none}
.cf-up-row .m{flex:1;min-width:0;font-size:.93rem}
.cf-up-row .m .s{font-size:.78rem;opacity:.6;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.cf-up-row .r{text-align:right;font-size:.93rem}
.cf-chip{display:inline-block;border-radius:99px;padding:1px 9px;font-size:.74rem;font-weight:700;margin-left:8px}
.cf-chip.red{background:rgba(239,68,68,.14);color:#dc2626}.cf-chip.amb{background:rgba(245,158,11,.16);color:#b45309}
.cf-chip.gry{background:rgba(128,128,128,.16);opacity:.9}
.cf-st{display:flex;gap:12px;align-items:flex-start;padding:9px 4px}
.cf-st .n{width:28px;height:28px;border-radius:50%;display:inline-flex;align-items:center;justify-content:center;font-weight:800;font-size:.85rem;flex:none;background:rgba(128,128,128,.22)}
.cf-st.done .n{background:#10b981;color:#fff}.cf-st.todo{opacity:.5}.cf-st .s{font-size:.86rem;opacity:.75;margin-top:1px}
.cf-st.cur .n{background:#2450e6;color:#fff}
.cf-story{border-left:4px solid #2450e6;background:rgba(36,80,230,.07);border-radius:10px;padding:12px 16px;margin:8px 0 12px;line-height:1.55}
.cf-real{font-size:.84rem;opacity:.7;margin:4px 0 10px}
.cf-why{border:1px solid rgba(128,128,128,.22);border-radius:16px;padding:18px 20px;height:100%;background:rgba(128,128,128,.04)}
.cf-why .t{font-weight:800;font-size:1.02rem;margin:6px 0 4px}.cf-why .s{font-size:.9rem;opacity:.75;line-height:1.5}
.cf-why .e{font-size:1.5rem}
.cf-top{border-bottom:1px solid rgba(128,128,128,.22);padding-bottom:10px;margin-bottom:14px}
</style>
"""


def inject_css():
    st.markdown(CSS, unsafe_allow_html=True)


def hero(icon, title, subtitle=""):
    sub = f'<div class="s">{subtitle}</div>' if subtitle else ""
    st.markdown(f'<div class="cf-head" style="margin-bottom:{"16px" if subtitle else "6px"}"><div class="t">{title}</div>{sub}</div>',
                unsafe_allow_html=True)


def section(title, sub=""):
    st.markdown(f'<div class="cf-sec">{title}</div>' + (f'<div class="cf-sec-s">{sub}</div>' if sub else ""),
                unsafe_allow_html=True)


def kpi(col, label, value, hint="", color=None, delta=None, tip=""):
    """Thẻ số liệu trung tính; chỉ xanh (tiền đã về) hoặc đỏ (trễ hạn) được tô màu. tip = giải thích khi rê chuột."""
    tone = "good" if color == "#10b981" else "bad" if color == "#ef4444" else ""
    d = ""
    if delta is not None:
        cls = "cf-up" if delta >= 0 else "cf-down"
        d = f'<div class="{cls}">{"▲" if delta >= 0 else "▼"} {abs(delta):.1f}% so với kỳ trước</div>'
    h = f'<div class="h">{hint}</div>' if hint else ""
    col.markdown(f'<div class="cf-card {tone}" title="{tip}"><div class="l">{label}</div><div class="v">{value}</div>'
                 f'{h}{d}</div>', unsafe_allow_html=True)


def sparkline(vals, color="#2450e6", w=104, h=34, uid="a"):
    """Đường xu hướng mini bằng SVG (không cần thư viện)."""
    vals = [float(v) for v in vals] or [0.0]
    if len(vals) == 1:
        vals = [vals[0], vals[0]]
    mn, mx = min(vals), max(vals)
    rng = (mx - mn) or 1.0
    pts = [(i * (w - 6) / (len(vals) - 1) + 3, h - 5 - ((v - mn) / rng) * (h - 12)) for i, v in enumerate(vals)]
    if mx == mn:
        pts = [(x, h / 2) for x, _ in pts]
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    area = f"M{pts[0][0]:.1f},{h} L" + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts) + f" L{pts[-1][0]:.1f},{h} Z"
    gid = f"g{uid}"
    return (f'<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}"><defs><linearGradient id="{gid}" x1="0" y1="0" x2="0" y2="1">'
            f'<stop offset="0%" stop-color="{color}" stop-opacity=".35"/><stop offset="100%" stop-color="{color}" stop-opacity="0"/>'
            f'</linearGradient></defs><path d="{area}" fill="url(#{gid})"/>'
            f'<polyline points="{line}" fill="none" stroke="{color}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>'
            f'<circle cx="{pts[-1][0]:.1f}" cy="{pts[-1][1]:.1f}" r="3" fill="{color}"/></svg>')


def monthly_values(df, series, months=8):
    """Tổng theo tháng (theo ngày phát sinh) của một Series giá trị, dùng cho đường xu hướng mini."""
    if df.empty:
        return [0.0]
    d = pd.DataFrame({"m": df["generated_date"].str[:7], "v": series})
    g = d.groupby("m")["v"].sum().sort_index()
    return list(g.values[-months:]) or [0.0]


def hero_card(col, received, generated, waiting, overdue, delta, spark_vals):
    pct = (received / generated * 100) if generated else 0
    chip = ""
    if delta is not None:
        chip = f'<span class="chip">{"▲" if delta >= 0 else "▼"} {abs(delta):.1f}% so với kỳ trước</span>'
    over = f'<div><span style="opacity:.8">Trễ hạn</span><b style="color:#fecaca">{vnd(overdue)}</b></div>' if overdue > 0 else ""
    col.markdown(
        f'<div class="cf-h" title="Tiền đã khớp với sao kê ngân hàng"><div class="l">Đã thực nhận về tài khoản</div>'
        f'<div class="v">{vnd(received)}</div><div>{chip}<span class="chip">{pct:.0f}% doanh thu phát sinh</span></div>'
        f'<div class="pbar"><div style="width:{min(pct, 100):.1f}%"></div></div>'
        f'<div class="foot"><div><span style="opacity:.8">Còn chờ thanh toán</span><b>{vnd(waiting)}</b></div>{over}</div>'
        f'<div class="sp">{sparkline(spark_vals, "#ffffff", 120, 40, "hero")}</div></div>', unsafe_allow_html=True)


def kpi_grid(items):
    """Lưới 2x2 các thẻ nhỏ có đường xu hướng. items: (icon, label, value, color, tint, spark_vals, tip)."""
    cards = ""
    for i, (icon, label, value, color, tint, vals, tip) in enumerate(items):
        cards += (f'<div class="cf-k" title="{tip}"><div class="top"><span class="ic" style="background:{tint};color:{color}">'
                  f'{icon}</span>{label}</div><div class="val">{value}</div><div class="sp">{sparkline(vals, color, 96, 32, f"k{i}")}</div></div>')
    st.markdown(f'<div class="cf-grid">{cards}</div>', unsafe_allow_html=True)


def upcoming_list(df, limit=5):
    """Danh sách khoản sắp đến hạn / trễ hạn, mỗi dòng có chấm màu và nhãn số ngày."""
    import html as _h
    from datetime import date as _d
    w = df[df["status"].isin(["APPROVED", "PENDING_PAYMENT", "OVERDUE", "PARTIALLY_PAID"])].copy()
    w["rem"] = w["amount"] - w["received_amount"]
    w = w[w["rem"] > 0].sort_values("expected_pay_date").head(limit)
    if w.empty:
        st.success("Không có khoản nào đang chờ tiền về.", icon="🎉")
        return
    rows = ""
    for _, r in w.iterrows():
        days = (_d.fromisoformat(r["expected_pay_date"]) - _d.today()).days
        if days < 0:
            chip, cls, dot = f"Trễ {-days} ngày", "red", "#ef4444"
        elif days == 0:
            chip, cls, dot = "Hôm nay", "amb", "#f59e0b"
        else:
            chip, cls, dot = f"Còn {days} ngày", ("amb" if days <= 3 else "gry"), ("#f59e0b" if days <= 3 else "#94a3b8")
        rows += (f'<div class="cf-up-row"><span class="dot" style="background:{dot}"></span><div class="m"><b>{_h.escape(r["code"])}</b>'
                 f' · {_h.escape(r["source"])}<div class="s">{_h.escape(r["title"] or "")}</div></div>'
                 f'<div class="r"><b>{vnd(r["rem"])}</b><span class="cf-chip {cls}">{chip}</span></div></div>')
    st.markdown(rows, unsafe_allow_html=True)


def pct_change(cur, prev):
    if prev is None or prev == 0:
        return None
    return (cur - prev) / prev * 100


def words_box(amount):
    st.markdown(f'<div class="cf-words">💬 Bằng chữ: <b>{sv.vn_words(amount)}</b>'
                f' &nbsp;·&nbsp; {vnd(amount)}</div>', unsafe_allow_html=True)


def show_msgs(errors=(), warns=()):
    for e in errors:
        st.error(e, icon="⛔")
    for w in warns:
        st.warning(w, icon="⚠️")


def funnel(rows):
    base = max(rows[0][1], 1)
    html = ""
    for label, val, color in rows:
        pct = val / base * 100
        html += (f'<div class="cf-fun"><div class="cf-fun-h"><span>{label}</span><b>{vnd(val)} '
                 f'<small style="opacity:.7">({pct:.0f}%)</small></b></div><div class="cf-bar">'
                 f'<div style="width:{min(pct, 100):.1f}%;background:{color}"></div></div></div>')
    st.markdown(html, unsafe_allow_html=True)


def style_fig(fig, title=None, unit="triệu đồng"):
    fig.update_layout(
        title=dict(text=title, x=0, font=dict(size=16)) if title else None,
        margin=dict(l=8, r=8, t=52 if title else 16, b=8), height=350,
        legend=dict(orientation="h", y=-0.22, title=None), hovermode="closest",
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Inter, Segoe UI, Arial, sans-serif", size=13),
        colorway=PALETTE,
    )
    fig.update_xaxes(showgrid=False, title=None)
    fig.update_yaxes(gridcolor="rgba(128,128,128,.2)", title=unit, zeroline=False)
    return fig


def empty_chart_note():
    st.info("Không có dữ liệu trong bộ lọc hiện tại. Hãy nới rộng kỳ xem hoặc bỏ bớt điều kiện lọc.", icon="🔎")


# ---------- Dữ liệu cho biểu đồ ----------
def build_chart_df(df, metric, group, split=False):
    d = df.copy()
    d["value"] = sv.metric_value(d, metric) / 1e6
    gd = pd.to_datetime(d["generated_date"])
    if group == "Tháng":
        d["key"] = gd.dt.strftime("%Y-%m")
        d["x"] = gd.dt.strftime("Th%m/%Y")
    elif group == "Tuần":
        mon = gd - pd.to_timedelta(gd.dt.weekday, unit="D")
        d["key"] = mon.dt.strftime("%Y-%m-%d")
        d["x"] = mon.dt.strftime("Tuần %d/%m")
    elif group == "Ngày":
        d["key"] = gd.dt.strftime("%Y-%m-%d")
        d["x"] = gd.dt.strftime("%d/%m")
    elif group == "Nguồn thu":
        d["key"] = d["x"] = d["source"]
    else:
        d["key"] = d["x"] = d["status"].map(STATUS_LABEL)
    color = "source" if (split and group in ("Tháng", "Tuần", "Ngày")) else None
    keys = ["key", "x"] + ([color] if color else [])
    g = d.groupby(keys, as_index=False)["value"].sum()
    if group in ("Nguồn thu", "Trạng thái"):
        g = g.sort_values("value", ascending=False)
    else:
        g = g.sort_values("key")
    return g, color


def main_chart(df, metric, group, kind, split):
    g, color = build_chart_df(df, metric, group, split)
    if g["value"].sum() == 0:
        st.info(f"Chưa có số liệu **{metric.lower()}** trong bộ lọc này.", icon="ℹ️")
        return
    order = list(dict.fromkeys(g["x"]))
    time_group = group in ("Tháng", "Tuần", "Ngày")
    cmap = STATUS_COLORS if group == "Trạng thái" else None
    ckey = color or ("x" if not time_group else None)
    kw = dict(x="x", y="value", color=ckey, category_orders={"x": order}, color_discrete_map=cmap,
              color_discrete_sequence=PALETTE,
              labels={"x": "", "value": "Triệu đồng", "source": "Nguồn"})
    if kind == "Đường":
        fig = px.line(g, markers=True, **kw)
    elif kind == "Vùng" and time_group:
        fig = px.area(g, **kw)
    else:
        fig = px.bar(g, **kw)
        fig.update_layout(bargap=0.32)
        try:
            fig.update_traces(marker_cornerradius=7)
        except Exception:
            pass
    fig.update_traces(hovertemplate="%{x}<br><b>%{y:,.2f} triệu đồng</b><extra>%{fullData.name}</extra>")
    if ckey == "x":
        fig.update_layout(showlegend=False)
    st.plotly_chart(style_fig(fig, f"{metric} theo {group.lower()}"))


def share_chart(df, metric, title=None):
    d = df.copy()
    d["value"] = sv.metric_value(d, metric) / 1e6
    g = d.groupby("source", as_index=False)["value"].sum()
    g = g[g["value"] > 0]
    if g.empty:
        st.info("Chưa có số liệu để vẽ tỷ trọng.", icon="ℹ️")
        return
    fig = px.pie(g, names="source", values="value", hole=0.64, color_discrete_sequence=PALETTE)
    fig.update_traces(textposition="outside", textinfo="percent", marker=dict(line=dict(color="rgba(0,0,0,0)", width=2)),
                      hovertemplate="%{label}<br><b>%{value:,.2f} triệu đồng</b> (%{percent})<extra></extra>")
    total = g["value"].sum()
    fig.update_layout(showlegend=True, legend=dict(orientation="h", y=-0.1, x=0.5, xanchor="center"),
                      annotations=[dict(text=f"<b>{total:,.1f}</b><br><span style='font-size:12px'>triệu đồng</span>",
                                        x=0.5, y=0.5, showarrow=False, font=dict(size=22))])
    st.plotly_chart(style_fig(fig, title or f"Cơ cấu nguồn thu"))


# ---------- Bảng ----------
def income_table(df, key, selectable=False, days_left=False):
    """Bảng khoản thu gọn: số tiền dạng số (sắp xếp đúng), ngày chuẩn, trạng thái có màu."""
    if df.empty:
        st.info("Chưa có khoản thu nào phù hợp.", icon="📭")
        return None
    data = {
        "Mã": df["code"], "Nguồn": df["source"], "Nội dung": df["title"],
        "Số tiền (đ)": df["amount"], "Còn lại (đ)": df["amount"] - df["received_amount"],
        "Hạn dự kiến": pd.to_datetime(df["expected_pay_date"]),
        "Trạng thái": df["status"].map(status_txt),
    }
    if days_left:
        data["Còn (ngày)"] = (pd.to_datetime(df["expected_pay_date"]) - pd.Timestamp.today().normalize()).dt.days
    d = pd.DataFrame(data)
    money = st.column_config.NumberColumn(format="localized")
    cfg = {"Số tiền (đ)": money, "Còn lại (đ)": money,
           "Hạn dự kiến": st.column_config.DateColumn(format="DD/MM/YYYY"),
           "Mã": st.column_config.TextColumn(width="small"),
           "Trạng thái": st.column_config.TextColumn(width="medium")}
    kw = dict(hide_index=True, column_config=cfg, key=key)
    if selectable:
        return st.dataframe(d, on_select="rerun", selection_mode="single-row", **kw)
    st.dataframe(d, **kw)
    return None
