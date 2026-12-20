"""릴스 표지(1080x1920)와 넘겨보는 카드뉴스(1080x1350) 이미지 만들기

표지·카드는 날짜, 그날 뉴스 제목, 그날 검수 통과한 사진, 요일별 색으로 만들어서
날마다, 그리고 릴스 표지와 게시물 첫 장끼리도 서로 다르게 나온다.
"""
import hashlib
from PIL import Image, ImageDraw, ImageFilter, ImageEnhance
from fonts import font, serif

ACCENT = [(235, 64, 52), (255, 149, 0), (52, 168, 83), (0, 122, 255), (138, 80, 220), (230, 0, 118), (0, 168, 168)]
TAG_COLOR = {"경제": (0, 122, 255), "사회": (255, 149, 0), "생활": (255, 120, 60), "사건사고": (235, 64, 52),
             "국제": (52, 120, 200), "안보": (200, 40, 40), "법원": (138, 80, 220), "정치": (138, 80, 220),
             "IT": (0, 168, 168), "과학": (0, 150, 200), "날씨": (60, 160, 230)}

# 채널마다 다른 값 (영화 채널은 cinema/run.py에서 바꿈)
BRAND, MASTHEAD = "아침 뉴스", "아침 9시 뉴스"
CROP_Y = 0.5  # 세로로 긴 사진을 자르는 위치 (0=위, 0.5=가운데)


def wrap(text, fnt, maxw, d):
    out = []
    for para in text.split("\n"):
        words, cur = para.split(" "), ""
        for w in words:
            t = (cur + " " + w).strip()
            if d.textlength(t, font=fnt) > maxw and cur:
                out.append(cur); cur = w
            else:
                cur = t
        out.append(cur)
    return out


def fill(src, w, h):
    """사진을 w x h에 꽉 차게 자르기"""
    im = Image.open(src).convert("RGB")
    r = max(w / im.width, h / im.height)
    im = im.resize((int(im.width * r + 1), int(im.height * r + 1)), Image.LANCZOS)
    x, y = (im.width - w) // 2, int((im.height - h) * CROP_Y)
    return im.crop((x, y, x + w, y + h))


def gradient(w, h, c1, c2):
    im = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(im)
    for y in range(h):
        t = y / h
        d.line([(0, y), (w, y)], fill=tuple(int(c1[i] * (1 - t) + c2[i] * t) for i in range(3)))
    return im


def shade(im, top=0, bottom=0, a_top=200, a_bot=230):
    """위·아래를 어둡게 해서 글씨가 잘 보이게"""
    w, h = im.size
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    for y in range(top):
        d.line([(0, y), (w, y)], fill=(0, 0, 0, int(a_top * (1 - y / top) ** 1.2)))
    for y in range(h - bottom, h):
        d.line([(0, y), (w, y)], fill=(0, 0, 0, int(a_bot * ((y - (h - bottom)) / bottom) ** 0.8)))
    return Image.alpha_composite(im.convert("RGBA"), ov)


