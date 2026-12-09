"""ParkLab photo tool: turns a folder of original photos into the pictures the site uses.

  python photos.py --init FOLDER         make the photo folder with one sub-folder per place on the site
  python photos.py FOLDER                resize the photos in FOLDER, copy them into ../img and update content/site.json
  python photos.py --placeholders        draw a labelled stand-in for every picture that is still missing

Put the original photos, as they come from the camera or phone, into the sub-folders:

  1_hero        first screen, large slideshow     4 to 6 photos, landscape
  2_strip       moving photo ribbon               about 10 photos, landscape
  3_about       next to the introduction          1 photo, landscape
  4_activities  one sub-folder per activity       4 photos each, landscape (folder name starts with the activity id)
  5_people      profile pictures                  file name = person key (seong.jpg)
  6_partners    partner logos                     file name = ASCII letters and digits; added by hand to site.json
  7_share       picture for link previews         1 photo, landscape
  8_logo        chapter logo (optional)           logo.png = full logo, mark.png = symbol only

Every photo is rotated upright, cut to the right shape from the centre, resized and saved again
without its metadata, so the place and time stored inside the original (EXIF, GPS) never reach the site.
The originals are not changed. Requires Pillow (and pillow-heif for .heic photos from iPhones).
"""
import json, os, re, sys, glob, shutil
from PIL import Image, ImageOps, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.abspath(os.path.join(HERE, ".."))
SITE_JSON = os.path.join(SITE, "content", "site.json")
FONT_DIR = os.environ.get("PARKLAB_FONTS", "/usr/share/fonts/opentype/noto")
EXT = (".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif", ".tif", ".tiff", ".bmp")
PHOTO = (1200, 900)    # landscape photos, 4:3
FACE = (400, 400)      # profile pictures
LOGO = (400, 400)      # partner logos, fitted (never cut)
LOGO_WIDE = (480, 200) # partner logos when site.json says "partners_shape": "wide" (word-mark logos in wide tiles)
LOGO_FIT = (480, 400)  # and when it says "fit" (each logo at its own shape in a square tile)
try:
    import pillow_heif; pillow_heif.register_heif_opener()
except Exception:
    pillow_heif = None

SLOTS = [("1_hero", "첫 화면 큰 사진 4~6장 (가로)"), ("2_strip", "흘러가는 사진 띠 10장 안팎 (가로)"), ("3_about", "소개 글 옆 사진 1장 (가로)"),
         ("4_activities", "활동별 폴더에 4장씩 (가로)"), ("5_people", "프로필 사진. 파일 이름을 사람 key로 (예: seong.jpg)"),
         ("6_partners", "기관 로고"), ("7_share", "링크 공유 미리보기에 쓸 대표 사진 1장 (가로)"), ("8_logo", "지부 로고 (선택): logo.png, mark.png")]

def load():
    with open(SITE_JSON, encoding="utf-8") as f: return json.load(f)

def save(site):
    with open(SITE_JSON, "w", encoding="utf-8") as f:
        json.dump(site, f, ensure_ascii=False, indent=2); f.write("\n")

def images(folder):
    if not os.path.isdir(folder): return []
    return sorted(os.path.join(folder, f) for f in os.listdir(folder) if f.lower().endswith(EXT) and not f.startswith("."))

def find(root, prefix):
    """the sub-folder whose name starts with the slot number, whatever comes after it"""
    n = prefix.split("_")[0] + "_"
    for d in sorted(os.listdir(root)):
        if d.startswith(n) and os.path.isdir(os.path.join(root, d)): return os.path.join(root, d)
    return os.path.join(root, prefix)

def open_upright(path):
    if path.lower().endswith((".heic", ".heif")) and pillow_heif is None:
        print(f"  ! {os.path.basename(path)}: .heic 사진은 pillow-heif 가 있어야 읽습니다 (pip install pillow-heif). 건너뜀"); return None
    im = ImageOps.exif_transpose(Image.open(path))
    return im

def fit_cover(im, size, out, quality=82, bias=0.5):
    """cut to the target shape (from the centre; bias < 0.5 keeps more of the top), resize, save as JPEG without metadata"""
    W, H = size; ar = W / H
    im = im.convert("RGB")
    if im.width / im.height > ar: cw, ch = round(im.height * ar), im.height
    else: cw, ch = im.width, round(im.width / ar)
    x0, y0 = (im.width - cw) // 2, round((im.height - ch) * bias)
    im = im.crop((x0, y0, x0 + cw, y0 + ch))
    if im.width > W: im = im.resize((W, H), Image.LANCZOS)  # never enlarge a small photo
    os.makedirs(os.path.dirname(out), exist_ok=True)
    clean = Image.new("RGB", im.size); clean.paste(im)  # a new image carries no metadata
    clean.save(out, "JPEG", quality=quality, optimize=True, progressive=True)

