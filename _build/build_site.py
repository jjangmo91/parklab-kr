"""ParkLab DR site builder: posts (Noticias) and tools (Herramientas).

Usage (from this folder):  python build_site.py
  - reads posts/*.json (Noticias), guides/*.json (Guías) and tools/*.json
  - writes share cards (img/news, img/tools), one static page per post and tool
    (Spanish at /noticias/<slug>/ or /guias/<slug>/, Korean under /ko/), the news,
    guides and tools lists inside index.html, and sitemap.xml
Requires Pillow and the Noto Sans CJK fonts (path below).

Share cards that already exist are kept as they are; run
  python build_site.py --cards
to draw them again (after changing a title, tag or cover).

Noticias are dated news (events, releases, press). Guías are how-to articles that
stay useful over time. Both use the same fields.

Body syntax of a post or guide (each item of "body" is one string):
  "text"                a paragraph (http/https addresses become links)
  "- text"              a list item (consecutive items form one list)
  "## text"             a section heading
  "![caption](file)"    a figure; the file is read from src/<slug>/
  "| a | b |"           a table row (consecutive rows form one table; the first is the header)
  "``` code"            a code block (use \n for line breaks)
"""
import json, os, glob, html, re, sys, datetime, shutil
from urllib.parse import quote
from PIL import Image, ImageDraw, ImageFont, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
# the site root is the parent folder when _build lives inside the repository,
# or the sibling folder "parklab-dr" in the older layout
SITE = os.path.abspath(os.path.join(HERE, ".."))
if not os.path.exists(os.path.join(SITE, "index.html")):
    SITE = os.path.abspath(os.path.join(HERE, "..", "parklab-dr"))
BASE = "https://parklabdr.org"
FONT_DIR = os.environ.get("PARKLAB_FONTS", "/usr/share/fonts/opentype/noto")
F_BOLD = os.path.join(FONT_DIR, "NotoSansCJK-Bold.ttc")
F_BLACK = os.path.join(FONT_DIR, "NotoSansCJK-Black.ttc")
F_REG = os.path.join(FONT_DIR, "NotoSansCJK-Regular.ttc")
KR = 1  # index of the KR face inside the .ttc files
ICONS = json.load(open(os.path.join(HERE, "icons.json")))  # brand paths from Simple Icons (CC0)
LINK_ICON = "M10.6 13.4a1 1 0 0 1 0-1.4l3.8-3.8a3 3 0 0 1 4.2 4.2l-2.1 2.1a1 1 0 1 1-1.4-1.4l2.1-2.1a1 1 0 0 0-1.4-1.4L12 13.4a1 1 0 0 1-1.4 0zm2.8-2.8a1 1 0 0 1 0 1.4l-3.8 3.8a3 3 0 0 1-4.2-4.2l2.1-2.1a1 1 0 1 1 1.4 1.4l-2.1 2.1a1 1 0 0 0 1.4 1.4l3.8-3.8a1 1 0 0 1 1.4 0z"
def svg(path): return '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="%s"/></svg>' % path
TEAL, LIME, INK = (15, 76, 70), (140, 198, 63), (16, 48, 42)
MES = ["ene.", "feb.", "mar.", "abr.", "may.", "jun.", "jul.", "ago.", "sep.", "oct.", "nov.", "dic."]
LABEL = {"es": {"news": "Noticias", "guides": "Guías", "back_g": "Todas las guías", "tools": "Herramientas", "home": "Inicio", "talleres": "Talleres", "materiales": "Materiales",
                "share": "Compartir", "copy": "Copiar enlace", "copied": "Enlace copiado", "ig": "Imagen para Instagram",
                "links": "Enlaces", "back": "Todas las noticias", "other": "한국어", "cite": "Cómo citar", "steps": "Qué puede hacer"},
         "ko": {"news": "소식", "guides": "안내서", "back_g": "안내서 전체 보기", "tools": "도구", "home": "홈", "talleres": "워크숍", "materiales": "교육자료",
                "share": "공유하기", "copy": "링크 복사", "copied": "링크를 복사했습니다", "ig": "인스타그램용 이미지",
                "links": "관련 링크", "back": "소식 전체 보기", "other": "Español", "cite": "인용 방법", "steps": "할 수 있는 일"}}

