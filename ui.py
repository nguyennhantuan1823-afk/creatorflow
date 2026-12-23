"""Giao diện dùng chung: chủ đề màu, CSS, thẻ số liệu, biểu đồ, bảng."""
import base64 as _b64
import html as _html
import os as _os
from contextvars import ContextVar
from datetime import date

import pandas as pd
import plotly.express as px
import streamlit as st

import services as sv
from db import STATUS_LABEL
from services import vnd

# ---------- Logo ----------
_ASSETS = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "assets")
LOGO_PATH = _os.path.join(_ASSETS, "logo.png")


def _b64_file(name):
    try:
        with open(_os.path.join(_ASSETS, name), "rb") as f:
            return _b64.b64encode(f.read()).decode()
    except OSError:
        return ""


try:
    from logo_data import LOGO_B64  # logo nhúng sẵn trong mã nguồn
except Exception:
    LOGO_B64 = _b64_file("logo_256.png") or _b64_file("logo.png")


def logo_pil():
    """Ảnh logo dạng PIL để làm biểu tượng tab trình duyệt."""
    try:
        import io
        from PIL import Image
        return Image.open(io.BytesIO(_b64.b64decode(LOGO_B64)))
    except Exception:
        return "💸"
SLOGAN = "One Place, All Income"


def logo_img(size=44, cls="", radius=None):
    """Thẻ <img> logo CreatorFlow (nhúng base64 để chạy được trên mọi máy chủ)."""
    if not LOGO_B64:
        return f'<span class="{cls}" style="font-size:{int(size * .7)}px">💸</span>'
    r = f"border-radius:{radius}px;" if radius is not None else ""
    return (f'<img class="{cls}" src="data:image/png;base64,{LOGO_B64}" alt="CreatorFlow" '
            f'style="width:{size}px;height:{size}px;{r}">')


SPLASH_CSS = """
<style>
[data-testid="stSidebar"],[data-testid="stHeader"],[data-testid="stSidebarCollapsedControl"]{display:none !important}
/* vừa đăng xuất: ẩn ngay menu, hộp thoại, thông báo và nội dung trang cũ còn sót */
[data-baseweb="popover"],[data-testid="stPopoverBody"],[data-baseweb="tooltip"],[data-testid="stDialog"],[data-testid="stToastContainer"]{display:none !important}
[data-testid="stMain"]{visibility:hidden}[data-testid="stMain"] *:not(.cf-splash):not(.cf-splash *){visibility:hidden !important}
.cf-splash{visibility:visible}
.cf-splash{position:fixed;inset:0;z-index:999999;display:flex;flex-direction:column;align-items:center;justify-content:center;
  background:radial-gradient(1200px 700px at 50% 38%,#1b2a8a 0%,#0b1150 45%,#030628 100%);color:#fff;overflow:hidden;
  font-family:'Quicksand','Segoe UI',sans-serif;animation:cfOut .6s ease-in 4.5s forwards}
.cf-splash .glow{position:absolute;width:520px;height:520px;border-radius:50%;
  background:radial-gradient(circle,rgba(96,165,250,.35) 0%,rgba(124,77,255,.18) 40%,transparent 70%);
  top:50%;left:50%;transform:translate(-50%,-62%);animation:cfPulse 2.8s ease-in-out infinite}
.cf-splash .ring{position:absolute;width:300px;height:300px;border-radius:50%;border:1.5px solid rgba(165,180,252,.35);
  top:50%;left:50%;transform:translate(-50%,-70%) scale(.6);opacity:0;animation:cfRing 2.4s ease-out .4s infinite}
.cf-splash img{position:relative;width:180px;height:180px;border-radius:40px;
  box-shadow:0 0 0 1px rgba(255,255,255,.08),0 24px 80px rgba(59,130,246,.45);
  animation:cfIn 1.1s cubic-bezier(.2,.9,.25,1.2) both}
.cf-splash .name{position:relative;margin-top:30px;font-size:2.6rem;font-weight:700;letter-spacing:.5px;
  animation:cfUp .8s ease-out .7s both}
.cf-splash .name b{background:linear-gradient(90deg,#a78bfa,#60a5fa 55%,#e0f2fe);-webkit-background-clip:text;background-clip:text;color:transparent}
.cf-splash .slogan{position:relative;margin-top:10px;font-size:1.15rem;letter-spacing:4px;text-transform:uppercase;color:#c7d2fe;
  animation:cfUp .8s ease-out 1.2s both}
.cf-splash .bar{position:relative;margin-top:48px;width:220px;height:4px;border-radius:99px;background:rgba(255,255,255,.12);overflow:hidden;
  animation:cfUp .6s ease-out 1.5s both}
.cf-splash .bar i{display:block;height:100%;width:0;border-radius:99px;background:linear-gradient(90deg,#7c4dff,#60a5fa,#e0f2fe);
  animation:cfLoad 3.2s ease-in-out 1.6s forwards}
@keyframes cfIn{from{opacity:0;transform:scale(.6) translateY(20px)}to{opacity:1;transform:none}}
@keyframes cfUp{from{opacity:0;transform:translateY(14px)}to{opacity:1;transform:none}}
@keyframes cfLoad{to{width:100%}}
@keyframes cfPulse{0%,100%{opacity:.75;transform:translate(-50%,-62%) scale(1)}50%{opacity:1;transform:translate(-50%,-62%) scale(1.08)}}
@keyframes cfRing{0%{opacity:.7;transform:translate(-50%,-70%) scale(.6)}100%{opacity:0;transform:translate(-50%,-70%) scale(1.5)}}
@keyframes cfOut{to{opacity:0;visibility:hidden}}
@media (max-width:600px){.cf-splash img{width:130px;height:130px;border-radius:30px}.cf-splash .name{font-size:2rem}
  .cf-splash .slogan{font-size:.9rem;letter-spacing:2.5px}}
</style>
"""