def fit_contain(im, size, out):
    """fit a logo inside a square without cutting it; transparent stays transparent"""
    im = im.convert("RGBA"); im.thumbnail((round(size[0] * 0.86), round(size[1] * 0.86)), Image.LANCZOS)
    canvas = Image.new("RGBA", size, (255, 255, 255, 0))
    canvas.alpha_composite(im, ((size[0] - im.width) // 2, (size[1] - im.height) // 2))
    os.makedirs(os.path.dirname(out), exist_ok=True); canvas.save(out, optimize=True)

def fit_inside(im, box, out):
    """a logo at its own shape: empty edges trimmed, made smaller to fit the box, never stretched or padded"""
    im = im.convert("RGBA"); flat = Image.new("RGBA", im.size, (255, 255, 255, 255)); flat.alpha_composite(im)
    edge = Image.eval(flat.convert("L"), lambda v: 255 if v < 244 else 0).getbbox()
    if edge: im = im.crop(edge)
    im.thumbnail(box, Image.LANCZOS)
    os.makedirs(os.path.dirname(out), exist_ok=True); im.save(out, optimize=True)

def run(root):
    site = load(); done = []
    def batch(folder, stem, limit=None):
        paths = []
        for i, src in enumerate(images(folder)[:limit], 1):
            im = open_upright(src)
            if im is None: continue
            rel = f"img/ph/{stem}.jpg" if limit == 1 else (f"img/ph/{stem}-{i:02d}.jpg" if limit > 9 else f"img/ph/{stem}-{i}.jpg")
            fit_cover(im, PHOTO, os.path.join(SITE, rel)); paths.append(rel)
        return paths
    p = batch(find(root, "1_hero"), "hero", 6)
    if p: site["hero"] = p; done.append(f"첫 화면 {len(p)}장")
    p = batch(find(root, "2_strip"), "strip", 24)
    if p: site["strip"] = p; done.append(f"사진 띠 {len(p)}장")
    p = batch(find(root, "3_about"), "about", 1)
    if p: site.setdefault("about", {})["photo"] = p[0]; done.append("소개 사진 1장")
    act = find(root, "4_activities")
    for w in site.get("workshops", []):
        sub = [d for d in (sorted(os.listdir(act)) if os.path.isdir(act) else []) if d == w["id"] or d.startswith(w["id"] + " ") or d.startswith(w["id"] + "_")]
        if not sub: continue
        p = batch(os.path.join(act, sub[0]), w["id"], 8)
        if p: w["photos"] = p; done.append(f"{w['id']} {len(p)}장")
    people = {os.path.splitext(os.path.basename(f))[0].lower(): f for f in images(find(root, "5_people"))}
    for person in site.get("people", []):
        src = people.get(str(person.get("key", "")).lower())
        if not src: continue
        im = open_upright(src)
        if im is None: continue
        rel = f"img/people/{person['key']}.jpg"; fit_cover(im, FACE, os.path.join(SITE, rel), 86, bias=0.3); person["img"] = rel; done.append(f"프로필 {person['key']}")
    for src in images(find(root, "6_partners")):
        im = open_upright(src)
        if im is None: continue
        rel = f"img/lg/v/{re.sub(r'[^A-Za-z0-9_-]+', '_', os.path.splitext(os.path.basename(src))[0])}.png"
        if site.get("partners_shape") in ("wide", "fit", "strip"): fit_inside(im, LOGO_FIT if site["partners_shape"] == "fit" else LOGO_WIDE, os.path.join(SITE, rel))
        else: fit_contain(im, LOGO, os.path.join(SITE, rel))
        done.append(f"로고 {rel} (site.json 의 partners 에 직접 추가)")
    share = images(find(root, "7_share"))
    if share:
        im = open_upright(share[0])
        if im is not None:
            # keep the whole photo (only make it smaller); build_site.py frames it for the preview
            fit_cover(im, (2400, round(2400 * im.height / im.width)), os.path.join(SITE, "img/ph/og-photo.jpg"))
            site.setdefault("meta", {})["og_photo"] = "img/ph/og-photo.jpg"
            og = os.path.join(SITE, site["meta"].get("og_image", "img/og.jpg"))
            if os.path.exists(og): os.remove(og)  # build_site.py draws it again with the new photo
            done.append("공유 미리보기 사진")
    for name in ("logo.png", "mark.png"):
        src = os.path.join(find(root, "8_logo"), name)
        if os.path.exists(src):
            shutil.copyfile(src, os.path.join(SITE, "img/lg", "sticker.png" if name == "logo.png" else "mark.png")); done.append(f"로고 {name}")
    save(site)
    used = []; collect(site, used)  # img/ph belongs to this tool: drop pictures the site no longer uses
    for f in glob.glob(os.path.join(SITE, "img", "ph", "*")):
        if os.path.relpath(f, SITE).replace(os.sep, "/") not in used: os.remove(f)
    print("사진 반영:", ", ".join(done) if done else "새로 넣을 사진이 없습니다")
    print("이제  python build_site.py  를 실행하세요.")

def init(root):
    site = load(); os.makedirs(root, exist_ok=True)
    for name, note in SLOTS: os.makedirs(os.path.join(root, name), exist_ok=True)
    for w in site.get("workshops", []):
        if w.get("status") in ("past", "next"):
            title = re.sub(r'[\\/:*?"<>|]', "", (w.get("t", {}).get("ko") or next(iter(w.get("t", {}).values()), "")))
            os.makedirs(os.path.join(root, "4_activities", f"{w['id']} {title}".strip()), exist_ok=True)
    lines = ["파크랩 사이트 사진 폴더", "", "원본 사진을 그대로 아래 폴더에 넣어 주세요. 크기와 용량은 자동으로 맞추고,", "사진 안에 들어 있는 촬영 위치와 시간 정보는 지운 뒤 사이트에 올립니다.", ""]
    lines += [f"  {name:14s} {note}" for name, note in SLOTS]
    lines += ["", "- 파일 이름 순서대로 들어갑니다. 순서를 정하려면 01, 02 처럼 숫자를 앞에 붙이세요.",
              "- 4_activities 안의 폴더 이름은 바꾸지 마세요 (앞부분이 활동 id 입니다).",
              "- 5_people 의 파일 이름: " + ", ".join(f"{p['key']}.jpg ({p['name'].get('ko', '')})" for p in site.get("people", []) if p.get("key")),
              "- 얼굴이 나온 사진은 본인이 공개에 동의한 것만 넣어 주세요."]
    with open(os.path.join(root, "README.txt"), "w", encoding="utf-8") as f: f.write("\n".join(lines) + "\n")
    print("만든 폴더:", root)

def collect(o, out):
    if isinstance(o, dict):
        for v in o.values(): collect(v, out)
    elif isinstance(o, list):
        for v in o: collect(v, out)
    elif isinstance(o, str) and re.fullmatch(r"img/[^\s\"<>]+\.(?:jpe?g|png)", o): out.append(o)

def placeholders():
    """a labelled stand-in for every missing picture, so the layout can be checked before the real photos arrive"""
    site = load(); paths = []; collect(site, paths); n = 0
    paths = [p for p in paths if p != site.get("meta", {}).get("og_image", "img/og.jpg")]  # drawn by build_site.py
    fnt = lambda s: ImageFont.truetype(os.path.join(FONT_DIR, "NotoSansCJK-Bold.ttc"), s, index=1)
    tints = [(15, 76, 70), (20, 110, 100), (60, 130, 80), (30, 90, 110), (90, 140, 60), (20, 95, 90)]
    for i, rel in enumerate(dict.fromkeys(paths)):
        out = os.path.join(SITE, rel)
        if os.path.exists(out): continue
        face = "/people/" in rel; W, H = FACE if face else PHOTO
        im = Image.new("RGB", (W, H), tints[i % len(tints)]); d = ImageDraw.Draw(im)
        for k in range(-H, W, 48): d.line([(k, H), (k + H, 0)], fill=tuple(min(255, c + 10) for c in tints[i % len(tints)]), width=14)
        label = os.path.splitext(os.path.basename(rel))[0]
        f1, f2 = fnt(36 if face else 64), fnt(18 if face else 30)
        note = "사진 자리" if not face else "프로필"
        d.text((W / 2, H / 2 - (16 if face else 26)), label, font=f1, fill=(255, 255, 255), anchor="mm")
        d.text((W / 2, H / 2 + (24 if face else 44)), f"{note} · {W}×{H}", font=f2, fill=(214, 236, 190), anchor="mm")
        os.makedirs(os.path.dirname(out), exist_ok=True); im.save(out, "JPEG", quality=80, optimize=True); n += 1
    print(f"자리 표시 그림 {n}장을 만들었습니다.")

if __name__ == "__main__":
    a = sys.argv[1:]
    if not a: print(__doc__)
    elif a[0] == "--placeholders": placeholders()
    elif a[0] == "--init" and len(a) > 1: init(a[1])
    else: run(a[0])