def esc(s): return html.escape(str(s), quote=True)
def fdate(iso, lang):
    y, m, d = iso.split("-")
    return f"{int(d)} {MES[int(m)-1]} {y}" if lang == "es" else f"{y}. {int(m)}. {int(d)}."

# ---------------------------------------------------------------- share cards
def font(path, size): return ImageFont.truetype(path, size, index=KR)
def wrap(draw, text, fnt, width):
    words, lines, cur = text.split(" "), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if draw.textlength(t, font=fnt) <= width: cur = t
        else:
            if cur: lines.append(cur)
            cur = w
            while draw.textlength(cur, font=fnt) > width:  # long Korean runs: split by characters
                for i in range(len(cur), 0, -1):
                    if draw.textlength(cur[:i], font=fnt) <= width:
                        lines.append(cur[:i]); cur = cur[i:]; break
    if cur: lines.append(cur)
    return lines

def card(src, title, tag, out, size):
    W, H = size
    img = Image.open(os.path.join(HERE, src)).convert("RGB")
    s = max(W / img.width, H / img.height)
    img = img.resize((round(img.width * s), round(img.height * s)), Image.LANCZOS)
    x0, y0 = (img.width - W) // 2, (img.height - H) // 2
    img = img.crop((x0, y0, x0 + W, y0 + H)).convert("RGBA")
    # darken the lower part so the title reads well on any picture
    grad = Image.new("L", (1, H))
    for y in range(H):
        k = max(0.0, (y / H - 0.25) / 0.75)
        grad.putpixel((0, y), int(235 * min(1, k ** 0.9)))
    shade = Image.new("RGBA", (W, H), (9, 40, 36, 0)); shade.putalpha(grad.resize((W, H)))
    img.alpha_composite(shade)
    d = ImageDraw.Draw(img)
    pad = round(W * 0.06)
    fs = round(H * (0.085 if W > H else 0.072))
    ft = font(F_BLACK, fs)
    lines = wrap(d, title, ft, W - 2 * pad)[:3]
    lh = round(fs * 1.22)
    y = H - pad - lh * len(lines)
    ftag = font(F_BOLD, round(fs * 0.42))
    tw = d.textlength(tag, font=ftag); th = round(fs * 0.42 * 1.9)
    d.rounded_rectangle([pad, y - th - 18, pad + tw + 36, y - 18], radius=th // 2, fill=LIME)
    d.text((pad + 18, y - th - 18 + th * 0.17), tag, font=ftag, fill=INK)
    for i, ln in enumerate(lines):
        d.text((pad, y + i * lh), ln, font=ft, fill=(255, 255, 255))
    # brand: sticker + site address
    st = Image.open(os.path.join(SITE, "img/lg/sticker.png")).convert("RGBA")
    sz = round(H * 0.15); st = st.resize((sz, sz), Image.LANCZOS)
    plate = Image.new("RGBA", (sz + 16, sz + 16), (0, 0, 0, 0))
    ImageDraw.Draw(plate).ellipse([0, 0, sz + 15, sz + 15], fill=(255, 255, 255, 235))
    img.alpha_composite(plate, (pad - 8, pad - 8)); img.alpha_composite(st, (pad, pad))
    fu = font(F_BOLD, round(fs * 0.4)); u = "parklabdr.org"
    uw = d.textlength(u, font=fu)
    d.rounded_rectangle([W - pad - uw - 28, pad, W - pad, pad + round(fs * 0.4 * 2)], radius=round(fs * 0.4), fill=(255, 255, 255, 235))
    d.text((W - pad - uw - 14, pad + round(fs * 0.4 * 0.35)), u, font=fu, fill=TEAL)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    img.convert("RGB").save(out, quality=88, optimize=True)

# ---------------------------------------------------------------- page template
CSS = """
:root{--bg:#fff;--soft:#F1F7F2;--surface:#fff;--ink:#12302B;--muted:#55685F;--line:#DCE7E1;--teal:#0F4C46;--sea:#14A098;--lime:#8CC63F;--limeSoft:#EAF5DA;--mint:#E6F3F0;--coral:#E05A3A;--r:12px;
--f:"Noto Sans","Noto Sans KR",system-ui,sans-serif}
@media (prefers-color-scheme: dark){:root{--bg:#0B1715;--soft:#10201D;--surface:#132623;--ink:#E5F0EC;--muted:#9FB3AC;--line:#22392F;--teal:#7FD6C8;--sea:#3CC6B8;--lime:#A6D65E;--limeSoft:#1E3220;--mint:#12302B;color-scheme:dark}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font-family:var(--f);font-size:17px;line-height:1.7}
html[lang=ko] body{word-break:keep-all}
.wrap{max-width:820px;margin:0 auto;padding:0 max(16px,env(safe-area-inset-left,0px))}
a{color:var(--sea)}a:focus-visible,button:focus-visible{outline:3px solid var(--coral);outline-offset:2px;border-radius:8px}
header{position:sticky;top:0;z-index:5;background:color-mix(in srgb,var(--surface) 92%,transparent);backdrop-filter:blur(10px);border-bottom:1px solid var(--line)}
.bar{display:flex;align-items:center;gap:10px;padding-block:8px}
.brand{display:flex;align-items:center;gap:8px;text-decoration:none;color:var(--ink)}.brand img{width:38px;height:38px}
.brand b{font-weight:800;font-size:1.05rem;line-height:1}.brand small{display:block;font-size:.68rem;color:var(--muted);font-weight:600}
.flags{display:inline-flex;gap:4px;align-items:center}.flags img{width:24px;height:16px;border-radius:3px;box-shadow:0 0 0 1px rgba(0,0,0,.12);object-fit:cover}
.lang{margin-left:auto;display:flex;border:1px solid var(--line);border-radius:999px;overflow:hidden;flex:none}
.lang a{font:700 .8rem var(--f);background:transparent;color:var(--muted);padding:8px 14px;min-height:44px;min-width:44px;display:inline-flex;align-items:center;justify-content:center;text-decoration:none}
.lang a[aria-current="true"]{background:var(--teal);color:var(--bg)}
header .wrap{max-width:1120px}
@media (max-width:420px){.brand small{display:none}.flags img{width:20px;height:14px}}
nav ul{display:flex;gap:4px;list-style:none;margin:0;padding-block:0 8px;overflow-x:auto;white-space:nowrap;scrollbar-width:none}
nav a{display:flex;align-items:center;min-height:44px;padding:6px 16px;border-radius:999px;text-decoration:none;color:var(--ink);font-size:.92rem;font-weight:600}
nav a.on{background:var(--lime);color:#10302A}
.cover{display:block;width:100%;aspect-ratio:1200/630;object-fit:cover;border-radius:var(--r);margin:24px 0 8px;border:1px solid var(--line)}
.meta{display:flex;flex-wrap:wrap;gap:8px 12px;align-items:center;margin-top:20px}
.tag{font-size:.78rem;font-weight:800;background:var(--lime);color:#10302A;padding:2px 12px;border-radius:999px}
time{font-size:.85rem;color:var(--sea);font-weight:700}
h1{font-size:clamp(1.8rem,6vw,2.6rem);line-height:1.2;margin:10px 0 8px;letter-spacing:-.01em}
.lead{font-size:1.1rem;color:var(--muted);margin:0 0 8px}
article p{margin:0 0 14px}article ul{margin:0 0 14px;padding-left:1.2em}article li{margin:4px 0}
h2{font-size:1.15rem;margin:28px 0 10px;color:var(--teal)}
.links{list-style:none;padding:0;margin:0;display:grid;gap:8px}
.links a{display:flex;justify-content:space-between;gap:10px;align-items:center;background:var(--surface);border:1px solid var(--line);border-radius:var(--r);padding:12px 16px;text-decoration:none;color:var(--teal);font-weight:700}
.links a::after{content:"\\2197";color:var(--sea)}
.links a:hover{border-color:var(--lime);outline:1px solid var(--lime)}
.share{display:flex;flex-wrap:wrap;gap:10px}
.share a,.share button{display:inline-grid;place-items:center;width:48px;height:48px;border-radius:50%;border:0;padding:0;cursor:pointer;color:#fff;text-decoration:none}
.share svg{width:22px;height:22px;fill:currentColor}
.share .fb{background:#0866FF}.share .wa{background:#25D366}.share .x{background:#000}.share .li{background:#0A66C2}
.share .ig{background:radial-gradient(circle at 30% 107%,#fdf497 0%,#fd5949 45%,#d6249f 60%,#285AEB 90%)}
.share .cp{background:var(--soft);color:var(--teal);border:1px solid var(--line)}
.share a:hover,.share button:hover{transform:translateY(-2px)}
#ok{font-size:.85rem;color:var(--sea);min-height:1.4em;margin-top:6px}
.steps{list-style:none;padding:0;margin:0;display:grid;gap:8px;counter-reset:s}
.steps li{display:grid;grid-template-columns:36px 1fr;gap:12px;align-items:center;background:var(--surface);border:1px solid var(--line);border-radius:var(--r);padding:10px 12px}
.steps li::before{counter-increment:s;content:counter(s);width:36px;height:36px;border-radius:50%;background:var(--lime);color:#10302A;display:grid;place-items:center;font-weight:800}
.cite{font-size:.88rem;background:var(--soft);border-radius:var(--r);padding:12px 14px;overflow-wrap:anywhere}
.back{display:inline-block;margin:28px 0 8px;font-weight:700}
footer{margin-top:40px;border-top:1px solid var(--line);padding:24px 0;color:var(--muted);font-size:.85rem}
"""

# added to a page only when its body uses figures, tables or code blocks
RICH_CSS = """
.fig{margin:18px 0}.fig img{display:block;width:100%;height:auto;border:1px solid var(--line);border-radius:var(--r);background:#fff}
.fig figcaption{font-size:.85rem;color:var(--muted);margin-top:6px;text-align:center}
pre{background:var(--soft);border:1px solid var(--line);border-radius:var(--r);padding:12px 14px;overflow-x:auto;font-size:.88rem;line-height:1.5;margin:0 0 14px}
pre code{font-family:ui-monospace,SFMono-Regular,Consolas,monospace;white-space:pre}
.tbl{overflow-x:auto;margin:0 0 14px}table{border-collapse:collapse;width:100%;font-size:.92rem}
th,td{border:1px solid var(--line);padding:8px 10px;text-align:left;vertical-align:top}th{background:var(--soft)}
article p{overflow-wrap:anywhere}
"""

def page(lang, kind, slug, title, desc, img_rel, body_html, alt_url, url, date=None, tag=None, css=""):
    L = LABEL[lang]
    pre = "../../" if lang == "es" else "../../../"
    on = {"news": "noticias", "guide": "guias"}.get(kind, "herramientas")
    navs = [("inicio", L["home"]), ("talleres", L["talleres"]), ("materiales", L["materiales"]), ("guias", L["guides"]), ("noticias", L["news"])]
    q = "?es" if lang == "es" else "?ko"
    on_attr = ' class="on"'
    nav = "".join('<li><a href="%sindex.html%s#%s"%s>%s</a></li>' % (pre, q, k, on_attr if k == on else "", esc(v)) for k, v in navs)
    og_img = f"{BASE}/{img_rel}"
    loc = "es_DO" if lang == "es" else "ko_KR"
    u = quote(url, safe=""); t = quote(title, safe=""); wt = quote(title + " " + url, safe="")
    meta = (f'<div class="meta"><span class="tag">{esc(tag)}</span><time datetime="{date}">{esc(fdate(date, lang))}</time></div>' if date else "")
    return f"""<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{esc(title)} | ParkLab República Dominicana</title>
<link rel="icon" type="image/png" href="{pre}img/lg/sticker.png">
<link rel="canonical" href="{url}">
<link rel="alternate" hreflang="{'ko' if lang=='es' else 'es'}" href="{alt_url}">
<meta name="description" content="{esc(desc)}">
<meta property="og:type" content="article">
<meta property="og:site_name" content="ParkLab República Dominicana">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{og_img}">
<meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{esc(title)}">
<meta property="og:locale" content="{loc}">
{f'<meta property="article:published_time" content="{date}">' if date else ''}
<meta name="twitter:card" content="summary_large_image">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Noto+Sans:wght@400;600;700;800&family=Noto+Sans+KR:wght@400;600;700;800&display=swap">
<style>{CSS}{css}</style></head><body>
<header><div class="wrap bar"><a class="brand" href="{pre}index.html{q}"><img src="{pre}img/lg/sticker.png" alt=""><span><b>ParkLab</b><small>República Dominicana</small></span></a>
<span class="flags" aria-label="República Dominicana y Corea"><img src="{pre}img/lg/flag_do.png" alt="Bandera de la República Dominicana"><img src="{pre}img/lg/flag_kr.png" alt="Bandera de Corea"></span>
<div class="lang" role="group" aria-label="Idioma / 언어"><a href="{'index.html' if lang=='es' else '../index.html'}" hreflang="es" lang="es" data-set="es"{' aria-current="true"' if lang=='es' else ''}>ES</a><a href="{'ko/index.html' if lang=='es' else 'index.html'}" hreflang="ko" lang="ko" data-set="ko"{' aria-current="true"' if lang=='ko' else ''}>KO</a></div></div>
<nav aria-label="Menú"><ul class="wrap">{nav}</ul></nav></header>
<main class="wrap"><article>{meta}<h1>{esc(title)}</h1><p class="lead">{esc(desc)}</p>
<img class="cover" src="{pre}{img_rel}" alt="">
{body_html}
<h2>{esc(L['share'])}</h2>
<div class="share">
<a class="fb" target="_blank" rel="noopener" href="https://www.facebook.com/sharer/sharer.php?u={u}" aria-label="Facebook" title="Facebook">{svg(ICONS['facebook'])}</a>
<a class="wa" target="_blank" rel="noopener" href="https://api.whatsapp.com/send?text={wt}" aria-label="WhatsApp" title="WhatsApp">{svg(ICONS['whatsapp'])}</a>
<a class="x" target="_blank" rel="noopener" href="https://twitter.com/intent/tweet?url={u}&amp;text={t}" aria-label="X" title="X">{svg(ICONS['x'])}</a>
<a class="li" target="_blank" rel="noopener" href="https://www.linkedin.com/sharing/share-offsite/?url={u}" aria-label="LinkedIn" title="LinkedIn">{svg(ICONS['linkedin'])}</a>
<button type="button" class="cp" id="copy" data-url="{url}" aria-label="{esc(L['copy'])}" title="{esc(L['copy'])}">{svg(LINK_ICON)}</button>
</div><p id="ok" aria-live="polite"></p>
{f'<a class="back" href="{pre}index.html{q}#{on}">&larr; {esc(L["back"] if kind=="news" else L["back_g"])}</a>' if kind in ('news', 'guide') else ''}
</article></main>
<footer><div class="wrap">© 2026 ParkLab República Dominicana</div></footer>
<script>try{{localStorage.setItem('parklab-lang','{lang}')}}catch(e){{}}</script>
<script>document.getElementById('copy').addEventListener('click',function(e){{var u=e.target.dataset.url;(navigator.clipboard?navigator.clipboard.writeText(u):Promise.reject()).then(function(){{document.getElementById('ok').textContent={json.dumps(L['copied'])}}},function(){{prompt('URL',u)}})}});</script>
</body></html>
"""

URL_RE = re.compile(r"(https?://[^\s<>()]+[^\s<>().,;:])")
def inline(text):
    """escape text and turn web addresses into links"""
    return "".join(f'<a href="{esc(t)}" target="_blank" rel="noopener">{esc(t)}</a>' if k % 2 else esc(t)
                   for k, t in enumerate(URL_RE.split(text)))

def body_html(paras, img_base=""):
    """returns (html, rich); rich is True when figures, tables or code blocks are used"""
    out, ul, rows, rich = [], [], [], False
    def flush():
        nonlocal ul, rows
        if ul: out.append("<ul>" + "".join(ul) + "</ul>"); ul = []
        if rows:
            head, *rest = rows
            out.append('<div class="tbl"><table><thead><tr>' + "".join(f"<th>{inline(c)}</th>" for c in head) + "</tr></thead><tbody>" +
                       "".join("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>" for r in rest) + "</tbody></table></div>")
            rows = []
    for p in paras:
        if p.startswith("- "):
            if rows: flush()
            ul.append(f"<li>{inline(p[2:])}</li>"); continue
        if p.startswith("|"):
            if ul: flush()
            rows.append([c.strip() for c in p.strip().strip("|").split("|")]); rich = True; continue
        flush()
        m = re.fullmatch(r"!\[(.*)\]\((.+)\)", p)
        if m:
            cap, src = m.group(1), img_base + m.group(2)
            out.append(f'<figure class="fig"><a href="{esc(src)}"><img src="{esc(src)}" alt="{esc(cap)}" loading="lazy"></a>'
                       f"<figcaption>{inline(cap)}</figcaption></figure>"); rich = True
        elif p.startswith("## "): out.append(f"<h2>{esc(p[3:])}</h2>")
        elif p.startswith("``` "): out.append(f"<pre><code>{esc(p[4:])}</code></pre>"); rich = True
        else: out.append(f"<p>{inline(p)}</p>")
    flush()
    return "\n".join(out), rich

def links_html(links, lang):
    if not links: return ""
    return f"<h2>{esc(LABEL[lang]['links'])}</h2><ul class=\"links\">" + "".join(
        f'<li><a href="{esc(l["url"])}" target="_blank" rel="noopener">{esc(l[lang])}</a></li>' for l in links) + "</ul>"

def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "w", encoding="utf-8").write(text)