def splash_html():
    return (SPLASH_CSS + '<div class="cf-splash"><div class="glow"></div><div class="ring"></div>'
            + logo_img(180) + '<div class="name">Creator<b>Flow</b></div>'
            f'<div class="slogan">{SLOGAN}</div><div class="bar"><i></i></div></div>')


# ---------- Chủ đề màu ----------
THEMES = {
    "Tím": dict(main="#7c4dff", dark="#5b21b6", light="#ede9fe", bg="#f6f3ff", g1="#8b5cf6", g2="#c4b5fd", emoji="🟣"),
    "Hồng": dict(main="#ec4899", dark="#be185d", light="#fce7f3", bg="#fff5fa", g1="#f472b6", g2="#fbcfe8", emoji="🩷"),
    "Xanh dương": dict(main="#3b82f6", dark="#1d4ed8", light="#dbeafe", bg="#f2f7ff", g1="#3b82f6", g2="#93c5fd", emoji="🔵"),
    "Xanh lá": dict(main="#10b981", dark="#047857", light="#d1fae5", bg="#f1fbf6", g1="#34d399", g2="#a7f3d0", emoji="🟢"),
    "Cam": dict(main="#f97316", dark="#c2410c", light="#ffedd5", bg="#fff8f1", g1="#fb923c", g2="#fed7aa", emoji="🟠"),
}
DEFAULT_THEME = "Tím"
_THEME = ContextVar("cf_theme", default=DEFAULT_THEME)


def set_theme(name):
    _THEME.set(name if name in THEMES else DEFAULT_THEME)


def theme():
    return THEMES[_THEME.get()]


def palette():
    return [theme()["main"], "#0ea5e9", "#14b8a6", "#f59e0b", "#ec4899", "#a855f7", "#64748b", "#84cc16"]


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
STATUS_HEX = {k: STATUS_COLORS[v] for k, v in STATUS_LABEL.items() if v in STATUS_COLORS}


def plot(fig):
    st.plotly_chart(fig, theme=None)


def status_txt(code):
    return f"{STATUS_EMOJI.get(code, '')} {STATUS_LABEL.get(code, code)}"


