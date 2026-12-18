"""Amazon-style look for Streamlit, desktop and phone."""
import streamlit as st

CSS = """
:root{--navy:#131921;--navy2:#232F3E;--orange:#FF9900;--yellow:#FFD814;--yellow-b:#FCD200;--yellow-h:#F7CA00;
--line:#D5D9D9;--muted:#565959;--ok:#067D62;--err:#B12704;--link:#007185;}
html,body,.stApp{font-family:"Amazon Ember",Arial,"Helvetica Neue",sans-serif;}
#MainMenu,footer,[data-testid="stToolbar"],[data-testid="stDecoration"],[data-testid="stHeader"],[data-testid="stStatusWidget"]{display:none!important;}
.block-container{padding:0 16px 5rem!important;max-width:1500px!important;}
.main .block-container > div > [data-testid="stVerticalBlock"]{gap:.75rem;}
.page{padding:0;}
h1,h2,h3{letter-spacing:0;}
.stApp a{color:var(--link);}

/* ---- header + nav ---- */
.st-key-hdr{background:var(--navy);padding:8px 16px!important;margin:0 -16px!important;width:auto!important;max-width:none!important;align-self:stretch;align-items:center!important;gap:14px!important;}
.st-key-hdr [data-testid="stHtml"]{width:auto;}
.logo{color:#fff;font-size:1.6rem;font-weight:800;letter-spacing:-.5px;position:relative;padding-bottom:8px;white-space:nowrap;display:inline-block}
.logo b{color:var(--orange);font-weight:800}
.logo i{position:absolute;left:6px;right:4px;bottom:3px;height:8px;border-bottom:3px solid var(--orange);border-radius:0 0 40px 40px/0 0 12px 12px}
.hello{color:#fff;line-height:1.15;font-size:.88rem}.hello small{display:block;color:#ccc;font-size:.75rem}
.st-key-hdr a,.st-key-hdr a *{color:#fff!important;font-weight:700;text-decoration:none!important}
.st-key-hdr button{background:transparent!important;border:1px solid #5a6472!important;color:#fff!important;border-radius:6px!important}
.st-key-hdr button *{color:#fff!important}
.st-key-hdr [data-testid^="stBaseButton"],.st-key-hdr [data-testid^="stBaseButton"]:hover{background:transparent!important;background-image:none!important;border:1px solid #5a6472!important;color:#fff!important;box-shadow:none!important}
.st-key-hdr [data-testid^="stBaseButton"] p{color:#fff!important}
.st-key-nav{background:var(--navy2);padding:0 10px!important;margin:0 -16px 6px!important;width:auto!important;max-width:none!important;align-self:stretch;gap:2px!important;overflow-x:auto;flex-wrap:nowrap!important;scrollbar-width:none}
.st-key-nav::-webkit-scrollbar{display:none}
.st-key-nav a{color:#fff!important;padding:9px 12px!important;border-radius:3px;white-space:nowrap;text-decoration:none!important}
.st-key-nav a *{color:#fff!important}
.st-key-nav a:hover{outline:1px solid #fff}
.st-key-nav a[aria-current="page"]{border-bottom:3px solid var(--orange);border-radius:3px 3px 0 0}

/* ---- buttons / inputs ---- */
.stButton>button,.stDownloadButton>button,[data-testid="stBaseButton-secondary"],[data-testid="stPopover"]>button{border-radius:20px!important;border:1px solid var(--line)!important;background:linear-gradient(#F7FAFA,#E7EAEA)!important;color:#0F1111!important;font-weight:400;min-height:38px}
.stButton>button:hover,.stDownloadButton>button:hover{background:#E7EAEA!important;border-color:#B7BBBB!important}
button[data-testid="stBaseButton-primary"],button[data-testid="stBaseButton-primaryFormSubmit"]{background:var(--yellow)!important;border:1px solid var(--yellow-b)!important;color:#0F1111!important;border-radius:20px!important;font-weight:500}
button[data-testid="stBaseButton-primary"]:hover,button[data-testid="stBaseButton-primaryFormSubmit"]:hover{background:var(--yellow-h)!important}
button[data-testid="stBaseButton-primary"] *,button[data-testid="stBaseButton-primaryFormSubmit"] *{color:#0F1111!important}
.st-key-danger button,.danger button{color:var(--err)!important}
[data-baseweb="input"],[data-baseweb="select"]>div,[data-baseweb="base-input"]{border-radius:6px!important}
[data-baseweb="input"]:focus-within,[data-baseweb="select"]>div:focus-within{border-color:#E77600!important;box-shadow:0 0 0 3px #C8F3FA!important}

/* ---- generic cards, pills, bars ---- */
.card{background:#fff;border:1px solid var(--line);border-radius:8px;padding:14px 16px}
[data-testid="stVerticalBlockBorderWrapper"]{border-radius:8px!important;background:#fff;border-color:var(--line)!important}
.pill{display:inline-block;padding:1px 9px;border-radius:10px;font-size:.75rem;font-weight:700;background:#E3E6E6;color:#333}
.pill.ok{background:#D7F0E6;color:#0B5D3A}.pill.orange{background:#FFE3B3;color:#7A4A00}.pill.blue{background:#D9EEF7;color:#0B5167}.pill.red{background:#FDECEA;color:#8A1F0D}
.bar{height:8px;background:#E3E6E6;border-radius:6px;overflow:hidden;margin:6px 0}.bar>i{display:block;height:100%;background:var(--ok);border-radius:6px}
.muted{color:var(--muted)}
.hero{background:linear-gradient(120deg,#232F3E 0%,#37475A 100%);color:#fff;border-radius:8px;padding:22px}
.hero h1{margin:0 0 4px;color:#fff;font-size:1.7rem}.hero p{margin:0;color:#ddd}

/* ---- picture tiles ---- */
.thumb{display:inline-grid;place-items:center;border-radius:10px;overflow:hidden;background:#f3f3f3;line-height:1;flex:none;vertical-align:middle;font-family:"Segoe UI Emoji","Apple Color Emoji","Noto Color Emoji",sans-serif}
.thumb img{width:100%;height:100%;object-fit:cover;display:block}
.t-xs{width:28px;height:28px;font-size:18px;border-radius:6px}.t-sm{width:52px;height:52px;font-size:30px}.t-md{width:72px;height:72px;font-size:42px}
.t-lg{width:100%;aspect-ratio:4/3;font-size:44px;border-radius:8px 8px 0 0;display:grid}

/* ---- shop grid ---- */
.st-key-grid{display:grid!important;grid-template-columns:repeat(auto-fill,minmax(165px,1fr));gap:12px!important}
.st-key-grid>div{min-width:0}
.st-key-grid [data-testid="stVerticalBlockBorderWrapper"]{padding:0!important;overflow:hidden}
.st-key-grid [data-testid="stVerticalBlock"]{gap:.35rem}
.prod-body{padding:0 10px}.prod-body .nm{font-weight:600;line-height:1.25;min-height:2.5em;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.prod-body .sb{font-size:.75rem;color:var(--muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.prod-body .in{font-size:.72rem;font-weight:700;color:#fff;background:var(--ok);position:absolute;top:8px;left:8px;z-index:2;padding:1px 8px;border-radius:10px;box-shadow:0 1px 3px #0003}
.st-key-grid [data-testid="stVerticalBlockBorderWrapper"]{position:relative}
.st-key-grid .stButton{padding:0 10px 10px}

/* ---- cart rows ---- */
.aisle{font-weight:700;font-size:.85rem;color:var(--muted);border-bottom:1px solid var(--line);padding:6px 0;margin-top:6px}
[class*="st-key-row_"]{border-bottom:1px solid #eee;padding:8px 0!important;gap:8px!important;align-items:center!important}
.cinfo{display:flex;gap:10px;align-items:center;min-width:180px;flex:1 1 220px}
.cinfo .nm{font-weight:600;font-size:1rem;line-height:1.2}.cinfo .meta{font-size:.8rem;color:var(--muted)}
.done .nm{text-decoration:line-through;color:var(--muted)}.done .thumb{opacity:.5}
.cart-cards [data-testid="stVerticalBlockBorderWrapper"]{padding:4px}
.cc .t{font-weight:700}.cc .icons{display:flex;gap:5px;margin:8px 0;min-height:28px;align-items:center}
.st-key-again{flex-wrap:nowrap!important;overflow-x:auto;gap:12px!important;padding-bottom:6px}
.st-key-again>div{flex:none;width:112px!important;text-align:center}

/* ---- phone ---- */
@media (max-width:760px){
  .block-container{padding:0 10px 5rem!important}
  .logo{font-size:1.4rem}.hello{display:none}
  .st-key-hdr{padding:8px 10px!important;gap:8px!important;margin:0 -10px!important;width:auto!important;max-width:none!important}
  .st-key-nav{margin:0 -10px 6px!important;width:auto!important;max-width:none!important}
  .hero{padding:16px}
  .st-key-shop_dep [data-testid="stPills"],.st-key-shop_dep [role="radiogroup"],.st-key-shop_dep>div>div{flex-wrap:nowrap!important;overflow-x:auto;scrollbar-width:none}
  .st-key-shop_dep button{flex:0 0 auto;white-space:nowrap}
  .st-key-grid{grid-template-columns:repeat(2,minmax(0,1fr));gap:10px!important}
  .stButton>button{min-height:44px}
  .cinfo{min-width:0;flex:1 1 100%}
}
"""


def inject():
    st.html(f"<style>{CSS}</style>")
