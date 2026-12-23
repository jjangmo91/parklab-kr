"""ParkLab site builder: the engine shared by every ParkLab chapter site.

Usage (from this folder):  python build_site.py [--cards] [--og]

Reads   ../chapter.json           chapter settings (name, address, languages)
        ../content/site.json      home page content (texts in every language, photo paths)
        ../content/posts/*.json   news, one file each
        ../content/guides/*.json  guides, one file each
        ../content/tools/*.json   tools, one file each
        ui.json                   shared labels (menus, buttons, date formats)
        template.html             the page shell (design and behaviour, no chapter content)
Writes  ../index.html, one static page per post/guide/tool and language, share cards,
        ../sitemap.xml, ../robots.txt, ../CNAME (only when chapter.json says "cname": true)

Languages come from chapter.json "langs"; the first one is the default language.
Pages of the default language live at /<section>/<slug>/, the others at /<section>/<slug>/<lang>/.
A post may leave a language out: that language then shows the default-language text in lists
and gets no page of its own.

Share cards that already exist are kept; --cards draws them again (after changing a title,
tag or cover). --og draws img/og.jpg (the preview picture of the home page) again.

Body syntax of a post or guide (each item of "body" is one string):
  "text"                a paragraph (http/https addresses become links)
  "- text"              a list item (consecutive items form one list)
  "## text"             a section heading
  "![caption](file)"    a figure; the file is read from content/src/<slug>/
  "| a | b |"           a table row (consecutive rows form one table; the first is the header)
  "``` code"            a code block (use \\n for line breaks)

Requires Python 3.9+, Pillow and the Noto Sans CJK fonts (PARKLAB_FONTS = folder of the fonts).
"""
import json, os, glob, html, re, sys, datetime, shutil, math
from urllib.parse import quote
from PIL import Image, ImageDraw, ImageFont, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.abspath(os.path.join(HERE, ".."))
CONTENT = os.path.join(SITE, "content")

def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)

CH = load(os.path.join(SITE, "chapter.json"))
S = load(os.path.join(CONTENT, "site.json"))
LANGS = CH["langs"]; DEF = LANGS[0]
BASE = CH["base_url"].rstrip("/")
SEC = CH["sections"]
UI = {k: v for k, v in {**load(os.path.join(HERE, "ui.json")), **S.get("ui", {})}.items() if k != "_"}
TEXT = {**UI, "country": CH["country"], "name": CH["name"], **S.get("text", {})}
ICONS = load(os.path.join(HERE, "icons.json"))  # brand paths from Simple Icons (CC0)
LINK_ICON = "M10.6 13.4a1 1 0 0 1 0-1.4l3.8-3.8a3 3 0 0 1 4.2 4.2l-2.1 2.1a1 1 0 1 1-1.4-1.4l2.1-2.1a1 1 0 0 0-1.4-1.4L12 13.4a1 1 0 0 1-1.4 0zm2.8-2.8a1 1 0 0 1 0 1.4l-3.8 3.8a3 3 0 0 1-4.2-4.2l2.1-2.1a1 1 0 1 1 1.4 1.4l-2.1 2.1a1 1 0 0 0 1.4 1.4l3.8-3.8a1 1 0 0 1 1.4 0z"
# three joined dots: the button that opens the phone's own share sheet (KakaoTalk, Instagram and the rest)
SHARE_ICON = "M18 15.2a3 3 0 0 0-2.2 1l-6.9-3.5a3 3 0 0 0 0-1.4l6.9-3.5a3 3 0 1 0-.8-1.8L8.1 9.5a3 3 0 1 0 0 5l6.9 3.5a3 3 0 1 0 3-2.8z"
FONT_DIR = os.environ.get("PARKLAB_FONTS", "/usr/share/fonts/opentype/noto")
F_BOLD = os.path.join(FONT_DIR, "NotoSansCJK-Bold.ttc")
F_BLACK = os.path.join(FONT_DIR, "NotoSansCJK-Black.ttc")
F_REG = os.path.join(FONT_DIR, "NotoSansCJK-Regular.ttc")
KR = 1  # index of the KR face inside the .ttc files
TEAL, LIME, INK = (15, 76, 70), (140, 198, 63), (16, 48, 42)
REDRAW = "--cards" in sys.argv  # draw the share cards again even if they exist
WARN = []

def svg(path): return '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="%s"/></svg>' % path
def esc(s): return html.escape(str(s), quote=True)