REDRAW = "--cards" in sys.argv  # draw the share cards again even if they exist

def build():
    posts = sorted((json.load(open(f, encoding="utf-8")) for f in glob.glob(os.path.join(HERE, "posts", "*.json"))),
                   key=lambda p: p["date"], reverse=True)
    tools = [json.load(open(f, encoding="utf-8")) for f in sorted(glob.glob(os.path.join(HERE, "tools", "*.json")))]
    guides = sorted((json.load(open(f, encoding="utf-8")) for f in glob.glob(os.path.join(HERE, "guides", "*.json"))),
                    key=lambda p: p["date"], reverse=True)
    news_list, guide_list, tool_list, urls = [], [], [], []
    for kind, items, sec, lst in (("news", posts, "noticias", news_list), ("guide", guides, "guias", guide_list)):
        img_dir = "img/news" if kind == "news" else "img/guias"
        for p in items:
            s = p["slug"]
            figs = os.path.join(HERE, "src", s)  # figures used inside the body
            if os.path.isdir(figs):
                os.makedirs(os.path.join(SITE, img_dir, s), exist_ok=True)
                for f in sorted(os.listdir(figs)): shutil.copyfile(os.path.join(figs, f), os.path.join(SITE, img_dir, s, f))
            for lang in ("es", "ko"):
                c = p[lang]
                for ck, size in (("og", (1200, 630)), ("ig", (1080, 1080))):
                    out = os.path.join(SITE, f"{img_dir}/{s}-{ck}-{lang}.jpg")
                    if REDRAW or not os.path.exists(out): card(p["cover"], c["t"], p["tag"], out, size)
                url = f"{BASE}/{sec}/{s}/" + ("" if lang == "es" else "ko/")
                alt = f"{BASE}/{sec}/{s}/" + ("ko/" if lang == "es" else "")
                pre = "../../" if lang == "es" else "../../../"
                body, rich = body_html(c["body"], f"{pre}{img_dir}/{s}/")
                html_ = page(lang, kind, s, c["t"], c["s"], f"{img_dir}/{s}-og-{lang}.jpg",
                             body + links_html(p.get("links"), lang), alt, url, p["date"], p["tag"], RICH_CSS if rich else "")
                write(os.path.join(SITE, sec, s, *([] if lang == "es" else ["ko"]), "index.html"), html_)
                urls.append((url, p["date"]))
            lst.append({"slug": s, "date": p["date"], "tag": p["tag"], "img": f"{img_dir}/{s}-og-es.jpg", "imgKo": f"{img_dir}/{s}-og-ko.jpg",
                        "es": {"t": p["es"]["t"], "s": p["es"]["s"]}, "ko": {"t": p["ko"]["t"], "s": p["ko"]["s"]}})
    for t in tools:
        s = t["slug"]
        for src in ("cover", "logo"):
            if t.get(src):
                ext = os.path.splitext(t[src])[1]
                im = Image.open(os.path.join(HERE, t[src]))
                if src == "cover": im = im.convert("RGB"); im.thumbnail((1600, 1600))
                else: im.thumbnail((256, 256))
                os.makedirs(os.path.join(SITE, "img/tools"), exist_ok=True)
                im.save(os.path.join(SITE, f"img/tools/{s}-{src}{ext}"))
        for lang in ("es", "ko"):
            c = t[lang]
            for kind, size in (("og", (1200, 630)), ("ig", (1080, 1080))):
                out = os.path.join(SITE, f"img/tools/{s}-{kind}-{lang}.jpg")
                if REDRAW or not os.path.exists(out): card(t["cover"], c["t"], LABEL[lang]["tools"], out, size)
            url = f"{BASE}/herramientas/{s}/" + ("" if lang == "es" else "ko/")
            alt = f"{BASE}/herramientas/{s}/" + ("ko/" if lang == "es" else "")
            body = (f"<p>{esc(c['who'])}</p><h2>{esc(LABEL[lang]['steps'])}</h2><ol class=\"steps\">" +
                    "".join(f"<li>{esc(x)}</li>" for x in c["steps"]) + "</ol>" + links_html(t["links"], lang) +
                    f"<p class=\"lead\" style=\"margin-top:10px;font-size:.92rem\">{esc(c['note'])}</p>" +
                    (f"<h2>{esc(LABEL[lang]['cite'])}</h2><p class=\"cite\">{esc(t['cite'])}</p>" if t.get("cite") else ""))
            write(os.path.join(SITE, "herramientas", s, *([] if lang == "es" else ["ko"]), "index.html"),
                  page(lang, "tool", s, c["t"], c["s"], f"img/tools/{s}-og-{lang}.jpg", body, alt, url))
            urls.append((url, None))
        tool_list.append({"slug": s, "name": t["name"], "img": f"img/tools/{s}-cover.jpg", "logo": f"img/tools/{s}-logo.png",
                          "es": {k: t["es"][k] for k in ("t", "s", "who", "steps", "note")},
                          "ko": {k: t["ko"][k] for k in ("t", "s", "who", "steps", "note")},
                          "links": t["links"], "cite": t.get("cite", "")})
    # embed lists into index.html between markers
    idx = os.path.join(SITE, "index.html")
    s = open(idx, encoding="utf-8").read()
    block = ('<script id="site-posts" type="application/json">\n' +
             json.dumps({"tools": tool_list, "news": news_list, "guides": guide_list}, ensure_ascii=False, indent=1) + "\n</script>")
    s, n = re.subn(r"<!-- POSTS:BEGIN.*?POSTS:END -->",
                   "<!-- POSTS:BEGIN (generated by _build/build_site.py, do not edit by hand) -->\n" + block + "\n<!-- POSTS:END -->",
                   s, flags=re.S)
    if n != 1: sys.exit("index.html has no POSTS:BEGIN/END markers")
    open(idx, "w", encoding="utf-8").write(s)
    today = datetime.date.today().isoformat()
    sm = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
          f"  <url><loc>{BASE}/</loc><lastmod>{today}</lastmod></url>"]
    sm += [f"  <url><loc>{u}</loc>{f'<lastmod>{d}</lastmod>' if d else ''}</url>" for u, d in urls]
    sm.append("</urlset>")
    write(os.path.join(SITE, "sitemap.xml"), "\n".join(sm) + "\n")
    print(f"built {len(posts)} posts, {len(guides)} guides, {len(tools)} tools")

if __name__ == "__main__":
    build()
