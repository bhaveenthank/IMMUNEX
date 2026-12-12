"""IMMUNEX look and feel: one stylesheet + small html building blocks used by every page.

Colours: deep teal for structure, coral for "act on this", amber / green / red for status.
Everything here is plain html/css rendered with st.html, so no extra packages.
"""
from __future__ import annotations

import html as _h

import plotly.graph_objects as go
import streamlit as st

INK, MUTED, LINE = "#10262e", "#6a7f87", "#e3eaec"
TEAL, TEAL_DARK, CORAL, AMBER, GREEN, RED, VIOLET, SLATE = "#0f5c69", "#0b3f4a", "#ec6a43", "#f0a73a", "#2a9d77", "#d64a3a", "#6a5acd", "#8a9aa0"
SERIES = [TEAL, CORAL, AMBER, VIOLET, GREEN, SLATE, RED]
POLICY_COLORS = {"random": "#b4c0c4", "round_robin": "#8a9aa0", "abc": AMBER, "risk_rank": "#3b82c4",
                 "greedy_bundle": VIOLET, "gira": CORAL}

# small line icons (24px grid, stroke based)
_ICONS = {
    "shield": '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>',
    "alert": '<path d="M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/>',
    "eye": '<path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/>',
    "box": '<path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z"/><polyline points="3.27 6.96 12 12.01 20.73 6.96"/><line x1="12" y1="22.08" x2="12" y2="12"/>',
    "check": '<path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/>',
    "clock": '<circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/>',
    "pulse": '<polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/>',
    "layers": '<polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 17 12 22 22 17"/><polyline points="2 12 12 17 22 12"/>',
    "database": '<ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M21 12c0 1.66-4 3-9 3s-9-1.34-9-3"/><path d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5"/>',
    "cart": '<circle cx="9" cy="21" r="1"/><circle cx="20" cy="21" r="1"/><path d="M1 1h4l2.68 13.39a2 2 0 0 0 2 1.61h9.72a2 2 0 0 0 2-1.61L23 6H6"/>',
    "trend": '<polyline points="23 6 13.5 15.5 8.5 10.5 1 18"/><polyline points="17 6 23 6 23 12"/>',
    "graph": '<circle cx="18" cy="5" r="3"/><circle cx="6" cy="12" r="3"/><circle cx="18" cy="19" r="3"/><line x1="8.59" y1="13.51" x2="15.42" y2="17.49"/><line x1="15.41" y1="6.51" x2="8.59" y2="10.49"/>',
    "pin": '<path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"/><circle cx="12" cy="10" r="3"/>',
    "target": '<circle cx="12" cy="12" r="10"/><circle cx="12" cy="12" r="6"/><circle cx="12" cy="12" r="2"/>',
    "zap": '<polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/>',
    "cpu": '<rect x="4" y="4" width="16" height="16" rx="2"/><rect x="9" y="9" width="6" height="6"/><line x1="9" y1="1" x2="9" y2="4"/><line x1="15" y1="1" x2="15" y2="4"/><line x1="9" y1="20" x2="9" y2="23"/><line x1="15" y1="20" x2="15" y2="23"/><line x1="20" y1="9" x2="23" y2="9"/><line x1="20" y1="14" x2="23" y2="14"/><line x1="1" y1="9" x2="4" y2="9"/><line x1="1" y1="14" x2="4" y2="14"/>',
    "clipboard": '<path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"/><rect x="8" y="2" width="8" height="4" rx="1"/>',
    "lock": '<rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/>',
    "bars": '<line x1="12" y1="20" x2="12" y2="10"/><line x1="18" y1="20" x2="18" y2="4"/><line x1="6" y1="20" x2="6" y2="16"/>',
    "flask": '<path d="M9 3h6"/><path d="M10 3v6L4 20a1 1 0 0 0 1 1.5h14a1 1 0 0 0 1-1.5L14 9V3"/>',
    "search": '<circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/>',
    "scan": '<path d="M3 7V5a2 2 0 0 1 2-2h2"/><path d="M17 3h2a2 2 0 0 1 2 2v2"/><path d="M21 17v2a2 2 0 0 1-2 2h-2"/><path d="M7 21H5a2 2 0 0 1-2-2v-2"/><line x1="7" y1="8" x2="7" y2="16"/><line x1="11" y1="8" x2="11" y2="16"/><line x1="15" y1="8" x2="15" y2="16"/>',
    "x": '<circle cx="12" cy="12" r="10"/><line x1="15" y1="9" x2="9" y2="15"/><line x1="9" y1="9" x2="15" y2="15"/>',
    "route": '<circle cx="6" cy="19" r="3"/><path d="M9 19h8.5a3.5 3.5 0 0 0 0-7h-11a3.5 3.5 0 0 1 0-7H15"/><circle cx="18" cy="5" r="3"/>',
    "file": '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/>',
    "upload": '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/>',
}