# ---------------------------------------------------------------- languages
def pick(o, lang):
    """the text of one language; a missing language falls back to the default language"""
    if not isinstance(o, dict): return o
    for l in (lang, DEF, "en"):
        if o.get(l) is not None: return o[l]
    return next((v for k, v in o.items() if k != "todo"), "")

def L(key, lang): return pick(UI[key], lang)
def fmt(s, **v): return re.sub(r"\{(\w+)\}", lambda m: str(v.get(m.group(1), "")), s)

def fdate(iso, lang):
    p = iso.split("-"); y, m, d = p[0], int(p[1]), (int(p[2]) if len(p) > 2 else 0)
    months = UI["months"].get(lang) or []
    return fmt(L("date" if d else "date_ym", lang), y=y, m=m, d=d, mon=months[m - 1] if months else m)

def spans(o):
    """one <span lang> per language; only the current language is visible"""
    return "".join(f'<span lang="{l}">{pick(o, l)}</span>' for l in LANGS)

def rel_lang(cur, tgt):
    """relative address from the page of one language to the same page in another"""
    if cur == tgt: return "index.html"
    if cur == DEF: return f"{tgt}/index.html"
    return "../index.html" if tgt == DEF else f"../{tgt}/index.html"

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

def cover(img, W, H, by=0.5):
    """fill W x H, cutting what does not fit; by < 0.5 keeps more of the top (faces)"""
    s = max(W / img.width, H / img.height)
    img = img.resize((round(img.width * s), round(img.height * s)), Image.LANCZOS)
    x0, y0 = (img.width - W) // 2, round((img.height - H) * by)
    return img.crop((x0, y0, x0 + W, y0 + H))