# ---------- CSS ----------
CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Quicksand:wght@400;500;600;700&display=swap');
.stApp,.stApp p,.stApp label,.stApp li,.stApp input,.stApp textarea,.stApp button,.stApp h1,.stApp h2,.stApp h3,
.stApp [data-testid="stMarkdownContainer"],.stApp [data-baseweb="select"] div{font-family:'Quicksand','Source Sans 3','Segoe UI',sans-serif}
.stApp{background:@BG@;color:#1f1b2e}
[data-testid="stHeader"]{background:transparent;pointer-events:none}
[data-testid="stHeader"] button,[data-testid="stExpandSidebarButton"],[data-testid="stSidebarCollapsedControl"]{pointer-events:auto}
[data-testid="stToolbarActions"],[data-testid="stMainMenu"],#MainMenu,footer,.stAppDeployButton,[data-testid="stAppDeployButton"]{display:none !important}
.block-container{padding-top:3.7rem;padding-bottom:3rem;max-width:1440px}
h1,h2,h3{color:@D@}

/* ---- thanh bên ---- */
[data-testid="stSidebar"]{background:linear-gradient(180deg,@M@ 0%,@D@ 100%) !important}
[data-testid="stSidebar"] *{color:#fff}
[data-testid="stSidebar"] [data-testid="stSidebarHeader"]{padding-bottom:0}
.cf-brand{text-align:center;padding:6px 0 18px;font-weight:800;letter-spacing:.5px;font-size:1.15rem}
.cf-brand .lg{width:72px;height:72px;margin:0 auto 10px;border-radius:20px;display:flex;align-items:center;justify-content:center;font-size:2rem;
  box-shadow:0 8px 24px rgba(10,15,80,.35),0 0 0 1px rgba(255,255,255,.18)}
.cf-brand .lg img{width:72px;height:72px;border-radius:20px;display:block}
[data-testid="stSidebar"] [data-testid="stRadioGroup"]{flex-direction:column;flex-wrap:nowrap;gap:4px}
[data-testid="stSidebar"] label[data-testid="stRadioOption"]{width:100%;border:0;border-radius:14px;padding:12px 14px;background:transparent}
[data-testid="stSidebar"] label[data-testid="stRadioOption"]:hover{background:rgba(255,255,255,.13)}
[data-testid="stSidebar"] label[data-testid="stRadioOption"][data-selected="true"]{background:rgba(255,255,255,.26)}
[data-testid="stSidebar"] label[data-testid="stRadioOption"] p{color:#fff;font-weight:600;font-size:1rem}
.cf-foot{position:fixed;bottom:14px;left:0;width:250px;text-align:center;font-size:.8rem;opacity:.85;color:#fff}

/* ---- thanh trên ---- */
.cf-hello{text-align:right;font-size:.98rem;white-space:nowrap}
.cf-guest{display:inline-block;background:rgba(245,158,11,.18);color:#b45309;border-radius:99px;padding:2px 10px;font-size:.76rem;font-weight:700;margin-left:8px}
[data-testid="stPopover"]>button{border-radius:999px !important;background:#fff;border:1px solid rgba(0,0,0,.06) !important;box-shadow:0 2px 8px rgba(80,50,160,.1)}
[data-testid="stTextInput"] input{border-radius:14px}
.stApp [data-testid="stTextInput"] div[data-baseweb="input"]{border-radius:999px;background:#fff;border:1px solid rgba(124,77,255,.12)}

/* ---- tiêu đề, thẻ ---- */
.cf-pt{font-size:clamp(1.45rem,2.1vw,1.9rem);white-space:nowrap;font-weight:700;color:@D@;line-height:1.2;padding-top:4px}
.cf-ps{font-size:.95rem;opacity:.65;margin-top:2px}
.cf-ct{font-size:1.02rem;font-weight:700;color:@D@;margin:2px 0 2px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
[data-testid="stWidgetLabel"] p{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:100%}
[data-testid="stSidebar"] [role=radiogroup] label p{white-space:nowrap}
p,li{text-wrap:pretty}h1,h2,h3{text-wrap:balance}
.cf-u{font-weight:500;opacity:.6;font-size:.82rem}
.cf-sec{font-size:1.1rem;font-weight:700;color:@D@;margin:22px 0 2px}
.cf-sec-s{font-size:.88rem;opacity:.65;margin-bottom:8px}
[data-testid="stVerticalBlockBorderWrapper"]{background:#fff;border:1px solid rgba(124,77,255,.08) !important;border-radius:20px !important;box-shadow:0 6px 22px rgba(80,50,160,.07)}
[data-testid="stDialog"] [data-testid="stVerticalBlockBorderWrapper"]{box-shadow:none}
div[role="dialog"]{border-radius:22px !important}
div[role="dialog"] h2{color:@D@;font-weight:700}

/* ---- thẻ số liệu chuyển sắc ---- */
.cf-g{display:flex;align-items:center;gap:12px;border-radius:20px;padding:16px 16px;color:#fff;min-height:96px;overflow:hidden;box-shadow:0 12px 26px rgba(0,0,0,.13)}
.cf-g .ic{width:46px;height:46px;border-radius:50%;background:rgba(255,255,255,.28);display:flex;align-items:center;justify-content:center;font-size:1.45rem;flex:none}
.cf-g>div:last-child{min-width:0;flex:1}.cf-g .l{font-size:.88rem;font-weight:600;opacity:.96;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.cf-g .v{font-size:1.22rem;font-weight:800;line-height:1.25;white-space:nowrap}
.cf-g .d{font-size:.75rem;font-weight:700;opacity:.92}
.cf-g{margin-bottom:1rem}
.cf-card{border:1px solid rgba(124,77,255,.1);border-radius:16px;padding:14px 16px;background:#fff;box-shadow:0 4px 14px rgba(80,50,160,.06);height:100%}
.cf-card .l{font-size:.86rem;opacity:.75;font-weight:600}.cf-card .v{font-size:1.4rem;font-weight:800;line-height:1.3;margin-top:3px}
.cf-card .h{font-size:.78rem;opacity:.6;margin-top:3px}
.cf-card.good{background:#ecfdf5;border-color:rgba(16,185,129,.4)}.cf-card.good .v{color:#059669}
.cf-card.bad{background:#fef2f2;border-color:rgba(239,68,68,.4)}.cf-card.bad .v{color:#dc2626}
.cf-up{color:#059669;font-weight:700;font-size:.78rem}.cf-down{color:#dc2626;font-weight:700;font-size:.78rem}

/* ---- thẻ nguồn thu ---- */
.cf-src .top{display:flex;align-items:center;gap:12px}
.cf-src .top>div:last-child{min-width:0;flex:1}
.cf-src .ic{width:46px;height:46px;border-radius:14px;background:@L@;display:flex;align-items:center;justify-content:center;font-size:1.4rem;flex:none}
.cf-src .nm{font-weight:700;font-size:1.05rem;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.cf-src .tp{font-size:.8rem;opacity:.6;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.cf-src .amt{font-size:1.5rem;font-weight:800;color:@D@;margin:12px 0 2px}.cf-src .sub{font-size:.82rem;opacity:.65;margin-bottom:8px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
[class*="st-key-srcdel"] button{background:#ef4444 !important;border-color:#ef4444 !important;color:#fff !important}
[class*="st-key-srcdel"] button *{color:#fff !important}

/* ---- danh sách ---- */
.cf-up-row{display:flex;align-items:center;flex-wrap:wrap;gap:6px 12px;padding:11px 4px;border-bottom:1px solid rgba(124,77,255,.1)}
.cf-up-row:last-child{border-bottom:0}
.cf-up-row .dot{width:10px;height:10px;border-radius:50%;flex:none}
.cf-up-row .m{flex:1 1 170px;min-width:0;font-size:.93rem}
.cf-up-row .m b{white-space:nowrap}
.cf-up-row .m .s{font-size:.78rem;opacity:.6;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.cf-up-row .r{margin-left:auto;flex:0 0 auto;display:flex;align-items:center;gap:8px;white-space:nowrap;font-size:.93rem}
.cf-chip{display:inline-block;border-radius:99px;padding:1px 9px;font-size:.74rem;font-weight:700;margin-left:0;white-space:nowrap}
.cf-chip.red{background:rgba(239,68,68,.14);color:#dc2626}.cf-chip.amb{background:rgba(245,158,11,.16);color:#b45309}
.cf-chip.gry{background:rgba(128,128,128,.16)}

/* ---- nút, lựa chọn dạng viên thuốc ---- */
button[kind^="primary"],button[data-testid^="stBaseButton-primary"]{background:@M@ !important;border-color:@M@ !important;color:#fff !important;border-radius:999px !important;font-weight:700}
button[kind^="primary"] *,button[data-testid^="stBaseButton-primary"] *{color:#fff !important}
button[kind^="primary"]:hover,button[data-testid^="stBaseButton-primary"]:hover{filter:brightness(1.08)}
button:disabled{opacity:.42 !important;filter:grayscale(.2)}
button[kind="secondary"],button[data-testid="stBaseButton-secondary"]{border-radius:12px;border:1px solid rgba(124,77,255,.25);background:#fff;font-weight:600}
[data-testid="stRadioGroup"]{gap:6px;flex-wrap:wrap}
label[data-testid="stRadioOption"]{padding:5px 13px;border:1px solid rgba(124,77,255,.18);border-radius:999px;margin:0;cursor:pointer;background:#fff}
label[data-testid="stRadioOption"]>div>div:first-child{display:none}
label[data-testid="stRadioOption"][data-selected="true"]{background:@M@;border-color:@M@}
label[data-testid="stRadioOption"][data-selected="true"] p{color:#fff;font-weight:700}
label[data-testid="stRadioOption"] p{font-size:.92rem;margin:0}
button[data-variant="segmented_control"][data-selected="true"]{background:@L@ !important;border-color:@M@ !important}
button[data-variant="segmented_control"][data-selected="true"] p{color:@D@ !important;font-weight:700}
[data-testid="stTab"][data-selected="true"],[data-testid="stTab"][data-selected="true"] p{color:@D@ !important}
.react-aria-SelectionIndicator{background-color:@M@ !important}
[data-testid="stProgress"] [role="progressbar"]>div>div{background:@M@}


/* ---- khác ---- */
.cf-words{background:#ecfdf5;border-left:4px solid #10b981;border-radius:8px;padding:8px 12px;font-size:.92rem;margin:2px 0 8px}
.cf-step{display:inline-block;background:@M@;color:#fff;border-radius:99px;padding:1px 10px;font-size:.78rem;font-weight:700;margin-right:6px}
.cf-empty{text-align:center;padding:28px 10px}.cf-empty .t{font-size:1.25rem;font-weight:800;margin-bottom:4px}.cf-empty .s{opacity:.65;margin-bottom:14px}
.cf-logo{display:flex;align-items:center;gap:12px;font-weight:800;font-size:1.35rem;letter-spacing:-.3px;padding-top:4px}
.cf-logo img{border-radius:12px;box-shadow:0 6px 18px rgba(30,40,140,.25)}
.cf-logo small{display:block;font-size:.72rem;font-weight:600;letter-spacing:2px;text-transform:uppercase;opacity:.55;margin-top:1px}
.cf-hero-logo{margin:34px 0 -18px}
.cf-hero-logo img{border-radius:26px;box-shadow:0 14px 40px rgba(30,40,140,.28)}
.cf-big{font-size:clamp(2.2rem,5vw,3.4rem);font-weight:800;line-height:1.08;letter-spacing:-1.2px;margin:46px 0 16px;color:@D@}
.cf-lead{font-size:1.1rem;opacity:.7;max-width:34ch;margin:0 0 22px;line-height:1.55}
.cf-points{list-style:none;padding:0;margin:0;font-size:1rem;opacity:.85}
.cf-points li{margin:8px 0}.cf-points li:before{content:"✓";color:#059669;font-weight:800;margin-right:10px}
.cf-st{display:flex;gap:12px;align-items:flex-start;padding:9px 4px}
.cf-st .n{width:28px;height:28px;border-radius:50%;display:inline-flex;align-items:center;justify-content:center;font-weight:800;font-size:.85rem;flex:none;background:rgba(128,128,128,.22)}
.cf-st.done .n{background:#10b981;color:#fff}.cf-st.todo{opacity:.5}.cf-st .s{font-size:.86rem;opacity:.75;margin-top:1px}
.cf-st.cur .n{background:@M@;color:#fff}
.cf-story{border-left:4px solid @M@;background:@L@;border-radius:10px;padding:12px 16px;margin:8px 0 12px;line-height:1.55}
.cf-real{font-size:.84rem;opacity:.7;margin:4px 0 10px}
.cf-why{border:1px solid rgba(124,77,255,.1);border-radius:18px;padding:18px 20px;height:100%;background:#fff;box-shadow:0 4px 14px rgba(80,50,160,.06)}
.cf-why .t{font-weight:800;font-size:1.02rem;margin:6px 0 4px}.cf-why .s{font-size:.9rem;opacity:.75;line-height:1.5}.cf-why .e{font-size:1.5rem}
.cf-swatch{height:12px;border-radius:99px;background:linear-gradient(90deg,@M@,@G2@);margin-top:8px}
@media (max-width:900px){.cf-foot{display:none}}

/* ---- màu chữ và ô nhập luôn rõ, kể cả khi trình duyệt ở chế độ tối ---- */
[data-testid="stWidgetLabel"],[data-testid="stWidgetLabel"] p,[data-testid="stWidgetLabel"] label{color:#1f1b2e}
[data-testid="stMain"] input,[data-testid="stMain"] textarea,[data-testid="stDialog"] input,[data-testid="stDialog"] textarea{color:#1f1b2e !important;background:#fff !important;-webkit-text-fill-color:#1f1b2e}
[data-testid="stMain"] input::placeholder,[data-testid="stDialog"] input::placeholder,[data-testid="stMain"] textarea::placeholder,[data-testid="stDialog"] textarea::placeholder{color:#9a93ad !important;-webkit-text-fill-color:#9a93ad !important;opacity:1}
[data-testid="stMain"] [data-baseweb="select"]>div,[data-testid="stDialog"] [data-baseweb="select"]>div,[data-baseweb="input"],[data-baseweb="base-input"]{background:#fff !important;color:#1f1b2e}
[data-baseweb="popover"] [role="listbox"],[data-baseweb="menu"]{background:#fff !important}
[data-baseweb="popover"] li,[data-baseweb="menu"] li{color:#1f1b2e !important}
[data-testid="stExpander"] summary,[data-testid="stExpander"] summary p{color:#1f1b2e}
[data-testid="stMain"] [data-testid="stCaptionContainer"],[data-testid="stDialog"] [data-testid="stCaptionContainer"]{color:#3f3856 !important;opacity:1 !important}
[data-testid="stMain"] [data-testid="stCaptionContainer"] p,[data-testid="stDialog"] [data-testid="stCaptionContainer"] p{color:#3f3856 !important;font-weight:500}

/* ---- thanh bên: nút mở lại luôn thấy được ---- */
[data-testid="stExpandSidebarButton"],[data-testid="stSidebarCollapsedControl"]{display:flex !important;visibility:visible !important;opacity:1 !important;z-index:1000}
[data-testid="stExpandSidebarButton"],[data-testid="stSidebarCollapsedControl"],[data-testid="stExpandSidebarButton"] button,[data-testid="stSidebarCollapsedControl"] button{background:@M@ !important;color:#fff !important;border-radius:999px !important;box-shadow:0 4px 12px rgba(0,0,0,.22);min-width:38px;min-height:38px;align-items:center;justify-content:center}
[data-testid="stExpandSidebarButton"] svg,[data-testid="stSidebarCollapsedControl"] svg{color:#fff !important;fill:#fff !important}
[data-testid="stSidebarCollapseButton"] button{color:#fff !important}

/* ---- thanh trên và vùng bấm ---- */
.st-key-topbar [data-testid="stPopover"] button{min-height:42px;width:100%}
.st-key-topbar [data-testid="stColumn"]{min-width:0}
.st-key-topbar [data-testid="stColumn"]:nth-child(1){flex:1 1 0 !important}
.st-key-topbar [data-testid="stColumn"]:nth-child(2){flex:0 1 auto !important;width:auto !important}
.st-key-topbar [data-testid="stColumn"]:nth-child(n+3){flex:0 0 84px !important;width:84px !important;min-width:84px !important}

/* ---- co giãn theo kích thước màn hình ---- */
@media (max-width:1250px){
  [data-testid="stMain"] [data-testid="stHorizontalBlock"]{flex-wrap:wrap;row-gap:1rem}
  [data-testid="stMain"] [data-testid="stColumn"]{min-width:calc(50% - 1rem) !important}
  [data-testid="stMain"] .st-key-topbar [data-testid="stHorizontalBlock"]{flex-wrap:nowrap}
  [data-testid="stMain"] .st-key-topbar [data-testid="stColumn"]{min-width:0 !important}
  .cf-g .v{font-size:1.1rem}.cf-g .l{font-size:.8rem}.cf-g{padding:13px 14px}
}
@media (max-width:760px){
  [data-testid="stMain"] [data-testid="stColumn"]{min-width:100% !important}
  [data-testid="stMain"] .st-key-topbar [data-testid="stColumn"]{min-width:0 !important}
  .cf-hello{display:none}
  .block-container{padding-left:.9rem;padding-right:.9rem}
  .cf-big{margin-top:18px}
}
</style>
"""


def inject_css():
    t = theme()
    css = (CSS.replace("@BG@", t["bg"]).replace("@M@", t["main"]).replace("@D@", t["dark"])
           .replace("@L@", t["light"]).replace("@G2@", t["g2"]))
    st.markdown(css, unsafe_allow_html=True)


# ---------- Thành phần giao diện ----------
def page_title(text, sub=""):
    s = f'<div class="cf-ps">{sub}</div>' if sub else ""
    st.markdown(f'<div class="cf-pt">{text}</div>{s}', unsafe_allow_html=True)


def hero(icon, title, subtitle=""):
    page_title(title, subtitle)
    st.write("")


def card_title(text, unit=False):
    u = f' <span class="cf-u">· {unit_label()}</span>' if unit else ""
    st.markdown(f'<div class="cf-ct">{text}{u}</div>', unsafe_allow_html=True)


def section(title, sub=""):
    st.markdown(f'<div class="cf-sec">{title}</div>' + (f'<div class="cf-sec-s">{sub}</div>' if sub else ""),
                unsafe_allow_html=True)


def gradient_kpi(col, emoji, label, value, c1, c2, delta=None):
    d = ""
    if delta is not None:
        d = f'<div class="d">{"▲" if delta >= 0 else "▼"} {abs(delta):.1f}% so với kỳ trước</div>'
    col.markdown(f'<div class="cf-g" style="background:linear-gradient(135deg,{c1},{c2})"><div class="ic">{emoji}</div>'
                 f'<div><div class="l">{label}</div><div class="v">{value}</div>{d}</div></div>', unsafe_allow_html=True)


def kpi(col, label, value, hint="", color=None, delta=None, tip=""):
    tone = "good" if color == "#10b981" else "bad" if color == "#ef4444" else ""
    d = ""
    if delta is not None:
        cls = "cf-up" if delta >= 0 else "cf-down"
        d = f'<div class="{cls}">{"▲" if delta >= 0 else "▼"} {abs(delta):.1f}% so với kỳ trước</div>'
    h = f'<div class="h">{hint}</div>' if hint else ""
    col.markdown(f'<div class="cf-card {tone}" title="{tip}"><div class="l">{label}</div><div class="v">{value}</div>{h}{d}</div>',
                 unsafe_allow_html=True)


def pct_change(cur, prev):
    if prev is None or prev == 0:
        return None
    return (cur - prev) / prev * 100


def words_box(amount):
    st.markdown(f'<div class="cf-words">💬 Bằng chữ: <b>{sv.vn_words(amount)}</b> &nbsp;·&nbsp; {sv.vnd_base(amount)}</div>',
                unsafe_allow_html=True)


def show_msgs(errors=(), warns=()):
    for e in errors:
        st.error(e, icon="⛔")
    for w in warns:
        st.warning(w, icon="⚠️")


def empty_chart_note():
    st.info("Không có dữ liệu trong bộ lọc hiện tại. Hãy nới rộng kỳ xem hoặc bỏ bớt điều kiện lọc.", icon="🔎")


# ---------- Biểu đồ ----------
def unit_div():
    code, rate = sv.cur()
    return 1e6 if code == "VND" else rate


def unit_label():
    code, _ = sv.cur()
    return "triệu đồng" if code == "VND" else code


def wrap_label(text, n=14):
    """Ngắt nhãn dài bằng <br> để nhãn trục không đè lên nhau."""
    lines, cur = [], ""
    for w in str(text).split():
        if cur and len(cur) + 1 + len(w) > n:
            lines.append(cur)
            cur = w
        else:
            cur = (cur + " " + w).strip()
    if cur:
        lines.append(cur)
    return "<br>".join(lines)


def style_fig(fig, title=None, unit=None, height=290, legend="auto"):
    """Quy ước chung: không có tiêu đề trục (đơn vị nằm ở tiêu đề thẻ), chú giải nằm phía trên biểu đồ
    (phía dưới nếu biểu đồ có tiêu đề riêng) để không bao giờ đè lên nhãn trục."""
    has_legend = fig.layout.showlegend is not False and len(fig.data) > 1
    pos = legend if legend != "auto" else ("bottom" if title else "top")
    fcol = "#3b3550"
    if pos == "top":
        leg = dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0, title=None, font=dict(color=fcol, size=12))
        t, bm = (40 if title else 8) + (30 if has_legend else 0), 6
    else:
        leg = dict(orientation="h", yanchor="top", y=-0.22, xanchor="center", x=0.5, title=None, font=dict(color=fcol, size=12))
        t, bm = (40 if title else 10), 6 + (34 if has_legend else 0)
    fig.update_layout(
        title=dict(text=title, x=0, font=dict(size=15)) if title else None,
        margin=dict(l=6, r=10, t=t, b=bm), height=height, legend=leg, hovermode="closest",
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Quicksand, Segoe UI, Arial, sans-serif", size=12, color=fcol), colorway=palette())
    fig.update_xaxes(showgrid=False, title=None, tickfont=dict(color="#4b4560"), linecolor="rgba(124,77,255,.2)", automargin=True)
    fig.update_yaxes(gridcolor="rgba(124,77,255,.12)", title=None, zeroline=False, tickfont=dict(color="#4b4560"), automargin=True)
    return fig


def _hover():
    return f"%{{y:,.2f}} {unit_label()}"


def build_chart_df(df, metric, group, split=False):
    d = df.copy()
    d["value"] = sv.metric_value(d, metric) / unit_div()
    gd = pd.to_datetime(d["generated_date"])
    if group == "Tháng":
        d["key"], d["x"] = gd.dt.strftime("%Y-%m"), gd.dt.strftime("T%m/%y")
    elif group == "Tuần":
        mon = gd - pd.to_timedelta(gd.dt.weekday, unit="D")
        d["key"], d["x"] = mon.dt.strftime("%Y-%m-%d"), mon.dt.strftime("Tuần %d/%m")
    elif group == "Ngày":
        d["key"], d["x"] = gd.dt.strftime("%Y-%m-%d"), gd.dt.strftime("%d/%m")
    elif group == "Nguồn thu":
        d["key"] = d["x"] = d["source"]
    else:
        d["key"] = d["x"] = d["status"].map(STATUS_LABEL)
    color = "source" if (split and group in ("Tháng", "Tuần", "Ngày")) else None
    keys = ["key", "x"] + ([color] if color else [])
    g = d.groupby(keys, as_index=False)["value"].sum()
    g = g.sort_values("value", ascending=False) if group in ("Nguồn thu", "Trạng thái") else g.sort_values("key")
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
              color_discrete_sequence=palette(), labels={"x": "", "value": unit_label(), "source": "Nguồn"})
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
    fig.update_traces(hovertemplate="%{x}<br><b>" + _hover() + "</b><extra>%{fullData.name}</extra>")
    if ckey == "x":
        fig.update_layout(showlegend=False)
    plot(style_fig(fig, f"{metric} theo {group.lower()}", height=340))


def _fig_donut(names, values, cmap=None, center_label=""):
    g = pd.DataFrame({"n": list(names), "v": list(values)})
    g = g[g["v"] > 0]
    if g.empty:
        return None
    fig = px.pie(g, names="n", values="v", hole=0.66, color="n", color_discrete_map=cmap, color_discrete_sequence=palette())
    fig.update_traces(textposition="inside", textinfo="percent", insidetextfont=dict(color="#fff", size=12), marker=dict(line=dict(color="#fff", width=2)),
                      hovertemplate="%{label}<br><b>%{value:,.2f} " + unit_label() + "</b> (%{percent})<extra></extra>")
    total = g["v"].sum()
    fig.update_layout(showlegend=True, uniformtext=dict(minsize=10, mode="hide"),
                      legend=dict(orientation="h", y=-0.08, x=0.5, xanchor="center", yanchor="top", font=dict(size=11)),
                      annotations=[dict(text=f"<b>{total:,.1f}</b>" + (f"<br><span style='font-size:10px'>{center_label}</span>" if center_label else ""),
                                        x=0.5, y=0.5, showarrow=False, font=dict(size=18, color="#3b3550"))])
    return style_fig(fig, unit='', height=300, legend='bottom')


def _fig_monthly(df):
    d = df[df["status"] != "CANCELLED"].copy()
    gd = pd.to_datetime(d["generated_date"])
    d["key"], d["x"] = gd.dt.strftime("%Y-%m"), gd.dt.strftime("T%m/%y")
    g = d.groupby(["key", "x"], as_index=False).agg(**{"Phát sinh": ("amount", "sum"), "Đã nhận": ("received_amount", "sum")})
    g = g.sort_values("key")
    for c in ("Phát sinh", "Đã nhận"):
        g[c] = g[c] / unit_div()
    m = g.melt(id_vars=["key", "x"], value_vars=["Phát sinh", "Đã nhận"], var_name="Loại", value_name="v")
    fig = px.bar(m, x="x", y="v", color="Loại", barmode="group", category_orders={"x": list(g["x"])},
                 color_discrete_map={"Phát sinh": theme()["dark"], "Đã nhận": "#22c55e"})
    fig.update_traces(hovertemplate="%{x}<br><b>" + _hover() + "</b><extra>%{fullData.name}</extra>")
    fig.update_layout(bargap=0.3)
    fig.update_xaxes(tickangle=0)
    try:
        fig.update_traces(marker_cornerradius=6)
    except Exception:
        pass
    return style_fig(fig, height=300)


def _fig_by_source(df):
    d = df[df["status"] != "CANCELLED"]
    g = d.groupby("source", as_index=False).agg(**{"Phát sinh": ("amount", "sum"), "Đã nhận": ("received_amount", "sum")})
    for c in ("Phát sinh", "Đã nhận"):
        g[c] = g[c] / unit_div()
    m = g.melt(id_vars="source", value_vars=["Phát sinh", "Đã nhận"], var_name="Loại", value_name="v")
    fig = px.bar(m, y="source", x="v", color="Loại", barmode="group", orientation="h",
                 color_discrete_map={"Phát sinh": theme()["dark"], "Đã nhận": "#22c55e"})
    fig.update_traces(hovertemplate="%{y}<br><b>%{x:,.2f} " + unit_label() + "</b><extra>%{fullData.name}</extra>")
    fig.update_layout(bargap=0.3)
    style_fig(fig, height=300)
    fig.update_xaxes(gridcolor="rgba(124,77,255,.12)")
    fig.update_yaxes(gridcolor="rgba(0,0,0,0)", autorange="reversed", ticksuffix="  ")
    return fig


def _collection_parts(df):
    d = df[df["status"] != "CANCELLED"]
    rem = d["amount"] - d["received_amount"]
    return {
        "Đã nhận": float(d["received_amount"].sum()),
        "Chờ đối soát": float(rem[d["status"] == "PAID_UNRECONCILED"].sum()),
        "Còn chờ": float(rem[d["status"].isin(["APPROVED", "PENDING_PAYMENT", "PARTIALLY_PAID"])].sum()),
        "Trễ hạn": float(rem[d["status"] == "OVERDUE"].sum()),
    }


def _fig_collection(parts):
    rows = pd.DataFrame({"Loại": list(parts), "v": [v / unit_div() for v in parts.values()], "y": ["Tiến độ"] * 4})
    fig = px.bar(rows, x="v", y="y", color="Loại", orientation="h", barmode="stack",
                 color_discrete_map={"Đã nhận": "#22c55e", "Chờ đối soát": "#06b6d4", "Còn chờ": "#f59e0b", "Trễ hạn": "#ef4444"})
    fig.update_traces(hovertemplate="<b>%{x:,.2f} " + unit_label() + "</b><extra>%{fullData.name}</extra>")
    fig.update_layout(bargap=0.25)
    style_fig(fig, height=230)
    fig.update_yaxes(visible=False)
    fig.update_xaxes(gridcolor="rgba(124,77,255,.12)")
    return fig


@st.cache_data(show_spinner=False, max_entries=64)
def _cached_fig(kind, data, theme_name, code, rate, extra=""):
    """Dựng biểu đồ có lưu đệm. theme_name/code/rate nằm trong khóa nên đổi màu hoặc tiền tệ sẽ dựng lại."""
    if kind == "monthly":
        return _fig_monthly(data)
    if kind == "by_source":
        return _fig_by_source(data)
    if kind == "status":
        d = data[data["status"] != "CANCELLED"].copy()
        d["lab"] = d["status"].map(STATUS_LABEL)
        d["v"] = d["amount"] / unit_div()
        g = d.groupby("lab", as_index=False)["v"].sum()
        return _fig_donut(g["lab"], g["v"], cmap=STATUS_COLORS)
    if kind == "share":
        d = data.copy()
        d["value"] = sv.metric_value(d, extra) / unit_div()
        g = d.groupby("source", as_index=False)["value"].sum()
        return _fig_donut(g["source"], g["value"])
    if kind == "collection":
        return _fig_collection(data)
    return None


def _show(kind, data, extra="", empty="Chưa có số liệu để vẽ."):
    code, rate = sv.cur()
    fig = _cached_fig(kind, data, _THEME.get(), code, rate, extra)
    if fig is None:
        st.info(empty, icon="ℹ️")
    else:
        plot(fig)


def share_chart(df, metric, title=None):
    _show("share", df, metric)


def chart_status(df):
    _show("status", df)


def chart_monthly(df):
    _show("monthly", df)


def chart_by_source(df):
    _show("by_source", df)


def chart_collection(df):
    parts = _collection_parts(df)
    if sum(parts.values()) <= 0:
        st.info("Chưa có số liệu.", icon="ℹ️")
    else:
        _show("collection", parts)
    return parts


# ---------- Danh sách HTML ----------
def upcoming_list(df, limit=5):
    w = df[df["status"].isin(["APPROVED", "PENDING_PAYMENT", "OVERDUE", "PARTIALLY_PAID"])].copy()
    w["rem"] = w["amount"] - w["received_amount"]
    w = w[w["rem"] > 0].sort_values("expected_pay_date").head(limit)
    if w.empty:
        st.success("Không có khoản nào đang chờ tiền về.", icon="🎉")
        return
    rows = ""
    for _, r in w.iterrows():
        days = (date.fromisoformat(r["expected_pay_date"]) - date.today()).days
        if days < 0:
            chip, cls, dot = f"Trễ {-days} ngày", "red", "#ef4444"
        elif days == 0:
            chip, cls, dot = "Hôm nay", "amb", "#f59e0b"
        else:
            chip, cls, dot = f"Còn {days} ngày", ("amb" if days <= 3 else "gry"), ("#f59e0b" if days <= 3 else "#94a3b8")
        rows += (f'<div class="cf-up-row"><span class="dot" style="background:{dot}"></span><div class="m"><b>{_html.escape(r["code"])}</b>'
                 f' · {_html.escape(r["source"])}<div class="s">{_html.escape(r["title"] or "")}</div></div>'
                 f'<div class="r"><b>{vnd(r["rem"])}</b><span class="cf-chip {cls}">{chip}</span></div></div>')
    st.markdown(rows, unsafe_allow_html=True)


def recent_list(df, limit=5):
    w = df.sort_values(["generated_date", "id"], ascending=False).head(limit)
    if w.empty:
        st.caption("Chưa có khoản thu nào.")
        return
    rows = ""
    for _, r in w.iterrows():
        col = STATUS_HEX.get(r["status"], "#94a3b8")
        rows += (f'<div class="cf-up-row"><span class="dot" style="background:{col}"></span><div class="m"><b>{_html.escape(r["code"])}</b>'
                 f' · {_html.escape(r["source"])}<div class="s">{date.fromisoformat(r["generated_date"]):%d/%m/%Y} · {_html.escape(r["title"] or "")}</div></div>'
                 f'<div class="r"><b style="color:#059669">+{vnd(r["amount"])}</b>'
                 f'<span class="cf-chip" style="background:{col}22;color:{col}">{STATUS_LABEL.get(r["status"], "")}</span></div></div>')
    st.markdown(rows, unsafe_allow_html=True)


# ---------- Bảng ----------
def income_table(df, key, selectable=False, days_left=False):
    if df.empty:
        st.info("Chưa có khoản thu nào phù hợp.", icon="📭")
        return None
    code, rate = sv.cur()
    sym = sv.CURRENCIES[code]["symbol"]
    data = {
        "Mã": df["code"], "Nguồn": df["source"], "Nội dung": df["title"],
        f"Số tiền ({sym})": df["amount"] / rate, f"Còn lại ({sym})": (df["amount"] - df["received_amount"]) / rate,
        "Hạn dự kiến": pd.to_datetime(df["expected_pay_date"]), "Trạng thái": df["status"].map(status_txt),
    }
    if days_left:
        data["Còn (ngày)"] = (pd.to_datetime(df["expected_pay_date"]) - pd.Timestamp.today().normalize()).dt.days
    d = pd.DataFrame(data)
    money = st.column_config.NumberColumn(format="localized")
    cfg = {f"Số tiền ({sym})": money, f"Còn lại ({sym})": money,
           "Hạn dự kiến": st.column_config.DateColumn(format="DD/MM/YYYY"),
           "Mã": st.column_config.TextColumn(width="small"), "Trạng thái": st.column_config.TextColumn(width="medium")}
    kw = dict(hide_index=True, column_config=cfg, key=key)
    if selectable:
        return st.dataframe(d, on_select="rerun", selection_mode="single-row", **kw)
    st.dataframe(d, **kw)
    return None