TONES = {"teal": (TEAL, "#e3f1f2"), "coral": (CORAL, "#fdebe4"), "amber": ("#c98417", "#fdf3e2"),
         "green": (GREEN, "#e2f4ed"), "red": (RED, "#fbe7e4"), "violet": (VIOLET, "#ecebfa"), "slate": ("#4f646b", "#edf1f2")}


def icon(name, size=18, color="currentColor", stroke=2.0):
    """Line icon as an <img> with an inline svg data uri (st.html strips raw <svg>)."""
    from urllib.parse import quote
    c = "#10262e" if color == "currentColor" else color
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="{c}" '
           f'stroke-width="{stroke}" stroke-linecap="round" stroke-linejoin="round">{_ICONS.get(name, _ICONS["box"])}</svg>')
    return f'<img src="data:image/svg+xml;utf8,{quote(svg)}" width="{size}" height="{size}" style="display:inline-block;vertical-align:-3px" alt="">'


def esc(x):
    return _h.escape(str(x))


CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&family=JetBrains+Mono:wght@500;600&display=swap');
:root{--ink:#10262e;--muted:#6a7f87;--line:#e3eaec;--bg:#f2f5f6;--card:#ffffff;--teal:#0f5c69;--teal-2:#0b3f4a;--coral:#ec6a43;}
html, body, .stApp, .stApp p, .stApp li, .stApp label, .stApp input, .stApp button, .stMarkdown {font-family:'Plus Jakarta Sans',system-ui,-apple-system,sans-serif;}
.stApp{background:var(--bg);color:var(--ink);}
[data-testid="stHeader"]{background:transparent;height:0;}
[data-testid="stToolbar"]{right:12px;top:6px;}
[data-testid="stMainBlockContainer"]{padding:1.4rem 2.2rem 3rem;max-width:1440px;}
h1,h2,h3{font-family:'Plus Jakarta Sans',sans-serif;letter-spacing:-.02em;color:var(--ink);}

/* ---------- sidebar ---------- */
section[data-testid="stSidebar"]{background:linear-gradient(185deg,#0f4f5b 0%,#0b3a44 60%,#08303a 100%);border-right:0;}
section[data-testid="stSidebar"] > div{padding-top:.4rem;}
[data-testid="stSidebarNavLink"]{border-radius:12px;margin:1px 10px 1px 10px;padding:.45rem .8rem;transition:background .15s;}
[data-testid="stSidebarNavLink"] span{color:#cfe3e6 !important;font-weight:500;font-size:.88rem;}
[data-testid="stSidebarNavLink"]:hover{background:rgba(255,255,255,.07);}
[data-testid="stSidebarNavLink"][aria-current="page"]{background:#f2f5f6;margin-right:0;border-radius:14px 0 0 14px;box-shadow:-4px 0 0 0 var(--coral) inset;}
[data-testid="stSidebarNavLink"][aria-current="page"] span{color:#0b3f4a !important;font-weight:700;}
[data-testid="stNavSectionHeader"], [data-testid="stNavSectionHeader"] span{color:#7fa7ad !important;text-transform:uppercase;letter-spacing:.14em;font-size:.66rem !important;font-weight:700;}
[data-testid="stSidebarHeader"]{padding-bottom:.2rem;}
[data-testid="stLogo"]{height:2.6rem;}
section[data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"] svg{fill:#cfe3e6;color:#cfe3e6;}

/* ---------- cards: any container with key "card-..." ---------- */
div[class*="st-key-card"]{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:18px 20px 16px;
  box-shadow:0 1px 2px rgba(16,38,46,.04),0 10px 28px -20px rgba(16,38,46,.25);}
div[class*="st-key-cardwarn"]{background:#fffaf6;border-color:#f7d6c6;}
div[class*="st-key-cardteal"]{background:linear-gradient(180deg,#f4fafa,#fff);border-color:#cfe5e7;}

/* ---------- widgets ---------- */
.stButton>button,.stDownloadButton>button,[data-testid="stBaseButton-secondary"]{border-radius:11px;font-weight:600;border:1px solid var(--line);background:#fff;color:var(--ink);padding:.45rem 1rem;}
.stButton>button:hover,.stDownloadButton>button:hover{border-color:#b9cdd1;color:var(--teal);background:#f7fbfb;}
[data-testid="stBaseButton-primary"]{background:linear-gradient(135deg,#f07a52,#e45b33) !important;border:0 !important;color:#fff !important;box-shadow:0 6px 16px -8px rgba(228,91,51,.7);}
[data-testid="stBaseButton-primary"]:hover{filter:brightness(1.04);}
.stTabs [data-baseweb="tab-list"]{gap:4px;background:#e9eff0;padding:4px;border-radius:12px;width:fit-content;}
.stTabs [data-baseweb="tab"]{border-radius:9px;padding:6px 14px;height:auto;background:transparent;}
.stTabs [data-baseweb="tab"] p{font-weight:600;font-size:.86rem;}
.stTabs [aria-selected="true"]{background:#fff !important;box-shadow:0 1px 3px rgba(16,38,46,.12);}
.stTabs [data-baseweb="tab-highlight"],.stTabs [data-baseweb="tab-border"]{display:none;}
[data-testid="stDataFrame"]{border:1px solid var(--line);border-radius:12px;overflow:hidden;}
[data-testid="stExpander"] details{border-radius:14px;border:1px solid var(--line);background:#fff;}
[data-testid="stExpander"] summary p{font-weight:600;}
[data-testid="stAlert"]{border-radius:12px;}
[data-baseweb="select"]>div,[data-baseweb="input"]>div{border-radius:10px;}
[data-testid="stFileUploaderDropzone"]{border-radius:14px;background:#f7fafa;border:1.5px dashed #c5d6d9;}
[data-testid="stCaptionContainer"]{color:var(--muted);}

/* ---------- quick action tiles (page links) ---------- */
div[class*="st-key-qa-"] [data-testid="stPageLink"] a{display:flex;align-items:center;gap:.6rem;padding:18px 16px;border-radius:14px;min-height:78px;
  color:#fff;text-decoration:none;box-shadow:0 10px 22px -14px rgba(0,0,0,.45);transition:transform .15s;}
div[class*="st-key-qa-"] [data-testid="stPageLink"] a:hover{transform:translateY(-2px);}
div[class*="st-key-qa-"] [data-testid="stPageLink"] a *{color:#fff !important;font-weight:700;}
div.st-key-qa-teal a{background:linear-gradient(135deg,#167a8b,#0d4f5c);}
div.st-key-qa-coral a{background:linear-gradient(135deg,#f38a62,#e1552d);}
div.st-key-qa-amber a{background:linear-gradient(135deg,#f6bd57,#e7952a);}
div.st-key-qa-violet a{background:linear-gradient(135deg,#8578e0,#5c4bc2);}
div[class*="st-key-go-"] [data-testid="stPageLink"] a{justify-content:center;border-radius:10px;padding:.5rem;color:#fff;}
div[class*="st-key-go-"] [data-testid="stPageLink"] a *{color:#fff !important;font-weight:700;}
div.st-key-go-coral a{background:#e9653d;} div.st-key-go-teal a{background:#0f5c69;} div.st-key-go-red a{background:#d64a3a;}

/* ---------- building blocks ---------- */
.ix-top{display:flex;justify-content:space-between;align-items:flex-end;gap:16px;margin-bottom:14px;flex-wrap:wrap;}
.ix-crumb{font-size:.74rem;color:var(--muted);font-weight:600;letter-spacing:.02em;margin-bottom:2px;}
.ix-crumb b{color:var(--teal);}
.ix-title{font-size:1.7rem;font-weight:800;color:var(--ink);letter-spacing:-.03em;line-height:1.15;margin:0;}
.ix-sub{color:var(--muted);font-size:.9rem;margin-top:3px;}
.ix-chips{display:flex;gap:8px;flex-wrap:wrap;}
.ix-chip{display:inline-flex;align-items:center;gap:6px;background:#fff;border:1px solid var(--line);border-radius:999px;padding:6px 12px;font-size:.78rem;font-weight:600;color:var(--ink);}
.ix-chip .dot{width:7px;height:7px;border-radius:50%;background:#2a9d77;box-shadow:0 0 0 3px rgba(42,157,119,.18);}
.ix-mono{font-family:'JetBrains Mono',ui-monospace,monospace;font-size:.92em;}

.ix-hero{position:relative;overflow:hidden;border-radius:22px;padding:24px 26px 22px;color:#fff;margin-bottom:6px;
  background:radial-gradient(900px 260px at 105% -20%,rgba(236,106,67,.38),transparent 60%),linear-gradient(135deg,#126877 0%,#0d4b57 48%,#0a3a44 100%);
  box-shadow:0 22px 40px -28px rgba(11,63,74,.9);}
.ix-hero:after{content:"";position:absolute;inset:0;opacity:.13;pointer-events:none;
  background:url("data:image/svg+xml;utf8,%3Csvg xmlns='http://www.w3.org/2000/svg' width='260' height='60'%3E%3Cpolyline fill='none' stroke='white' stroke-width='1.6' points='0,34 60,34 74,34 84,12 96,52 108,22 118,34 260,34'/%3E%3C/svg%3E") repeat-x 0 70%;}
.ix-hero-head{display:flex;justify-content:space-between;gap:16px;flex-wrap:wrap;align-items:flex-start;position:relative;z-index:1;}
.ix-eyebrow{font-size:.72rem;letter-spacing:.16em;text-transform:uppercase;font-weight:700;color:#ffc9b4;}
.ix-hero h1{color:#fff;font-size:1.75rem;margin:.2rem 0 .1rem;font-weight:800;letter-spacing:-.03em;}
.ix-hero p{color:#cfe6e9;margin:0;font-size:.92rem;}
.ix-hero .ix-chip{background:rgba(255,255,255,.12);border-color:rgba(255,255,255,.2);color:#fff;backdrop-filter:blur(6px);}
.ix-hero-tiles{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin-top:20px;position:relative;z-index:1;}
.ix-glass{background:rgba(255,255,255,.09);border:1px solid rgba(255,255,255,.16);border-radius:14px;padding:12px 14px;}
.ix-glass .l{display:flex;gap:8px;align-items:center;font-size:.76rem;color:#cfe6e9;font-weight:600;}
.ix-glass .v{font-size:1.65rem;font-weight:800;margin-top:4px;letter-spacing:-.02em;}
.ix-glass .s{font-size:.72rem;color:#a9cfd4;}

.ix-grid{display:grid;gap:14px;margin:8px 0 4px;}
.ix-grid.c2{grid-template-columns:repeat(2,minmax(0,1fr));}.ix-grid.c3{grid-template-columns:repeat(3,minmax(0,1fr));}
.ix-grid.c4{grid-template-columns:repeat(4,minmax(0,1fr));}.ix-grid.c5{grid-template-columns:repeat(5,minmax(0,1fr));}
.ix-stat{background:#fff;border:1px solid var(--line);border-radius:16px;padding:14px 16px 12px;box-shadow:0 10px 26px -22px rgba(16,38,46,.4);}
.ix-stat-top{display:flex;justify-content:space-between;align-items:center;}
.ix-ico{width:38px;height:38px;border-radius:11px;display:inline-flex;align-items:center;justify-content:center;}
.ix-delta{font-size:.72rem;font-weight:700;border-radius:999px;padding:3px 8px;}
.ix-stat-val{font-size:1.6rem;font-weight:800;letter-spacing:-.03em;margin-top:10px;color:var(--ink);line-height:1.1;}
.ix-stat-lbl{font-size:.82rem;font-weight:600;color:var(--ink);margin-top:2px;}
.ix-stat-sub{font-size:.74rem;color:var(--muted);}
.ix-bar{height:6px;border-radius:99px;background:#edf2f3;margin-top:10px;overflow:hidden;}
.ix-bar span{display:block;height:100%;border-radius:99px;}
.ix-bar-meta{display:flex;justify-content:space-between;font-size:.7rem;color:var(--muted);margin-top:4px;}

.ix-sec{display:flex;justify-content:space-between;align-items:flex-start;gap:10px;margin-bottom:8px;}
.ix-sec h3{font-size:1.02rem;font-weight:700;margin:0;display:flex;align-items:center;gap:8px;}
.ix-sec .d{font-size:.78rem;color:var(--muted);margin-top:2px;}
.ix-badge{display:inline-flex;align-items:center;gap:5px;font-size:.7rem;font-weight:700;border-radius:999px;padding:3px 9px;white-space:nowrap;}
.ix-live{display:inline-flex;align-items:center;gap:6px;color:#2a9d77;font-size:.74rem;font-weight:700;}
.ix-live:before{content:"";width:7px;height:7px;border-radius:50%;background:#2a9d77;animation:ixp 1.6s infinite;}
@keyframes ixp{0%{box-shadow:0 0 0 0 rgba(42,157,119,.5)}70%{box-shadow:0 0 0 7px rgba(42,157,119,0)}100%{box-shadow:0 0 0 0 rgba(42,157,119,0)}}

.ix-feed{display:flex;flex-direction:column;}
.ix-feed-i{display:flex;gap:12px;padding:10px 0;border-bottom:1px dashed var(--line);}
.ix-feed-i:last-child{border-bottom:0;}
.ix-feed-i .ic{flex:0 0 32px;height:32px;border-radius:10px;display:flex;align-items:center;justify-content:center;}
.ix-feed-i .t{font-size:.84rem;color:var(--ink);line-height:1.35;}
.ix-feed-i .m{font-size:.72rem;color:var(--muted);margin-top:2px;}

.ix-zone{border:1px solid var(--line);border-radius:14px;padding:10px 12px;background:#fbfcfc;overflow:visible;}
.ix-zone-h{display:flex;justify-content:space-between;font-size:.78rem;font-weight:700;margin-bottom:8px;color:var(--ink);}
.ix-zone-h span{color:var(--muted);font-weight:600;}
.ix-tiles{display:grid;grid-template-columns:repeat(10,1fr);gap:4px;overflow:visible;}
.ix-tile{position:relative;aspect-ratio:1;cursor:pointer;}
.ix-tile-box{display:block;width:100%;height:100%;border-radius:5px;transition:transform .14s ease,box-shadow .14s ease;}
.ix-tile:hover{z-index:30;}
.ix-tile:hover .ix-tile-box{transform:scale(1.38);box-shadow:0 4px 12px rgba(16,38,46,.28),0 0 0 2px #fff;}
.ix-tile::after{content:attr(data-tip);position:absolute;bottom:calc(100% + 8px);left:50%;transform:translateX(-50%) translateY(2px);
  background:#10262e;color:#fff;font-size:11px;font-weight:600;line-height:1.25;white-space:nowrap;padding:4px 8px;border-radius:7px;
  pointer-events:none;opacity:0;transition:opacity .12s ease,transform .12s ease;box-shadow:0 8px 18px rgba(16,38,46,.24);}
.ix-tile:hover::after{opacity:1;transform:translateX(-50%) translateY(0);}
.ix-tile:nth-child(10n+1)::after,.ix-tile:nth-child(10n+2)::after{left:0;transform:translateY(2px);}
.ix-tile:nth-child(10n+1):hover::after,.ix-tile:nth-child(10n+2):hover::after{transform:translateY(0);}
.ix-tile:nth-child(10n+9)::after,.ix-tile:nth-child(10n)::after{left:auto;right:0;transform:translateY(2px);}
.ix-tile:nth-child(10n+9):hover::after,.ix-tile:nth-child(10n):hover::after{transform:translateY(0);}
.ix-legend{display:flex;gap:12px;flex-wrap:wrap;font-size:.72rem;color:var(--muted);margin-top:10px;align-items:center;}
.ix-legend i{display:inline-block;width:11px;height:11px;border-radius:3px;margin-right:4px;vertical-align:-1px;}

.ix-pend{border-radius:16px;padding:14px 16px;border:1px solid var(--line);}
.ix-pend-h{display:flex;justify-content:space-between;align-items:center;}
.ix-pend .n{min-width:30px;height:30px;padding:0 8px;border-radius:999px;color:#fff;font-weight:800;display:inline-flex;align-items:center;justify-content:center;font-size:.85rem;}
.ix-pend .tt{font-weight:700;margin-top:10px;font-size:.95rem;}
.ix-pend .dd{font-size:.78rem;color:var(--muted);margin:2px 0 4px;}

.ix-hyp{border:1px solid var(--line);border-radius:14px;padding:12px 14px;margin-bottom:8px;background:#fff;}
.ix-hyp.top{border-color:#f3c3b1;background:linear-gradient(180deg,#fff7f3,#fff);}
.ix-hyp-h{display:flex;justify-content:space-between;gap:10px;align-items:center;}
.ix-hyp-h b{font-size:.9rem;}
.ix-hyp .why{font-size:.8rem;color:var(--muted);margin:4px 0 6px;}
.ix-tags{display:flex;gap:5px;flex-wrap:wrap;}
.ix-tag{font-size:.68rem;border-radius:6px;padding:2px 7px;background:#eef3f4;color:#3c5258;font-weight:600;}
.ix-tag.ok{background:#e2f4ed;color:#1f7a5c;} .ix-tag.no{background:#fbe7e4;color:#b23a2c;} .ix-tag.chk{background:#e3f1f2;color:#0f5c69;}

.ix-task{border-radius:20px;padding:20px;background:linear-gradient(160deg,#0f5463,#0a3943);color:#fff;}
.ix-task .k{font-size:.72rem;letter-spacing:.14em;text-transform:uppercase;color:#ffc9b4;font-weight:700;}
.ix-task .big{font-size:2.1rem;font-weight:800;letter-spacing:-.03em;margin:.2rem 0;}
.ix-task .sku{font-size:1rem;font-weight:600;color:#d9eef0;}
.ix-steps{display:flex;gap:8px;margin-top:14px;flex-wrap:wrap;}
.ix-step{flex:1;min-width:120px;background:rgba(255,255,255,.09);border:1px solid rgba(255,255,255,.16);border-radius:12px;padding:10px;font-size:.78rem;color:#d9eef0;}
.ix-step b{display:block;color:#fff;font-size:.82rem;}

.ix-ring{--p:0;--c:#ec6a43;width:96px;height:96px;border-radius:50%;display:grid;place-items:center;
  background:conic-gradient(var(--c) calc(var(--p)*1%),#e6eeef 0);}
.ix-ring div{width:76px;height:76px;border-radius:50%;background:#fff;display:grid;place-items:center;text-align:center;font-weight:800;font-size:1.12rem;color:var(--ink);line-height:1.05;}
.ix-ring small{display:block;font-size:.62rem;color:var(--muted);font-weight:600;}
.ix-ring-wrap{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:10px;padding:6px 0;}

.ix-cmp{border:1px solid var(--line);border-radius:16px;padding:14px 16px;background:#fff;height:100%;}
.ix-cmp.win{border:1.5px solid #f0a389;background:linear-gradient(180deg,#fff6f2,#fff);box-shadow:0 14px 30px -24px rgba(236,106,67,.9);}
.ix-cmp .nm{font-size:.82rem;font-weight:700;color:var(--muted);display:flex;justify-content:space-between;align-items:center;}
.ix-cmp .vv{font-size:1.7rem;font-weight:800;letter-spacing:-.03em;margin:6px 0 2px;}
.ix-cmp .mm{font-size:.76rem;color:var(--muted);}
div[class*="st-key-pickcard-"]{position:relative !important;cursor:pointer;}
div[class*="st-key-pickcard-"] [data-testid="stVerticalBlock"]{position:relative !important;gap:0 !important;}
div[class*="st-key-pickcard-"] .ix-cmp{transition:border-color .15s,box-shadow .15s,transform .15s,background .15s;}
div[class*="st-key-pickcard-"]:hover .ix-cmp{border-color:var(--teal);background:#f7fbfb;box-shadow:0 14px 28px -22px rgba(15,118,110,.55);transform:translateY(-2px);}
div[class*="st-key-pickbtn-"]{position:absolute !important;inset:0 !important;z-index:10 !important;width:100% !important;height:100% !important;margin:0 !important;}
div[class*="st-key-pickbtn-"] > div,
div[class*="st-key-pickbtn-"] [data-testid="stButton"],
div[class*="st-key-pickbtn-"] button{position:absolute !important;inset:0 !important;width:100% !important;height:100% !important;min-height:100% !important;opacity:0 !important;border:0 !important;padding:0 !important;margin:0 !important;cursor:pointer !important;}
div[class*="st-key-activecard-"]{position:relative !important;}
div[class*="st-key-activecard-"] [data-testid="stVerticalBlock"]{position:relative !important;gap:0 !important;}
div[class*="st-key-reloadbtn-"]{position:absolute !important;top:11px !important;right:12px !important;z-index:10 !important;width:28px !important;height:28px !important;margin:0 !important;}
div[class*="st-key-reloadbtn-"] > div,
div[class*="st-key-reloadbtn-"] [data-testid="stButton"],
div[class*="st-key-reloadbtn-"] button{width:28px !important;height:28px !important;min-height:28px !important;padding:0 !important;border-radius:999px !important;display:flex !important;align-items:center !important;justify-content:center !important;background:rgba(255,255,255,.92) !important;border:1px solid var(--line) !important;color:var(--muted) !important;box-shadow:none !important;cursor:pointer !important;}
div[class*="st-key-reloadbtn-"] button:hover{border-color:var(--teal) !important;color:var(--teal) !important;background:#f0f9f8 !important;}
a.ix-cmp-link,a.ix-cmp-link:hover,a.ix-cmp-link:visited{text-decoration:none !important;color:inherit !important;display:block;height:100%;}
a.ix-cmp-link .ix-cmp{cursor:pointer;transition:border-color .15s,box-shadow .15s,transform .15s,background .15s;}
a.ix-cmp-link:hover .ix-cmp{border-color:var(--teal);background:#f7fbfb;box-shadow:0 14px 28px -22px rgba(15,118,110,.55);transform:translateY(-2px);}
html{scroll-behavior:smooth;}

.ix-time{border-left:2px solid #dfe8ea;margin-left:6px;padding-left:14px;}
.ix-time-i{position:relative;padding:6px 0;font-size:.82rem;}
.ix-time-i:before{content:"";position:absolute;left:-20px;top:11px;width:10px;height:10px;border-radius:50%;background:#fff;border:2px solid var(--teal);}
.ix-time-i .w{color:var(--muted);font-size:.72rem;}

.ix-side-card{margin:14px 12px 4px;padding:12px;border-radius:14px;background:rgba(255,255,255,.07);border:1px solid rgba(255,255,255,.12);}
.ix-side-card .a{display:flex;gap:10px;align-items:center;}
.ix-side-card .av{width:34px;height:34px;border-radius:10px;background:#ec6a43;color:#fff;display:grid;place-items:center;font-weight:800;}
.ix-side-card .n{color:#fff;font-weight:700;font-size:.85rem;}
.ix-side-card .r{color:#9fc2c7;font-size:.72rem;}
.ix-side-card .c{margin-top:10px;font-size:.74rem;color:#cfe3e6;display:flex;justify-content:space-between;}
@media (max-width: 900px){.ix-hero-tiles,.ix-grid.c4,.ix-grid.c5{grid-template-columns:repeat(2,minmax(0,1fr));}.ix-grid.c3{grid-template-columns:1fr;}}
</style>
"""


def setup():
    # st.html strips <style>, markdown keeps it
    st.markdown(CSS, unsafe_allow_html=True)


def card(key, tone=""):
    """A white rounded card. tone '' | 'warn' | 'teal'."""
    return st.container(key=f"card{tone}-{key}")


def html(s):
    st.html(s)


def badge(text, tone="slate"):
    fg, bg = TONES.get(tone, TONES["slate"])
    return f'<span class="ix-badge" style="color:{fg};background:{bg}">{esc(text)}</span>'


STATUS_TONE = {"OPEN": "coral", "AWAITING_INSPECTION": "amber", "AWAITING_APPROVAL": "violet", "BLOCKED": "red",
               "RESOLVED": "green", "FALSE_ALARM": "slate", "DISMISSED": "slate", "PENDING": "amber", "HELD": "violet",
               "APPLIED": "green", "REJECTED_STALE": "red", "DUPLICATE": "slate", "CONFIRMED": "green", "SUPPORTED": "teal",
               "CONTRADICTED": "red", "UNVERIFIED": "slate", "SHORT": "red", "OK": "green"}


def status(s):
    return badge(str(s).replace("_", " ").lower(), STATUS_TONE.get(str(s), "slate"))


def header(title, subtitle, crumb, w=None):
    from immunex import types as T
    chips = ""
    if w is not None:
        src = {"synthetic": "Synthetic demo warehouse", "footwear": "Footwear warehouse (semi-synthetic)"}.get(w.dataset, "Your CSV import")
        chips = (f'<div class="ix-chips"><span class="ix-chip"><span class="dot"></span>Live demo</span>'
                 f'<span class="ix-chip">{icon("database", 14, TEAL)} {esc(src)}</span>'
                 f'<span class="ix-chip">{icon("clock", 14, CORAL)} <span class="ix-mono">{esc(T.fmt_time(w.now))}</span></span></div>')
    html(f'<div class="ix-top"><div><div class="ix-crumb">IMMUNEX &nbsp;/&nbsp; {esc(crumb)} &nbsp;/&nbsp; <b>{esc(title)}</b></div>'
         f'<h1 class="ix-title">{esc(title)}</h1><div class="ix-sub">{esc(subtitle)}</div></div>{chips}</div>')


def section(title, desc=None, right="", ico=None):
    i = icon(ico, 17, TEAL) if ico else ""
    d = f'<div class="d">{esc(desc)}</div>' if desc else ""
    html(f'<div class="ix-sec"><div><h3>{i}{esc(title)}</h3>{d}</div><div>{right}</div></div>')


def stat(label, value, ico="box", tone="teal", sub="", delta=None, delta_tone=None, progress=None, meta=("", "")):
    fg, bg = TONES[tone]
    d = ""
    if delta is not None:
        dfg, dbg = TONES[delta_tone or tone]
        d = f'<span class="ix-delta" style="color:{dfg};background:{dbg}">{esc(delta)}</span>'
    bar = ""
    if progress is not None:
        p = max(0, min(100, float(progress)))
        bar = (f'<div class="ix-bar"><span style="width:{p:.0f}%;background:{fg}"></span></div>'
               f'<div class="ix-bar-meta"><span>{esc(meta[0])}</span><span>{esc(meta[1])}</span></div>')
    return (f'<div class="ix-stat"><div class="ix-stat-top"><span class="ix-ico" style="background:{bg};color:{fg}">{icon(ico, 19, fg)}</span>{d}</div>'
            f'<div class="ix-stat-val">{esc(value)}</div><div class="ix-stat-lbl">{esc(label)}</div>'
            f'<div class="ix-stat-sub">{esc(sub)}</div>{bar}</div>')


def stats(items, cols=4):
    html(f'<div class="ix-grid c{cols}">' + "".join(items) + "</div>")


def hero(eyebrow, title, text, tiles, chips=()):
    t = "".join(f'<div class="ix-glass"><div class="l">{icon(i, 15, "#ffd3c2")} {esc(l)}</div><div class="v">{esc(v)}</div><div class="s">{esc(s)}</div></div>'
                for i, l, v, s in tiles)
    c = "".join(f'<span class="ix-chip">{x}</span>' for x in chips)
    html(f'<div class="ix-hero"><div class="ix-hero-head"><div><div class="ix-eyebrow">{esc(eyebrow)}</div><h1>{esc(title)}</h1><p>{esc(text)}</p></div>'
         f'<div class="ix-chips">{c}</div></div><div class="ix-hero-tiles">{t}</div></div>')


def feed(items):
    """items: (icon, tone, text_html, meta)"""
    rows = []
    for ic, tone, text, meta in items:
        fg, bg = TONES[tone]
        rows.append(f'<div class="ix-feed-i"><div class="ic" style="background:{bg}">{icon(ic, 16, fg)}</div>'
                    f'<div><div class="t">{text}</div><div class="m">{esc(meta)}</div></div></div>')
    html('<div class="ix-feed">' + ("".join(rows) or '<div class="ix-stat-sub">Nothing yet.</div>') + "</div>")


def risk_colour(r, accessible=True):
    if not accessible:
        return "repeating-linear-gradient(45deg,#dfe6e8 0 3px,#f4f7f8 3px 6px)"
    if r >= 0.6:
        return "#d9482b"
    if r >= 0.45:
        return "#f0825a"
    if r >= 0.3:
        return "#f7b394"
    if r >= 0.2:
        return "#fde0d2"
    return "#e6eef0"


def legend_risk():
    return ('<div class="ix-legend"><span><i style="background:#e6eef0"></i>calm &lt; 0.2</span><span><i style="background:#fde0d2"></i>watch 0.2</span>'
            '<span><i style="background:#f7b394"></i>0.3</span><span><i style="background:#f0825a"></i>0.45</span>'
            '<span><i style="background:#d9482b"></i>alert &ge; 0.6</span>'
            '<span><i style="background:repeating-linear-gradient(45deg,#dfe6e8 0 3px,#f4f7f8 3px 6px)"></i>forklift only</span></div>')


def style_fig(fig, height=320, legend=True):
    fig.update_layout(height=height, margin=dict(l=8, r=8, t=8, b=8), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      font=dict(family="Plus Jakarta Sans, sans-serif", size=12, color=INK), colorway=SERIES, showlegend=legend,
                      legend=dict(orientation="h", y=1.08, x=0, bgcolor="rgba(0,0,0,0)", font=dict(size=11)),
                      hoverlabel=dict(bgcolor="#10262e", font=dict(color="#fff", family="Plus Jakarta Sans")))
    fig.update_xaxes(gridcolor="#edf2f3", zeroline=False, linecolor=LINE)
    fig.update_yaxes(gridcolor="#edf2f3", zeroline=False, linecolor=LINE)
    return fig


def sidebar(w):
    from immunex import types as T
    alerts = sum(1 for i in w.eng.incidents.open.values() if i.reason != "watchlist")
    with st.sidebar:
        html(f'<div class="ix-side-card"><div class="a"><div class="av">S</div><div><div class="n">Supervisor desk</div>'
             f'<div class="r">Team Errorists &middot; demo roles</div></div></div>'
             f'<div class="c"><span>{icon("clock", 13, "#ffc9b4")} <span class="ix-mono">{esc(T.fmt_time(w.now))}</span></span>'
             f'<span>{icon("alert", 13, "#ffc9b4")} {alerts} alerts</span></div></div>')


go = go  # re-export for pages that want it