def logo_plate(size, alpha=240):
    """the chapter logo on a white round plate"""
    k = 4; plate = Image.new("RGBA", (size * k, size * k), (0, 0, 0, 0))
    ImageDraw.Draw(plate).ellipse([0, 0, size * k - 1, size * k - 1], fill=(255, 255, 255, alpha))
    plate = plate.resize((size, size), Image.LANCZOS)  # drawn large and scaled down for a smooth edge
    st = Image.open(os.path.join(SITE, CH["logo"])).convert("RGBA")
    f = size * 0.86 / max(st.size); st = st.resize((round(st.width * f), round(st.height * f)), Image.LANCZOS)
    plate.alpha_composite(st, ((size - st.width) // 2, (size - st.height) // 2))
    return plate

def card(src, title, tag, out, size):
    """share card of a post, guide or tool; without a cover photo (src empty) it is drawn on the brand colour"""
    W, H = size
    if src:
        img = cover(Image.open(os.path.join(CONTENT, src)).convert("RGB"), W, H).convert("RGBA")
        # darken the lower part so the title reads well on any picture
        grad = Image.new("L", (1, H))
        for y in range(H):
            k = max(0.0, (y / H - 0.25) / 0.75)
            grad.putpixel((0, y), int(235 * min(1, k ** 0.9)))
        shade = Image.new("RGBA", (W, H), (9, 40, 36, 0)); shade.putalpha(grad.resize((W, H)))
        img.alpha_composite(shade)
    else:
        img = og_glow(W, H, (21, 96, 88), (8, 44, 40)); img.alpha_composite(og_contours(W, H, (127, 214, 200), 30))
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
    # brand: logo + site address
    img.alpha_composite(logo_plate(round(H * 0.15) + 16), (pad - 8, pad - 8))
    fu = font(F_BOLD, round(fs * 0.4)); u = CH["domain"]
    uw = d.textlength(u, font=fu)
    d.rounded_rectangle([W - pad - uw - 28, pad, W - pad, pad + round(fs * 0.4 * 2)], radius=round(fs * 0.4), fill=(255, 255, 255, 235))
    d.text((W - pad - uw - 14, pad + round(fs * 0.4 * 0.35)), u, font=fu, fill=TEAL)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    img.convert("RGB").save(out, quality=88, optimize=True)

def og_contours(W, H, colour, alpha):
    """thin map contour rings in two corners; drawn at double size and scaled down so the lines stay smooth"""
    k = 2; lay = Image.new("RGBA", (W * k, H * k), (0, 0, 0, 0)); d = ImageDraw.Draw(lay)
    for cx, cy, r0, step, n, ph in ((W - 70, 40, 60, 34, 12, 0.6), (40, H + 10, 70, 36, 11, 2.1)):
        for i in range(n):
            r = r0 + i * step; pts = []
            for a in range(0, 361, 2):
                t = math.radians(a)
                rr = r * (1 + 0.10 * math.sin(3 * t + ph) + 0.06 * math.sin(5 * t + ph * 2.3) + 0.03 * math.sin(2 * t + i * 0.35))
                pts.append(((cx + rr * math.cos(t)) * k, (cy + rr * math.sin(t) * 0.82) * k))
            d.line(pts, fill=colour + (alpha if i % 4 else min(255, round(alpha * 1.8)),), width=k + (i % 4 == 0), joint="curve")
    return lay.resize((W, H), Image.LANCZOS)

def og_glow(W, H, inner, outer):
    """a soft round glow behind the logo: `inner` in the middle, `outer` at the edges"""
    s = 8; small = Image.new("RGB", (W // s, H // s)); px = small.load()
    for y in range(H // s):
        for x in range(W // s):
            t = min(1, math.hypot(x * s / W - 0.5, (y * s - H * 0.42) / W) / 0.75) ** 1.25
            px[x, y] = tuple(round(inner[c] + (outer[c] - inner[c]) * t) for c in range(3))
    return small.resize((W, H), Image.BICUBIC).convert("RGBA")

def make_og():
    """img/og.jpg: the picture shown when the home page is shared in a chat or on social media (1200 x 630).
    Chat apps cut it to about 2:1, some to a square from the centre, so everything sits in the middle,
    large enough to read in a small preview. meta.og_style picks the look:
      "photo"       the share photo fills the frame, words on a shade at the bottom (default when there is a photo)
      "logo"        no photo: the chapter logo on the brand colour, words below (default when there is none)
      "logo-light"  the same on a light background"""
    M = S.get("meta", {}); out = os.path.join(SITE, M.get("og_image", "img/og.jpg"))
    if os.path.exists(out) and "--og" not in sys.argv: return
    W, H = 1200, 630; DEEP = (8, 44, 40)
    photo = os.path.join(SITE, M.get("og_photo", ""))
    style = M.get("og_style") or ("photo" if M.get("og_photo") and os.path.exists(photo) else "logo")
    label = pick(M.get("og_label", ""), DEF) or f'{CH["brand"]} {pick(CH["country"], "en")}'.upper()
    head = pick(M.get("og_headline", "") or M.get("og_tagline", ""), DEF)
    sub = pick(M.get("og_sub", ""), DEF)
    fl_, fh, fs = font(F_BOLD, 25), font(F_BLACK, 84 if style == "photo" else 80), font(F_REG, 27)
    d = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    while d.textlength(head, font=fh) > 640 and fh.size > 44: fh = font(F_BLACK, fh.size - 4)  # stays whole in a centre square
    c_label, c_head, c_sub = LIME, (255, 255, 255), (210, 230, 224)
    if style == "photo":
        img = cover(Image.open(photo).convert("RGB"), W, H, M.get("og_photo_y", 0.3)).convert("RGBA")
        img.alpha_composite(Image.new("RGBA", (W, H), TEAL + (28,)))
        g = Image.new("L", (1, H))
        for y in range(H):
            t = min(1, max(0, (y - H * 0.40) / (H * 0.32))); g.putpixel((0, y), int(255 * 0.95 * t ** 1.3))
        shade = Image.new("RGBA", (W, H), DEEP + (255,)); shade.putalpha(g.resize((W, H))); img.alpha_composite(shade)
        d = ImageDraw.Draw(img)
        img.alpha_composite(logo_plate(104), (44, 36))
        fx = 44 + 104 + 14
        for f in CH.get("flags", []):
            fl = Image.open(os.path.join(SITE, f["img"])).convert("RGBA").resize((51, 34), Image.LANCZOS)
            d.rounded_rectangle([fx - 2, 69, fx + 52, 69 + 37], radius=5, fill=(255, 255, 255, 255))
            img.alpha_composite(fl, (fx, 71)); fx += 63
        y = 414
    else:
        light = style == "logo-light"; P = 250 if light else 236
        if light:
            img = og_glow(W, H, (255, 255, 255), (226, 240, 232)); img.alpha_composite(og_contours(W, H, (20, 160, 152), 34))
            c_label, c_head, c_sub = (17, 137, 130), TEAL, (70, 96, 88)
        else:
            img = og_glow(W, H, (21, 96, 88), DEEP); img.alpha_composite(og_contours(W, H, (127, 214, 200), 30))
        y = (H - (P + (20 if light else 34) + 25 + 17 + fh.size + 30 + (27 if sub else 0))) // 2 - 4  # the whole block, centred
        if light:  # the logo as it is
            st = Image.open(os.path.join(SITE, CH["logo"])).convert("RGBA")
            st = st.resize((round(st.width * P / st.height), P), Image.LANCZOS)
            img.alpha_composite(st, ((W - st.width) // 2, y))
        else:      # the logo on a white round plate with a soft shadow
            sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            ImageDraw.Draw(sh).ellipse([(W - P) // 2, y + 10, (W + P) // 2, y + P + 10], fill=(0, 0, 0, 70))
            img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(16)))
            img.alpha_composite(logo_plate(P, 255), ((W - P) // 2, y))
        d = ImageDraw.Draw(img); y += P + (20 if light else 34)
    gap = 3; lw = sum(d.textlength(c, font=fl_) + gap for c in label) - gap; x = (W - lw) / 2
    for c in label:  # letter-spaced
        d.text((x, y), c, font=fl_, fill=c_label); x += d.textlength(c, font=fl_) + gap
    y += 42
    d.text(((W - d.textlength(head, font=fh)) / 2, y), head, font=fh, fill=c_head); y += fh.size + 30
    if sub: d.text(((W - d.textlength(sub, font=fs)) / 2, y), sub, font=fs, fill=c_sub)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    img.convert("RGB").save(out, quality=92, optimize=True)

# ---------------------------------------------------------------- page template (posts, guides, tools)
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
@media (max-width:420px){.brand small{display:none}.flags img{width:20px;height:14px}.lang a{padding:8px 9px}}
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
.share .ns{background:#0F4C46}.share .ig{background:linear-gradient(45deg,#F9CE34,#EE2A7B 50%,#6228D7)}
.share [hidden]{display:none}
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

def flags_html(pre="", cls="flags"):
    fl = CH.get("flags", [])
    if not fl: return ""
    return f'<span class="{cls}">' + "".join(f'<img src="{pre}{esc(f["img"])}" alt="{esc(pick(f.get("alt", ""), DEF))}">' for f in fl) + "</span>"

def site_name(lang): return pick(CH["name"], lang)
def name_en(): return CH["name"].get("en") or site_name(DEF)

def page(lang, kind, title, desc, img_rel, body, urls, date=None, tag=None, css="", cover=True, ig=None):
    """one static page; urls = {language: absolute address} of every language this page exists in.
    cover=False leaves the picture out of the page (it is still the link preview); ig is the square card to save for Instagram"""
    pre = "../../" if lang == DEF else "../../../"
    on = SEC[{"news": "news", "guide": "guides", "tool": "tools"}[kind]]
    navs = [(SEC[k], L("nav_" + k, lang)) for k in ("home", "workshops", "materials", "guides", "news")]
    q = "?" + lang
    nav = "".join('<li><a href="%sindex.html%s#%s"%s>%s</a></li>' % (pre, q, k, ' class="on"' if k == on else "", esc(v)) for k, v in navs)
    url = urls[lang]
    u = quote(url, safe=""); t = quote(title, safe=""); wt = quote(title + " " + url, safe="")
    meta = (f'<div class="meta"><span class="tag">{esc(tag)}</span><time datetime="{date}">{esc(fdate(date, lang))}</time></div>' if date else "")
    alts = "".join(f'<link rel="alternate" hreflang="{l}" href="{a}">\n' for l, a in urls.items() if l != lang)
    switch = "".join(f'<a href="{rel_lang(lang, l)}" hreflang="{l}" lang="{l}"{" aria-current=" + chr(34) + "true" + chr(34) if l == lang else ""}>{l.upper()}</a>' for l in urls)
    back = (f'<a class="back" href="{pre}index.html{q}#{on}">&larr; {esc(L("back_news" if kind == "news" else "back_guides", lang))}</a>' if kind in ("news", "guide") else "")
    loc = CH.get("locales", {}).get(lang, lang)
    return f"""<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{esc(title)} | {esc(site_name(lang))}</title>
<link rel="icon" type="image/png" href="{pre}{CH['mark']}">
<link rel="canonical" href="{url}">
{alts}<meta name="description" content="{esc(desc)}">
<meta property="og:type" content="article">
<meta property="og:site_name" content="{esc(site_name(lang))}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{BASE}/{img_rel}">
<meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{esc(title)}">
<meta property="og:locale" content="{loc}">
{f'<meta property="article:published_time" content="{date}">' if date else ''}
<meta name="twitter:card" content="summary_large_image">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Noto+Sans:wght@400;600;700;800&family=Noto+Sans+KR:wght@400;600;700;800&display=swap">
<style>{CSS}{css}</style></head><body>
<header><div class="wrap bar"><a class="brand" href="{pre}index.html{q}"><img src="{pre}{CH['mark']}" alt=""><span><b>{esc(CH['brand'])}</b><small>{esc(pick(CH['country'], lang))}</small></span></a>
{flags_html(pre)}
<div class="lang" role="group" aria-label="{esc(L('language', lang))}">{switch}</div></div>
<nav aria-label="{esc(L('menu', lang))}"><ul class="wrap">{nav}</ul></nav></header>
<main class="wrap"><article>{meta}<h1>{esc(title)}</h1><p class="lead">{esc(desc)}</p>
{f'<img class="cover" src="{pre}{img_rel}" alt="">' if cover else ''}
{body}
<h2>{esc(L('share', lang))}</h2>
<div class="share">
<button type="button" class="ns" id="nshare" hidden aria-label="{esc(L('share_app', lang))}" title="{esc(L('share_app', lang))}">{svg(SHARE_ICON)}</button>
<a class="fb" target="_blank" rel="noopener" href="https://www.facebook.com/sharer/sharer.php?u={u}" aria-label="Facebook" title="Facebook">{svg(ICONS['facebook'])}</a>
<a class="wa" target="_blank" rel="noopener" href="https://api.whatsapp.com/send?text={wt}" aria-label="WhatsApp" title="WhatsApp">{svg(ICONS['whatsapp'])}</a>
<a class="x" target="_blank" rel="noopener" href="https://twitter.com/intent/tweet?url={u}&amp;text={t}" aria-label="X" title="X">{svg(ICONS['x'])}</a>
<a class="li" target="_blank" rel="noopener" href="https://www.linkedin.com/sharing/share-offsite/?url={u}" aria-label="LinkedIn" title="LinkedIn">{svg(ICONS['linkedin'])}</a>
{f'<a class="ig" id="igsave" href="{pre}{ig}" download="{esc(os.path.basename(ig))}" aria-label="{esc(L("save_ig", lang))}" title="{esc(L("save_ig", lang))}">{svg(ICONS["instagram"])}</a>' if ig else ''}
<button type="button" class="cp" id="copy" data-url="{url}" aria-label="{esc(L('copy', lang))}" title="{esc(L('copy', lang))}">{svg(LINK_ICON)}</button>
</div><p id="ok" aria-live="polite"></p>
{back}
</article></main>
<footer><div class="wrap">© {CH['year']} {esc(name_en())}</div></footer>
<script>try{{localStorage.setItem({json.dumps(CH['storage_key'])},'{lang}')}}catch(e){{}}</script>
<script>document.getElementById('copy').addEventListener('click',function(e){{var u=e.currentTarget.dataset.url;(navigator.clipboard?navigator.clipboard.writeText(u):Promise.reject()).then(function(){{document.getElementById('ok').textContent={json.dumps(L('copied', lang))}}},function(){{prompt('URL',u)}})}});
var ns=document.getElementById('nshare');if(navigator.share){{ns.hidden=false;ns.addEventListener('click',function(){{navigator.share({{title:{json.dumps(title)},url:{json.dumps(url)}}}).catch(function(){{}})}})}}
var ig=document.getElementById('igsave');if(ig)ig.addEventListener('click',function(){{document.getElementById('ok').textContent={json.dumps(L('saved_ig', lang))}}});</script>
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
    return f"<h2>{esc(L('links', lang))}</h2><ul class=\"links\">" + "".join(
        f'<li><a href="{esc(l["url"])}" target="_blank" rel="noopener">{esc(pick({k: v for k, v in l.items() if k != "url"}, lang))}</a></li>' for l in links) + "</ul>"

def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f: f.write(text)

def page_url(sec, slug, lang): return f"{BASE}/{sec}/{slug}/" + ("" if lang == DEF else f"{lang}/")

# ---------------------------------------------------------------- posts, guides, tools
def build_posts(urls):
    def read(folder, by_date=True):
        items = [load(f) for f in sorted(glob.glob(os.path.join(CONTENT, folder, "*.json")))]
        return sorted(items, key=lambda p: p["date"], reverse=True) if by_date else items
    posts, guides, tools = read("posts"), read("guides"), read("tools", False)
    news_list, guide_list, tool_list = [], [], []
    for kind, items, lst in (("news", posts, news_list), ("guide", guides, guide_list)):
        sec = SEC["news" if kind == "news" else "guides"]
        img_dir = "img/news" if kind == "news" else "img/guides"
        for p in items:
            s = p["slug"]; langs = [l for l in LANGS if l in p]
            if DEF not in langs: sys.exit(f"{s}: the default language ({DEF}) is missing")
            figs = os.path.join(CONTENT, "src", s)  # figures used inside the body
            if os.path.isdir(figs):
                os.makedirs(os.path.join(SITE, img_dir, s), exist_ok=True)
                for f in sorted(os.listdir(figs)): shutil.copyfile(os.path.join(figs, f), os.path.join(SITE, img_dir, s, f))
            page_urls = {l: page_url(sec, s, l) for l in langs}
            for lang in langs:
                c = p[lang]
                for ck, size in (("og", (1200, 630)), ("ig", (1080, 1080))):
                    out = os.path.join(SITE, f"{img_dir}/{s}-{ck}-{lang}.jpg")
                    if REDRAW or not os.path.exists(out): card(p.get("cover"), c["t"], p["tag"], out, size)
                pre = "../../" if lang == DEF else "../../../"
                body, rich = body_html(c["body"], f"{pre}{img_dir}/{s}/")
                write(os.path.join(SITE, sec, s, *([] if lang == DEF else [lang]), "index.html"),
                      page(lang, kind, c["t"], c["s"], f"{img_dir}/{s}-og-{lang}.jpg", body + links_html(p.get("links"), lang),
                           page_urls, p["date"], p["tag"], RICH_CSS if rich else "",
                           cover=bool(p.get("cover")), ig=f"{img_dir}/{s}-ig-{lang}.jpg"))
                urls.append((page_urls[lang], p["date"]))
            lst.append({"slug": s, "date": p["date"], "tag": p["tag"], "langs": langs,
                        "imgs": {l: f"{img_dir}/{s}-og-{l}.jpg" for l in langs},
                        "t": {l: p[l]["t"] for l in langs}, "s": {l: p[l]["s"] for l in langs}})
    for t in tools:
        s = t["slug"]; langs = [l for l in LANGS if l in t]; sec = SEC["tools"]
        for src in ("cover", "logo"):
            if t.get(src):
                ext = os.path.splitext(t[src])[1]
                im = Image.open(os.path.join(CONTENT, t[src]))
                if src == "cover": im = im.convert("RGB"); im.thumbnail((1600, 1600))
                else: im.thumbnail((256, 256))
                os.makedirs(os.path.join(SITE, "img/tools"), exist_ok=True)
                im.save(os.path.join(SITE, f"img/tools/{s}-{src}{ext}"))
        page_urls = {l: page_url(sec, s, l) for l in langs}
        for lang in langs:
            c = t[lang]
            for ck, size in (("og", (1200, 630)), ("ig", (1080, 1080))):
                out = os.path.join(SITE, f"img/tools/{s}-{ck}-{lang}.jpg")
                if REDRAW or not os.path.exists(out): card(t["cover"], c["t"], L("nav_tools", lang), out, size)
            body = (f"<p>{esc(c['who'])}</p><h2>{esc(L('steps', lang))}</h2><ol class=\"steps\">" +
                    "".join(f"<li>{esc(x)}</li>" for x in c["steps"]) + "</ol>" + links_html(t["links"], lang) +
                    f"<p class=\"lead\" style=\"margin-top:10px;font-size:.92rem\">{esc(c['note'])}</p>" +
                    (f"<h2>{esc(L('cite', lang))}</h2><p class=\"cite\">{esc(t['cite'])}</p>" if t.get("cite") else ""))
            write(os.path.join(SITE, sec, s, *([] if lang == DEF else [lang]), "index.html"),
                  page(lang, "tool", c["t"], c["s"], f"img/tools/{s}-og-{lang}.jpg", body, page_urls))
            urls.append((page_urls[lang], None))
        tool_list.append({"slug": s, "name": t["name"], "langs": langs, "img": f"img/tools/{s}-cover.jpg", "logo": f"img/tools/{s}-logo.png",
                          **{l: {k: t[l][k] for k in ("t", "s", "who", "steps", "note")} for l in langs},
                          "links": t["links"], "cite": t.get("cite", "")})
    return {"tools": tool_list, "news": news_list, "guides": guide_list}, (len(posts), len(guides), len(tools))

# ---------------------------------------------------------------- home page
def strip_todo(o, path="", found=None):
    """remove "todo" notes (kept out of the site) and collect them for the check list"""
    if isinstance(o, dict):
        if "todo" in o and found is not None: found.append((path, o["todo"]))
        return {k: strip_todo(v, f"{path}.{k}" if path else k, found) for k, v in o.items() if k not in ("todo", "_")}
    if isinstance(o, list): return [strip_todo(v, f"{path}[{i}]", found) for i, v in enumerate(o)]
    return o

def embed(o): return json.dumps(o, ensure_ascii=False, indent=1).replace("</", "<\\/")

def check_images(o, missing):
    if isinstance(o, dict):
        for v in o.values(): check_images(v, missing)
    elif isinstance(o, list):
        for v in o: check_images(v, missing)
    elif isinstance(o, str) and re.fullmatch(r"img/[^\s\"<>]+\.(?:jpe?g|png|svg|webp)", o) and not os.path.exists(os.path.join(SITE, o)):
        missing.append(o)

def build_index(post_lists):
    todos = []
    site = strip_todo(S, found=todos)
    meta = site.get("meta", {}); later = site.get("later")
    meta.setdefault("share_title", meta.get("title", "")); meta.setdefault("share_description", meta.get("description", ""))
    data = {k: v for k, v in site.items() if k not in ("text", "ui")}
    for pt in data.get("partners", []):  # each logo's shape (width / height), so the page can give the logos an even visual size
        f = os.path.join(SITE, pt.get("img", "")) if isinstance(pt, dict) else ""
        if f and os.path.isfile(f):
            with Image.open(f) as im: pt["ar"] = round(im.width / im.height, 3)
    cfg = {"langs": LANGS, "sections": SEC, "tz": CH.get("tz", "Z"), "aliases": CH.get("aliases", {}), "storage_key": CH["storage_key"]}
    tpl = open(os.path.join(HERE, "template.html"), encoding="utf-8").read()
    # optional blocks
    def block(m): return m.group(2) if site.get(m.group(1)) else ""
    tpl = re.sub(r"<!--IF (\w+)-->(.*?)<!--ENDIF \1-->", block, tpl, flags=re.S)
    cta = []
    for c in site.get("cta", []):
        seg = c["href"].split("/"); href = "#" + "/".join([SEC.get(seg[0], seg[0])] + seg[1:])
        cta.append(f'<a class="btn {esc(c.get("style", "primary"))}" href="{href}"{" id=" + chr(34) + "cta-next" + chr(34) if c.get("next") else ""}>{spans(c["t"])}</a>')
    more = site.get("work_more"); work_more = ""
    if more:
        seg = more["href"].split("/"); href = "#" + "/".join([SEC.get(seg[0], seg[0])] + seg[1:])
        work_more = f'<a class="plink" href="{href}">{spans(more["t"])} →</a>'
    hide = "".join(f'html[data-l="{l}"] span[lang]:not([lang="{l}"])' + ("," if i < len(LANGS) - 1 else "") for i, l in enumerate(LANGS)) + "{display:none!important}"
    blocks = {
        "LANG_CSS": hide + '\nhtml[data-l="ko"] body{word-break:keep-all}',
        "LANG_BUTTONS": "\n      ".join(f'<button type="button" data-set="{l}" aria-pressed="{"true" if l == DEF else "false"}" title="{esc(pick(UI["lang_name"], l))}">{l.upper()}</button>' for l in LANGS),
        "FLAGS_HEADER": flags_html(),
        "FLAGS_HERO": flags_html(cls="fl"),
        "CTA": "\n        ".join(cta),
        "WORK_CLASS": " row" if site.get("work_layout") == "row" else "",
        "WORK_MORE": work_more,
        "OG_LOCALES": "\n".join(f'<meta property="og:locale{"" if l == DEF else ":alternate"}" content="{CH.get("locales", {}).get(l, l)}">' for l in LANGS),
        "SITE_DATA": embed({"cfg": cfg, "ui": UI, "site": data}),
        "SITE_POSTS": embed(post_lists),
    }
    conf = {"lang": DEF, "base_url": BASE, "brand": CH["brand"], "mark": CH["mark"], "logo": CH["logo"], "year": CH["year"],
            "og_image": meta.get("og_image", "img/og.jpg")}
    if later: conf.update({"later_" + k: later.get(k, "") for k in ("url", "host", "img", "path")})
    plain = {"language_all": " / ".join(pick(UI["language"], l) for l in LANGS), "name_en": name_en()}
    def sub(m):
        kind, key = m.group(1), m.group(2)
        if kind is None: return blocks[key]
        if kind == "sec": return SEC[key]
        if kind == "c": return esc(conf[key])
        if kind == "t":
            if key not in TEXT: sys.exit(f"template.html asks for the text '{key}', which is neither in content/site.json nor in ui.json")
            return spans(TEXT[key])
        if key in plain: return esc(plain[key])
        o = site
        for part in key.split("."):
            o = o.get(part) if isinstance(o, dict) else None
        if o is None: o = TEXT.get(key)
        if o is None: sys.exit(f"template.html asks for '{key}', which was not found")
        return esc(re.sub(r"<[^>]+>", "", pick(o, DEF)))
    out = re.sub(r"\{\{(?:(t|s|c|sec):)?([\w.]+)\}\}", sub, tpl)
    write(os.path.join(SITE, "index.html"), out)
    missing = []; check_images(data, missing)
    return todos, sorted(set(missing))

def build_shortcuts():
    """short addresses that pass the visitor on to another site (a sign-up form, say) and carry a link preview of their own.
    Some chat apps show no preview for the target (KakaoTalk shows none for Google Forms); they read this page instead,
    and a tap on the card still lands on the target.  content/site.json: "shortcuts": [{"path", "url", "t", "s", "tag"}]"""
    taken = set(SEC.values()) | {"img", "engine", "content"}
    for sc in S.get("shortcuts", []):
        path = sc["path"].strip("/")
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", path) or path in taken: sys.exit(f"shortcuts: '{path}' cannot be used as an address")
        title, desc, url = pick(sc["t"], DEF), pick(sc.get("s", ""), DEF), sc["url"]
        img = f"img/go/{path}-og.jpg"; out = os.path.join(SITE, img)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        if REDRAW or not os.path.exists(out): card(None, title, sc.get("tag", CH["brand"]), out, (1200, 630))
        write(os.path.join(SITE, path, "index.html"), f"""<!doctype html><html lang="{DEF}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)} | {esc(site_name(DEF))}</title>
<meta name="robots" content="noindex">
<meta name="description" content="{esc(desc)}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="{esc(site_name(DEF))}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{BASE}/{path}/">
<meta property="og:image" content="{BASE}/{img}">
<meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<meta http-equiv="refresh" content="0; url={esc(url)}">
<script>location.replace({json.dumps(url)})</script>
</head><body><p><a href="{esc(url)}">{esc(title)}</a></p></body></html>
""")

def build():
    urls = []
    make_og()
    post_lists, counts = build_posts(urls)
    todos, missing = build_index(post_lists)
    build_shortcuts()
    today = datetime.date.today().isoformat()
    sm = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
          f"  <url><loc>{BASE}/</loc><lastmod>{today}</lastmod></url>"]
    # a post dated by its event may lie ahead: the sitemap then says today, never a day in the future
    sm += [f"  <url><loc>{u}</loc>{f'<lastmod>{min(d, today)}</lastmod>' if d else ''}</url>" for u, d in urls]
    sm.append("</urlset>")
    write(os.path.join(SITE, "sitemap.xml"), "\n".join(sm) + "\n")
    write(os.path.join(SITE, "robots.txt"), f"User-agent: *\nAllow: /\nDisallow: /engine/\nDisallow: /content/\n\nSitemap: {BASE}/sitemap.xml\n")
    cname = os.path.join(SITE, "CNAME")
    if CH.get("cname"): write(cname, CH["domain"] + "\n")
    elif os.path.exists(cname): os.remove(cname)
    print(f"built {pick(CH['name'], 'en')}: languages {', '.join(LANGS)}; {counts[0]} posts, {counts[1]} guides, {counts[2]} tools")
    if not CH.get("cname"): print(f"note: no CNAME file is written (chapter.json \"cname\": false). Set it to true once {CH['domain']} is registered.")
    if missing:
        print(f"\nmissing images ({len(missing)}): run  python photos.py --placeholders  to draw stand-ins")
        for m in missing: print("  -", m)
    if todos:
        print(f"\nto check before publishing ({len(todos)}):")
        for where, note in todos: print(f"  - [{where}] {note}")

if __name__ == "__main__":
    build()