def pill(d, x, y, text, fnt, color, pad=22, h=None):
    tw = d.textlength(text, font=fnt)
    h = h or int(fnt.size * 1.6)
    d.rounded_rectangle([x, y, x + tw + pad * 2, y + h], h // 3, fill=color)
    d.text((x + pad, y + (h - fnt.size) / 2 - fnt.size * 0.12), text, font=fnt, fill="white")
    return x + tw + pad * 2


def _title(s):
    return s["title"].replace("\\n", "\n")


def _one_line(s):
    return _title(s).replace("\n", " ")


def accent_for(date):
    return ACCENT[date.toordinal() % len(ACCENT)]


# ───────────── 릴스 표지 (1080x1920) ─────────────
def reel_cover(data, photos, date, date_label, path):
    """첫 번째 뉴스 사진을 크게 + 오늘의 헤드라인. photos: 뉴스별 [(경로, 출처)...]"""
    W, H = 1080, 1920
    acc = accent_for(date)
    first = next((p for p in photos if p), None)
    # 게시물 첫 장과 겹치지 않게: 사진이 여러 장이면 마지막 사진 사용
    bg = fill(first[-1][0], W, H) if first else gradient(W, H, acc, (15, 20, 40))
    bg = ImageEnhance.Brightness(bg).enhance(0.85)
    im = shade(bg, top=700, bottom=1100, a_top=210, a_bot=245)
    d = ImageDraw.Draw(im)
    pill(d, 70, 150, BRAND, font(46), acc)
    d.text((70, 250), date_label, font=font(64), fill="white", stroke_width=3, stroke_fill="black")
    y = 360
    for line in wrap(_title(data["stories"][0]), font(118), W - 140, d)[:3]:
        d.text((70, y), line, font=font(118), fill="white", stroke_width=5, stroke_fill="black")
        y += 140
    # 아래: 오늘 다룬 나머지 뉴스
    rest = data["stories"][1:6]
    y = H - 140 - len(rest) * 92
    pill(d, 70, y - 110, f"오늘의 뉴스 {len(data['stories'])}가지", font(44), acc)
    for i, s in enumerate(rest):
        t = _one_line(s)
        f = font(50)
        while d.textlength(t, font=f) > W - 200 and len(t) > 4:
            t = t[:-2] + "…" if not t.endswith("…") else t[:-3] + "…"
        d.text((70, y), f"{i + 2}", font=font(50), fill=acc)
        d.text((130, y), t, font=f, fill="white")
        y += 92
    im.convert("RGB").save(path, "JPEG", quality=92)
    return path


# ───────────── 카드뉴스 (1080x1350, 4:5) ─────────────
CW, CH = 1080, 1350


def card_cover(data, photos, date, date_label, path):
    """게시물 첫 장: 사진 4칸 모자이크 + 날짜 + 목차 (릴스 표지와 다른 모양)"""
    acc = accent_for(date)
    im = Image.new("RGB", (CW, CH), (16, 18, 28))
    pics = [p[0][0] for p in photos if p][:4]
    cells = [(0, 0), (540, 0), (0, 330), (540, 330)]
    for i, (x, y) in enumerate(cells):
        if i < len(pics):
            im.paste(fill(pics[i], 540, 330), (x, y))
        else:
            im.paste(gradient(540, 330, acc, (16, 18, 28)), (x, y))
    im = im.convert("RGBA")
    ov = Image.new("RGBA", (CW, CH), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    for y in range(300, 660):
        od.line([(0, y), (CW, y)], fill=(16, 18, 28, int(255 * ((y - 300) / 360) ** 1.5)))
    im = Image.alpha_composite(im, ov)
    d = ImageDraw.Draw(im)
    d.rectangle([0, 660, CW, CH], fill=(16, 18, 28))
    pill(d, 60, 560, date_label, font(40), acc)
    d.text((60, 660), "오늘 아침 꼭 알아야 할 뉴스", font=font(64), fill="white")
    y = 770
    for i, s in enumerate(data["stories"][:7]):
        t = _one_line(s)
        f = font(44, False)
        while d.textlength(t, font=f) > CW - 190 and len(t) > 4:
            t = t[:-2] + "…" if not t.endswith("…") else t[:-3] + "…"
        d.ellipse([60, y + 4, 108, y + 52], fill=acc)
        n = str(i + 1)
        d.text((84 - d.textlength(n, font=font(32)) / 2, y + 8), n, font=font(32), fill="white")
        d.text((130, y + 2), t, font=f, fill=(235, 235, 240))
        y += 74
    d.text((60, CH - 70), "옆으로 넘겨서 확인하세요  →", font=font(34), fill=(170, 175, 190))
    im.convert("RGB").save(path, "JPEG", quality=92)
    return path


def card_story(s, pics, i, n, date, path):
    """뉴스 한 장: 위 사진 + 분야·제목 + 아래 설명 글"""
    acc = TAG_COLOR.get(s.get("tag"), accent_for(date))
    PH = 700
    im = Image.new("RGB", (CW, CH), (250, 250, 252))
    if pics:
        im.paste(fill(pics[0][0], CW, PH), (0, 0))
    else:
        im.paste(gradient(CW, PH, acc, (20, 24, 40)), (0, 0))
    top = shade(im.crop((0, 0, CW, PH)), top=180, bottom=380, a_top=150, a_bot=235)
    im = im.convert("RGBA"); im.paste(top, (0, 0))
    d = ImageDraw.Draw(im)
    d.text((50, 40), f"{i}/{n}", font=font(34), fill=(255, 255, 255, 230))
    tf = font(76)
    lines = wrap(_title(s), tf, CW - 100, d)[:3]
    y = PH - 40 - len(lines) * 92
    pill(d, 50, y - 82, s.get("tag") or "뉴스", font(36), acc)
    for line in lines:
        d.text((50, y), line, font=tf, fill="white", stroke_width=3, stroke_fill=(0, 0, 0))
        y += 92
    # 설명
    bf = font(46, False)
    y = PH + 50
    for ln in s["lines"]:
        for w in wrap(ln["text"], bf, CW - 130, d):
            if y > CH - 130:
                break
            d.text((80, y), w, font=bf, fill=(30, 32, 40))
            y += 68
        y += 30
    d.rectangle([50, PH + 56, 58, max(PH + 120, y - 40)], fill=acc)
    if pics:
        cr = "사진: " + pics[0][1]
        cf = font(22, False)
        while d.textlength(cr, font=cf) > CW - 100:
            cr = cr[:-2]
        d.text((50, CH - 50), cr, font=cf, fill=(140, 140, 150))
    im.convert("RGB").save(path, "JPEG", quality=92)
    return path


def card_end(data, date, date_label, path):
    acc = accent_for(date)
    im = gradient(CW, CH, (20, 24, 40), tuple(int(c * 0.55) for c in acc)).convert("RGBA")
    d = ImageDraw.Draw(im)
    y = 330
    if data.get("weather", "").strip():
        pill(d, 80, y, "오늘 날씨", font(40), acc)
        y += 100
        for w in wrap(data["weather"].strip(), font(52), CW - 160, d):
            d.text((80, y), w, font=font(52), fill="white"); y += 76
        y += 80
    d.text((80, y), "오늘도 좋은 하루 보내세요!", font=font(64), fill="white"); y += 110
    d.text((80, y), "영상 요약은 릴스에서 볼 수 있어요.", font=font(44, False), fill=(220, 222, 235)); y += 70
    d.text((80, y), "매일 아침 9시에 만나요.", font=font(44, False), fill=(220, 222, 235))
    d.text((80, CH - 150), "※ 기사 제목을 바탕으로 자동 정리했습니다.", font=font(30, False), fill=(190, 192, 205))
    d.text((80, CH - 100), "자세한 내용은 원문 기사를 확인해 주세요.  " + date_label, font=font(30, False), fill=(190, 192, 205))
    im.convert("RGB").save(path, "JPEG", quality=92)
    return path


def _fit(d, text, fnt, maxw):
    while d.textlength(text, font=fnt) > maxw and len(text) > 2:
        text = text[:-2] + "…"
    return text


def card_topic(s, pics, i, n, date, date_label, path, first=False):
    """주제 장: 사진을 크게 + 가벼운 글씨로 주제만"""
    acc = TAG_COLOR.get(s.get("tag"), accent_for(date))
    bg = fill(pics[0][0], CW, CH) if pics else gradient(CW, CH, acc, (18, 22, 36))
    im = shade(bg, top=260 if not first else 520, bottom=560, a_top=170, a_bot=225)
    d = ImageDraw.Draw(im)
    if first:  # 게시물 첫 장(썸네일): 날짜를 크게
        pill(d, 60, 70, BRAND, font(40), accent_for(date))
        d.text((60, 160), date_label, font=font(84), fill="white", stroke_width=3, stroke_fill=(0, 0, 0))
        d.text((60, 270), f"오늘의 소식 {n}가지", font=font(48, False), fill=(235, 235, 240))
    else:
        d.text((60, 60), date_label, font=font(34, False), fill=(240, 240, 245))
    d.text((CW - 150, 60), f"{i} / {n}", font=font(34), fill=(240, 240, 245))
    tf = font(80)
    lines = wrap(_title(s), tf, CW - 120, d)[:3]
    y = CH - 150 - len(lines) * 100
    pill(d, 60, y - 90, s.get("tag") or "뉴스", font(38), acc)
    for line in lines:
        d.text((60, y), line, font=tf, fill="white", stroke_width=3, stroke_fill=(0, 0, 0))
        y += 100
    d.text((60, CH - 110), "넘겨서 기사로 보기  →", font=font(34, False), fill=(225, 225, 232))
    if pics:
        cf = font(20, False)
        d.text((60, CH - 45), _fit(d, "사진: " + pics[0][1], cf, CW - 120), font=cf, fill=(190, 190, 200))
    im.convert("RGB").save(path, "JPEG", quality=92)
    return path


def card_paper(s, pics, i, n, date, date_label, path):
    """신문 장: 제호·날짜·제목·사진·본문 2단"""
    INK, PAPER, GRAY = (28, 26, 24), (246, 242, 233), (110, 104, 96)
    im = Image.new("RGB", (CW, CH), PAPER)
    d = ImageDraw.Draw(im)
    M = 64
    # 제호
    d.text((M, 46), MASTHEAD, font=serif(58), fill=INK)
    d.text((CW - M - d.textlength(date_label, font=serif(30, False)), 70), date_label, font=serif(30, False), fill=INK)
    d.line([(M, 128), (CW - M, 128)], fill=INK, width=4)
    d.line([(M, 136), (CW - M, 136)], fill=INK, width=1)
    sec = f"{s.get('tag') or '뉴스'}  ·  {i}면"
    d.text((M, 150), sec, font=font(28), fill=TAG_COLOR.get(s.get("tag"), accent_for(date)))
    # 제목
    hf = serif(68)
    y = 200
    for line in wrap(_title(s).replace("\n", " "), hf, CW - 2 * M, d)[:2]:
        d.text((M, y), line, font=hf, fill=INK); y += 84
    d.line([(M, y + 14), (CW - M, y + 14)], fill=GRAY, width=1)
    y += 36
    # 사진 (뉴스 사진 두 번째가 있으면 그걸로, 같은 사진 반복 방지)
    pic = pics[1] if len(pics) > 1 else (pics[0] if pics else None)
    PH = 440
    if pic:
        ph = fill(pic[0], CW - 2 * M, PH)
        im.paste(ph, (M, y))
        y += PH + 8
        cf = font(20, False)
        d.text((M, y), _fit(d, "사진: " + pic[1], cf, CW - 2 * M), font=cf, fill=GRAY)
        y += 40
    else:
        y += 10
    # 본문 2단
    bf = serif(40, False)
    colw = (CW - 2 * M - 40) / 2
    body = [ln["text"] for ln in s["lines"]]
    words = []
    for k, t in enumerate(body):
        words += wrap(t, bf, colw, d) + ([""] if k < len(body) - 1 else [])
    top, lh = y, 60
    per = max(1, (CH - 120 - top) // lh)
    half = min(per, (len(words) + 1) // 2) if len(words) > 4 else len(words)
    cols = [words[:half], words[half:half + per]]
    for c, col in enumerate(cols):
        x = M + c * (colw + 40)
        for r, w in enumerate(col):
            d.text((x, top + r * lh), w, font=bf, fill=INK)
    if cols[1]:
        d.line([(M + colw + 20, top), (M + colw + 20, top + max(len(cols[0]), len(cols[1])) * lh)], fill=GRAY, width=1)
    # 아래
    d.line([(M, CH - 92), (CW - M, CH - 92)], fill=INK, width=1)
    d.text((M, CH - 76), "※ 기사 제목을 바탕으로 자동 정리했습니다. 자세한 내용은 원문 기사를 확인해 주세요.",
           font=font(22, False), fill=GRAY)
    d.text((CW - M - 70, CH - 76), f"{i}/{n}", font=font(22), fill=GRAY)
    im.save(path, "JPEG", quality=92)
    return path


def make_cards(data, photos, date, date_label, out_dir):
    """게시물용 이미지 (주제마다 2장: 주제 사진 장 + 신문 장, 최대 5주제 = 10장)"""
    stories = data["stories"][:5]
    n, files = len(stories), []
    for i, s in enumerate(stories):
        pics = photos[i] if i < len(photos) else []
        files.append(card_topic(s, pics, i + 1, n, date, date_label, f"{out_dir}/card_{2 * i:02d}.jpg", first=(i == 0)))
        files.append(card_paper(s, pics, i + 1, n, date, date_label, f"{out_dir}/card_{2 * i + 1:02d}.jpg"))
    return files


def fingerprint(path):
    """이미지가 전에 쓴 것과 같은지 확인용"""
    im = Image.open(path).convert("L").resize((16, 16))
    return hashlib.md5(im.tobytes()).hexdigest()
