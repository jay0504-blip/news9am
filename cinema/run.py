"""전세계 영화 소식 릴스·카드뉴스 자동 제작 + 검수 + 오전 9시 정각 게시 (@fnw.cinenews)

아침 뉴스 채널(../daily.py)의 제작·점검·게시 과정을 그대로 쓰고, 영화 채널에 필요한 부분만 바꾼다.
 - 뉴스: 해외 영화 전문지 + 국내 언론 영화 기사, 전날 21시 ~ 당일 아침 것만
 - 사진: 실사만. 기사 속 감독·배우의 공개 라이선스 사진(위키백과·위키미디어) → 관련 장소 사진 → 미리 고른 영화 실사 사진(stock/)
   영화 장면·포스터는 저작권 때문에 쓰지 않음
"""
import datetime as dt, glob, html, json, os, re, sys, urllib.parse, xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)  # 대본·기록·표지 지문·예비 사진을 모두 이 폴더 안에 따로 보관
sys.path.insert(0, os.path.dirname(HERE))
import daily as D
import render_photo as RP
import cards as CD
from PIL import Image

log = D.log
TAGS = ["박스오피스", "신작", "개봉", "캐스팅", "제작", "영화제", "시상식", "업계", "한국영화", "영화인", "OTT"]
D.PAGES_DIR, D.DEFAULT_TAG, D.COLLECT_LEAD = "cinenews/", "영화 소식", 80  # 아침 뉴스 채널 작업이 끝난 07:40에 수집
D.INTRO, D.PHOTO_SEC, D.FILL_PHOTOS = 0, 1.7, True  # 인사 없이 바로 첫 소식, 사진은 약 1.7초마다 바뀜
RP.BRAND = CD.BRAND = "영화 소식"
CD.MASTHEAD = "FNW CINE NEWS"
CD.CROP_Y = 0.12  # 인물 사진이 많아서 얼굴이 잘리지 않게 위쪽을 살림
CD.ACCENT = [(196, 30, 58), (201, 138, 20), (20, 110, 120), (70, 80, 190), (150, 50, 130), (190, 80, 30), (40, 120, 75)]
CD.TAG_COLOR = {"박스오피스": (201, 138, 20), "신작": (196, 30, 58), "개봉": (196, 30, 58), "캐스팅": (150, 50, 130),
                "제작": (70, 80, 190), "영화제": (20, 110, 120), "시상식": (201, 138, 20), "업계": (60, 90, 120),
                "한국영화": (0, 110, 190), "영화인": (110, 70, 160), "OTT": (190, 60, 40)}
# 사진 제목에 이런 말이 있으면 제외 (그림·조형물·포스터·행사 무관)
RP.BAN = ("logo", "poster", "wax", "statue", "sculpture", "madame tussaud", "signature", "drawing", "painting", "caricature",
          "cosplay", "grave", "tomb", "funeral", "map of", "diagram", "screenshot", "billboard", "handprint", "mural",
          "star on", "walk of fame star", "ai generated", "ai-generated", ".pdf", ".tif", ".djvu", ".svg", ".gif")

# ───────────── 1. 영화 소식 수집 ─────────────
PRESS = [("Variety", "https://variety.com/v/film/feed/"), ("Deadline", "https://deadline.com/v/film/feed/"),
         ("Hollywood Reporter", "https://www.hollywoodreporter.com/c/movies/feed/"),
         ("Screen Daily", "https://www.screendaily.com/45202.rss"), ("IndieWire", "https://www.indiewire.com/feed/"),
         ("Guardian", "https://www.theguardian.com/film/rss")]


def _g(q, ko):
    return "https://news.google.com/rss/search?q=" + urllib.parse.quote(q + " when:2d") + \
        ("&hl=ko&gl=KR&ceid=KR:ko" if ko else "&hl=en-US&gl=US&ceid=US:en")


SEARCH = [_g("영화 개봉 OR 박스오피스 OR 관객 돌파", True), _g("영화제 OR 영화상 OR 영화감독", True),
          _g("할리우드 영화 OR 영화 캐스팅 OR 영화 크랭크인", True),
          _g('"box office" OR "film festival" OR "film awards"', False),
          _g('Cannes OR Venice OR Berlinale OR Bollywood OR "Japanese film" OR "Chinese film" movie', False)]
# 검색으로 찾은 기사는 믿을 만한 언론사 것만
TRUST = ("연합뉴스", "뉴시스", "뉴스1", "한겨레", "경향신문", "중앙일보", "조선일보", "동아일보", "매일경제", "한국경제", "한국일보",
         "서울신문", "세계일보", "국민일보", "문화일보", "씨네21", "스포츠조선", "스포츠동아", "스포츠경향", "스타뉴스", "OSEN", "텐아시아",
         "마이데일리", "엑스포츠뉴스", "일간스포츠", "KBS", "MBC", "SBS", "YTN", "JTBC", "이데일리", "머니투데이", "헤럴드경제", "서울경제",
         "아시아경제", "노컷뉴스", "맥스무비", "스포츠서울", "Reuters", "AP News", "BBC", "The New York Times", "The Guardian", "Variety",
         "Deadline", "The Hollywood Reporter", "Screen Daily", "Cineuropa", "IndieWire", "TheWrap", "Los Angeles Times", "CNN", "NPR",
         "The Japan Times", "Kyodo", "Box Office Mojo", "Entertainment Weekly", "Empire", "Yonhap", "Korea Herald", "The Korea Times")
# 새 소식이 아닌 글(리뷰·인터뷰·추천 목록·해설·칼럼)은 처음부터 제외
NOT_NEWS = re.compile(r"\breview\b|interview|how to watch|explained|ending|best (movies|films)|read the screenplay|podcast|opinion|"
                      r"critic|quiz|ranked|where to stream|questions we have|talking points|performances|"
                      r"\bsays\b|said:|\brecalls\b|reflects on|opens up|looks back|"
                      r"리뷰|인터뷰|칼럼|사설|추천|기고|평론|\[포토|화보|N초점|해석|결말|운세|편성표", re.I)


def fetch_news(n=60, now=None):
    now = now or D.now_kst()
    w0, w1 = D.news_window(now)
    seen, old, cut, groups = set(), 0, 0, []
    for src, url in PRESS + [("", u) for u in SEARCH]:
        try:
            root = ET.fromstring(D.http(url, headers={"User-Agent": "Mozilla/5.0"}))
        except Exception as e:
            log("  피드 실패:", src or "검색", str(e)[:60]); continue
        g = []
        for it in root.iter("item"):
            title = html.unescape(re.sub(r"<[^>]+>", "", it.findtext("title") or "")).strip()
            press = src or (it.findtext("source") or "").strip()
            key = re.sub(r"\W+", "", re.sub(r"\s+-\s+[^-]+$", "", title)).lower()[:40]
            try:
                pub = parsedate_to_datetime(it.findtext("pubDate")).astimezone(D.KST)
            except Exception:
                continue
            if not title or key in seen:
                continue
            if not (w0 <= pub <= w1 + dt.timedelta(minutes=10)):
                old += 1; continue
            if NOT_NEWS.search(title) or (not src and not any(t.lower() in press.lower() for t in TRUST)):
                cut += 1; continue
            seen.add(key)
            rel = []
            if src:  # 전문지는 기사 요약문도 근거로 사용
                s = html.unescape(html.unescape(re.sub(r"<[^>]+>", " ", it.findtext("description") or "")))
                s = re.sub(r"<[^>]+>", " ", s)
                rel = [re.sub(r"\s+", " ", s).strip()[:600]]
            g.append({"title": title if not src else f"{title} - {src}", "related": [r for r in rel if r],
                      "pub": pub, "date": pub.strftime("%m/%d %H:%M"), "link": it.findtext("link") if src else ""})
        groups.append(g)
    items, k = [], 0  # 매체마다 골고루 섞기
    while len(items) < n and any(len(g) > k for g in groups):
        items += [g[k] for g in groups if len(g) > k]
        k += 1
    items = items[:n]
    for i, x in enumerate(items):
        x["id"] = i
    log(f"[수집] {w0:%m/%d %H:%M}~{w1:%m/%d %H:%M} 사이 영화 소식 {len(items)}개 (기간 밖 {old}개, 리뷰·미확인 매체 등 {cut}개 제외)")
    add_bodies(items)
    if len(items) < 5:
        raise RuntimeError("기간 안의 영화 소식이 너무 적음")
    return items


def read_body(url):
    """전문지 기사 본문 앞부분 (구체적인 사실 확인용 근거로만 쓰고 문장은 옮기지 않음)"""
    try:
        h = D.http(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=20).decode("utf-8", "ignore")
        h = re.sub(r"<(script|style|svg|nav|header|footer|aside)\b.*?</\1>", " ", h, flags=re.S | re.I)
        ps = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", p))).strip()
              for p in re.findall(r"<p(?:\s[^>]*)?>(.*?)</p>", h, re.S)]
        ps = [p for p in ps if 60 < len(p) < 1500 and not re.search(r"newsletter|cookie|related stories|terms of use|recaptcha|subscribe|sign up|all rights reserved|affiliate", p, re.I)]
        return " ".join(ps)[:1500]
    except Exception:
        return ""


TALK = re.compile(r"(recent|new|an|exclusive|during (an?|his|her|their)) interview (with|on|for)|told (Variety|Deadline|THR|The Hollywood Reporter|IndieWire) in|"
                  r"recently (explained|revealed|recalled|opened up|discussed|reflected)|on (a|the) (recent|latest) episode|appear(ed|ing|ance) on .{0,60}podcast", re.I)


def add_bodies(items):
    from concurrent.futures import ThreadPoolExecutor
    todo = [x for x in items if x.get("link")]
    with ThreadPoolExecutor(6) as ex:
        for x, b in zip(todo, ex.map(lambda x: read_body(x["link"]), todo)):
            if len(b) > 200:
                x["related"] = [b]
    talk = [x for x in todo if x["related"] and TALK.search(x["related"][0][:700])]
    items[:] = [x for x in items if x not in talk]  # 새 발표가 아니라 인터뷰 발언을 옮긴 기사는 제외
    if talk:
        log(f"[본문] 인터뷰 발언 기사 {len(talk)}개 제외: " + " / ".join(x["title"][:40] for x in talk))
    log(f"[본문] 전문지 기사 {len(todo)}개 중 {sum(len(x['related'][0]) > 600 for x in todo if x['related'])}개 본문 확인")


_fresh = D.check_freshness


def check_freshness(data, news, today):
    """날짜 검수에는 기사 앞부분만 보냄 (본문 속 과거 배경 설명 때문에 새 소식이 빠지지 않게)"""
    return _fresh(data, [dict(n, related=[r[:300] for r in n["related"]]) for n in news], today)


# ───────────── 2. 대본 ─────────────
SCHEMA = json.loads(json.dumps(D.SCRIPT_SCHEMA))
_line = SCHEMA["properties"]["stories"]["items"]["properties"]["lines"]["items"]
_line["properties"]["people"] = {"type": "ARRAY", "items": {"type": "STRING"}}
_line["required"] = ["text", "image_queries", "people"]
_story = SCHEMA["properties"]["stories"]["items"]
_story["properties"]["films"] = {"type": "ARRAY", "items": {"type": "STRING"}}
_story["required"] = _story["required"] + ["films"]


def recent_titles(days=5):
    """최근에 이미 다룬 소식 (같은 이야기 반복 방지)"""
    today, out = f"script_{D.now_kst():%Y%m%d}.json", []
    for f in sorted(x for x in glob.glob("script_*.json") if x != today)[-days:]:
        try:
            for s in json.load(open(f, encoding="utf-8"))["stories"]:
                out.append(s["title"].replace("\\n", " ").replace("\n", " ") + " / " + s["lines"][0]["text"])
        except Exception:
            pass
    return out


def write_script(news, today):
    src = "\n".join(f"[{n['id']}] ({n['date']}) {n['title']}" + "".join(f"\n    - {r}" for r in n["related"]) for n in news)
    w0, w1 = D.news_window(D.now_kst())
    past = "\n".join("- " + t for t in recent_titles()) or "- 없음"
    prompt = f"""너는 전세계 영화계 소식을 한국어로 전하는 인스타그램 릴스의 대본 작가야. 오늘은 {today}.
아래는 어제 저녁 {w0:%m월 %d일 %H시}부터 오늘 아침 {w1:%H시 %M분}(한국시간) 사이에 나온 영화 기사야 (괄호 안은 기사 시각).

{src}

최근에 이미 다룬 소식 (같은 내용이면 고르지 마. 새 기록·새 발표가 있을 때만 가능):
{past}

규칙:
- **가장 중요: 그 사이에 새로 일어났거나 새로 발표된 영화계 소식만 골라.** 며칠 전 일을 다시 다룬 후속·회고·인터뷰·리뷰·추천·해설 기사는 절대 고르지 마. 날짜가 애매하면 고르지 마.
- **영화 소식만.** TV 예능·가요·연예인 사생활·게임만 다룬 기사는 제외. OTT는 영화일 때만.
- 사람들이 가장 관심 가질 소식 5개. 할리우드에만 몰리지 않게 한국·아시아·유럽 소식이 있으면 섞어. 같은 사건은 하나로 합쳐.
- 성범죄·폭력 혐의, 소송 폭로, 확인 안 된 소문은 고르지 마. 영화인의 별세 소식은 정중하게 다루되 원인은 쓰지 마.
- **스포일러 금지**: 줄거리 반전, 결말, 쿠키 영상 내용은 쓰지 마.
- 위 기사에 **적힌 사실만** 써. 숫자·이름·날짜·개봉일을 지어내지 마. 확실하지 않으면 빼. 달러 금액은 "만·억 달러"로 정확히 바꾸고 원화로 환산하지 마.
- 영화 제목과 사람 이름은 한국에서 쓰는 한글 표기로. 한국 제목을 모르면 소리 나는 대로 한글로 적어. 영화 제목은 '작은따옴표'로 감싸.
- 말투: 친근한 해요체("~했대요", "~한대요"). 한 문장(line)은 30~65자. 소식당 딱 3문장.
- **구체적으로**: 1번째 문장은 무슨 일인지(누가·무엇을) 바로, 2번째는 핵심 내용(숫자·날짜·감독·출연진·제작사처럼 기사에 나온 것), 3번째는 배경이나 앞으로의 일정. "화제예요", "기대돼요" 같은 알맹이 없는 말은 쓰지 마. 인사말도 쓰지 마. 기사 문장을 그대로 번역해 옮기지 말고 사실만 새로 정리해.
- tag: {'/'.join(TAGS)} 중 하나. title: 화면 제목 2줄, 줄바꿈은 \\n, 한 줄 14자 이내.
- people: 그 문장(또는 그 영화)과 직접 관련된 실제 감독·배우의 **영어 이름** 1~3명(관련된 사람이 정말 없으면 빈 목록)(위키백과 문서 제목처럼, 예: "Denis Villeneuve", "Bong Joon-ho"). 확실히 관련된 사람만. 배역 이름 금지.
- image_queries: 위키미디어 공용에서 찾을 **영어** 검색어 2~3개. 그 기사에 나온 실제 장소·회사 건물·영화제·극장·도시를 구체적으로(예: "Dolby Theatre", "Busan Cinema Center", "IMAX theatre", "Warner Bros Studios"). 영화 제목·사람 이름 금지.
- films: 그 소식에 나오는 영화의 **영어 제목** 0~2개(부제 포함, 예: "Dune: Part Three").
- source_ids: 근거가 된 기사 번호들.
JSON으로만 답해."""
    data = D.gemini([{"text": prompt}], SCHEMA, timeout=150, attempts=2, max_models=8)
    data["weather"] = ""
    for s in data["stories"]:
        if s.get("tag") not in TAGS:
            s["tag"] = "업계"
    log(f"[대본] 영화 소식 {len(data['stories'])}개 작성")
    return data


def fallback_script(news):
    """AI를 못 쓸 때: 한국어 기사 제목만으로 안전한 대본"""
    stories = []
    for n in [x for x in news if len(re.findall("[가-힣]", x["title"])) > 8][:5]:
        t = re.sub(r"\s+-\s+[^-]+$", "", n["title"]).strip()
        t = re.sub(r"\[[^\]]+\]", "", t).strip()
        sp = [m.start() for m in re.finditer(" ", t)] or [len(t) // 2]
        cut = min(sp, key=lambda i: abs(i - min(len(t), 32) / 2))
        stories.append({"source_ids": [n["id"]], "tag": "영화 소식", "title": t[:cut].strip() + "\n" + t[cut:].strip()[:16],
                        "lines": [{"text": f"{t}, 라는 소식이에요.", "image_queries": [], "people": []}]})
    if len(stories) < 3:
        raise RuntimeError("AI도 안 되고 한국어 영화 기사도 부족함")
    log("[대본] AI 없이 제목 기반 대본 사용")
    return {"stories": stories, "weather": ""}


# ───────────── 3. 실사 사진 ─────────────
FILM_JOB = re.compile(r"\b(actor|actress|director|film|filmmaker|producer|screenwriter|composer|cinematographer|animator|editor|comedian|singer)", re.I)
TAG_QUERIES = {
    "박스오피스": ["movie theater auditorium seats", "cinema box office"], "신작": ["film set camera crew", "cinema camera"],
    "개봉": ["movie theater auditorium seats", "cinema marquee"], "캐스팅": ["film set camera crew", "Hollywood Sign"],
    "제작": ["film set camera crew", "film studio sound stage"], "영화제": ["film festival red carpet", "Palais des Festivals Cannes"],
    "시상식": ["Dolby Theatre Hollywood", "red carpet premiere"], "업계": ["Hollywood film studio lot", "Hollywood Sign"],
    "한국영화": ["Busan Cinema Center", "CGV cinema Korea"], "영화인": ["red carpet premiere", "film set camera crew"],
    "OTT": ["home theater projector", "film set camera crew"], "영화 소식": ["movie theater auditorium seats", "film projector"]}
TITLE, _people = {}, {}


def same(t):
    """같은 사진의 잘라낸 판·번호만 다른 연속 사진은 하나로"""
    t = re.sub(r"\([^)]*(crop|retouch|edit)[^)]*\)", "", t.lower().rsplit(".", 1)[0])
    return re.sub(r"[\W_]+", " ", re.sub(r"[\s_\-(]*\d{1,2}\)?\s*$", "", t.strip())).strip()


def by_recent(cs):
    return sorted(cs, key=lambda c: -max([int(y) for y in re.findall(r"(?<!\d)(?:19|20)\d\d(?!\d)", c["title"])] or [0]))


EVENT = re.compile(r"premiere|red carpet|fan event|photocall|press conference|panel|festival|launch|screening|marquee|theat|cinema|"
                   r"filming|film set|location|shooting|costume|prop|exhibition|display|comic.?con|cinemacon|tour", re.I)
_films = {}
FILM_DESC = re.compile(r"\b(film|movie)\b", re.I)


def _api(host, **q):
    return json.loads(RP.fetch(f"https://{host}/w/api.php?" + urllib.parse.urlencode(dict(q, format="json")), 30))


def norm(x):
    return " " + re.sub(r"[\W_]+", " ", re.sub(r"\s+[-–]\s+", " / zz ", x.lower())).strip() + " "


def wiki_files(title, want):
    """위키백과 문서(설명이 want에 맞는 것만) → 그 문서에 연결된 공용 사진 모음의 파일 제목들.
    이름만 같은 다른 사람·다른 작품 사진이 섞이지 않도록 이름 검색은 쓰지 않음. 문서가 안 맞으면 None"""
    pg = next(iter(_api("en.wikipedia.org", action="query", redirects=1, prop="pageimages|description|pageprops", piprop="name",
                        pilicense="free", ppprop="wikibase_item", titles=title)["query"]["pages"].values()))
    if "missing" in pg or not want.search(pg.get("description", "")):
        return None
    files = ["File:" + pg["pageimage"].replace("_", " ")] if pg.get("pageimage") else []
    q = pg.get("pageprops", {}).get("wikibase_item")
    if q:
        e = _api("www.wikidata.org", action="wbgetentities", ids=q, props="claims|sitelinks", sitefilter="commonswiki")["entities"][q]
        cat = (e.get("sitelinks", {}).get("commonswiki") or {}).get("title", "")
        if not cat.startswith("Category:"):
            c = e.get("claims", {}).get("P373")
            cat = "Category:" + c[0]["mainsnak"]["datavalue"]["value"] if c else ""
        if not cat and files:  # 연결이 빠진 경우: 대표 사진이 같은 이름의 모음에 실제로 들어 있을 때만 사용
            r = _api("commons.wikimedia.org", action="query", prop="categories", titles=files[0], cllimit=100)
            cs = [c["title"] for c in next(iter(r["query"]["pages"].values())).get("categories", [])]
            if any(c == "Category:" + pg["title"] or c.startswith(f"Category:{pg['title']} ") for c in cs):
                cat = "Category:" + pg["title"]
        if cat:
            r = _api("commons.wikimedia.org", action="query", list="categorymembers", cmtitle=cat, cmtype="file|subcat", cmlimit=200)
            subs = [m["title"] for m in r["query"]["categorymembers"] if m["ns"] == 14]
            members = [m["title"] for m in r["query"]["categorymembers"] if m["ns"] != 14]
            for c in [x for x in subs if re.search(r" by (year|event|date)$", x)]:  # "연도별" 묶음은 한 단계 더 열기
                r = _api("commons.wikimedia.org", action="query", list="categorymembers", cmtitle=c, cmtype="subcat", cmlimit=60)
                subs.remove(c); subs += [m["title"] for m in r["query"]["categorymembers"]]
            subs = [x for x in subs if not re.search(r"film|signature|video|audio|family|star on|quotes|poster|logo", x[9:], re.I) or re.search(r"premiere|festival", x, re.I)]
            subs.sort(key=lambda x: -max([int(y) for y in re.findall(r"(?:19|20)\d\d", x)] or [0]))
            for c in subs[:4]:  # 최근 연도·행사 묶음 위주
                r = _api("commons.wikimedia.org", action="query", list="categorymembers", cmtitle=c, cmtype="file", cmlimit=60)
                members += [m["title"] for m in r["query"]["categorymembers"]]
            files += members
    return list(dict.fromkeys(files))


def year(t):
    return max([int(y) for y in re.findall(r"(?<!\d)(?:19|20)\d\d(?!\d)", t)] or [0])


def choose(files, ok, who, n=14):
    """조건에 맞는 파일을 최근 것부터 골라 사진 정보(주소·저작자·라이선스) 받기"""
    out, seen = [], set()
    good = [f for f in files if re.search(r"\.(jpe?g|png|webp)$", f, re.I) and ok(f)]
    for f in good[:1] + sorted(good[1:], key=lambda f: -year(f)):
        if same(f) not in seen:
            seen.add(same(f)); out.append(f)
    res = RP.commons("File:" + "|".join(out[:n])[5:]) if out else []
    order = {f: i for i, f in enumerate(out)}
    return [dict(c, who=who) for c in sorted(res, key=lambda c: order.get(c["title"], 99))]


def film_files(title):
    """그 영화의 시사회·행사·촬영지·전시 사진 (공개 라이선스만. 영화 장면·포스터는 쓰지 않음)"""
    if title not in _films:
        out = []
        try:
            fs = None
            for t in (title, f"{title} (film)"):
                fs = wiki_files(t, FILM_DESC)
                if fs is not None:
                    break
            out = choose(fs or [], lambda f: EVENT.search(f), f"영화 '{title}' 관련 행사·장소")
            if not out and len(norm(title).split()) >= 3:  # 세 단어 이상인 제목만 검색 (짧은 제목은 다른 것과 헷갈림)
                out = [dict(c, who=f"영화 '{title}' 관련 행사·장소") for c in by_recent(RP.commons(f'"{title}"', limit=20))
                       if norm(title) in norm(c["title"]) and EVENT.search(c["title"])]
        except Exception as e:
            log("   영화 사진 검색 실패:", title, str(e)[:60])
        _films[title] = out
    return _films[title]


def person_files(name):
    """위키백과에서 영화인이 맞는지 확인하고, 그 사람 사진 모음에서 이름이 적힌 사진만"""
    if name not in _people:
        out = []
        try:
            fs = wiki_files(name, FILM_JOB)
            if fs is None:
                log(f"   인물 확인 안 됨 → 사진 안 씀: {name}")
            else:
                w = norm(name).split()
                forms = (norm(name), norm(" ".join(w[1:] + w[:1])), norm(" ".join(w[-1:] + w[:-1])))
                lead = fs[:1]
                out = choose(fs, lambda f: f in lead or any(x in norm(f[5:].rsplit(".", 1)[0]) for x in forms), name)
                if len(out) < 4:  # 제목에 이름이 없어도 그 사람 사진 모음에 있는 최근 사진으로 보충 (AI가 한 번 더 확인)
                    have = {c["title"] for c in out}
                    out += [c for c in choose(fs[1:], lambda f: f not in have and year(f) >= 2010, name, 6) if c["title"] not in have]
        except Exception as e:
            log("   인물 사진 검색 실패:", name, str(e)[:60])
        _people[name] = out
    return _people[name]


_hashes = []


def is_dup(path):
    """같은 자리에서 연달아 찍은 거의 똑같은 사진인지"""
    im = Image.open(path).convert("L").resize((9, 8)); px = list(im.getdata())
    h = [px[r * 9 + c] > px[r * 9 + c + 1] for r in range(8) for c in range(8)]
    if any(sum(a != b for a, b in zip(h, o)) <= 14 for o in _hashes):
        return True
    _hashes.append(h); return False


def _download(cands, n, tag, got):
    for c in cands:
        if len(got) >= n or (D.VET_DEADLINE and D.now_kst() > D.VET_DEADLINE):
            return
        if c["title"] in RP.used:
            continue
        p = f"{D.WORK}/img_{tag}_{len(got)}.jpg"
        try:
            RP.download(c["thumb"], p)
            Image.open(p).convert("RGB").save(p, quality=92)
            if is_dup(p):
                RP.used.add(c["title"]); continue
        except Exception as e:
            print("   사진 실패:", e); continue
        RP.used.add(c["title"]); TITLE[p] = (c["title"], c.get("who", ""))
        got.append((p, c["credit"]))


def vet_images(sentence, cands):
    """AI가 사진을 직접 보고 쓸 수 있는 것만 고름 (실패하면 안 씀)"""
    import base64, io, time
    if not cands or not os.environ.get("GEMINI_API_KEY") or D._vet_fail[0] >= 8:
        return []
    if D.VET_DEADLINE and D.now_kst() > D.VET_DEADLINE:
        log("  사진 검수 마감 시간 지남 → 영화 실사 사진 사용"); return []
    time.sleep(max(0, 5 - (time.time() - D._last_vet[0])))
    D._last_vet[0] = time.time()
    parts = [{"text": f"""영화 뉴스 문장: "{sentence}"
아래 사진들 중 이 문장의 배경 화면으로 써도 되는 사진 번호만 골라. 각 사진의 파일 제목도 함께 줄게.
사진은 세로 영상에 맞게 가운데를 잘라낸 모습이야.
반드시 제외: ① 실제 사진이 아닌 것(그림·포스터·만화·3D·밀랍인형·동상·도표·화면 캡처·영화 장면) ② '인물'이라고 표시되지 않았는데 사람 얼굴이 크게 나온 사진 ③ '인물' 사진인데 파일 제목으로 봐서 그 사람이 아니거나, 여러 명이라 누구인지 알기 어렵거나, 얼굴이 잘리거나 안 보이거나 너무 흐린 사진 ④ 문장과 관련 없는 장소·회사 ⑤ 어린 시절 사진, 우스꽝스럽거나 불쾌한 사진, 노출이 심한 사진.
영화 행사·장소라고 표시된 사진은 그 영화와 관련 있으면 사람이 나와도 괜찮아. '인물' 표시가 있고 그 사람이 또렷하게 나온 사진이 가장 좋고, 극장·촬영장·영화제처럼 영화 분위기를 보여주는 실제 사진도 괜찮아. JSON {{"ok": [번호...]}}로만 답해."""}]
    for i, (path, _) in enumerate(cands):
        im = CD.fill(path, 288, 512)  # 영상에 나올 세로 화면 그대로 잘라서 확인
        b = io.BytesIO(); im.save(b, "JPEG", quality=80)
        title, who = TITLE.get(path, ("", ""))
        parts += [{"text": f"사진 {i}: {title}" + ((f" [{who}]" if who.startswith("영화 ") else f" [인물: {who}]") if who else "")},
                  {"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(b.getvalue()).decode()}}]
    try:
        ok = [i for i in D.gemini(parts, D.IMG_SCHEMA, temp=0, timeout=60, prefer_lite=True, max_models=3, attempts=2)["ok"]
              if 0 <= i < len(cands)]
        D._vet_fail[0] = 0
        return ok
    except Exception as e:
        D._vet_fail[0] += 1
        log("  사진 검수 실패 → 영화 실사 사진 사용:", str(e)[:80]); return []


def pick_images(line, tag, n, scene_tag=""):
    """이 문장의 인물 → 영화 행사 → 장소 → 같은 기사의 다른 인물·장소 순서로 모아 검수. 일반 영화 사진은 하나도 없을 때만"""
    late = lambda: D.VET_DEADLINE and D.now_kst() > D.VET_DEADLINE
    if late():
        log("   사진 작업 마감 시간 지남"); return []
    story = line.get("_story", line)
    left = story.get("_left", [])  # 같은 소식에서 검수를 통과했지만 아직 안 쓴 사진
    got, want = [], max(3, min(14, n + 5) - len(left))
    own = [p.strip() for p in line.get("people") or []][:3]
    rest = [p for p in story.get("people", []) if p not in own]
    qs = list(line.get("image_queries") or [])
    jobs = [(person_files, p, 4) for p in own] + [(film_files, f, 3) for f in story.get("films", [])] + \
        [(RP.commons, q, 3) for q in qs] + [(person_files, p, 3) for p in rest] + \
        [(RP.commons, q, 2) for q in story.get("queries", []) if q not in qs]
    for fn, arg, k in jobs:
        if len(got) >= want or late():
            break
        _download(fn(arg), min(want, len(got) + k), tag, got)
    if not got and not left and not late():
        _download(RP.commons(TAG_QUERIES.get(scene_tag, TAG_QUERIES["영화 소식"])[0]), 4, tag, got)
    ok = sorted(D.vet_images(line["text"], got))
    log(f"   사진 후보 {len(got)} → 통과 {len(ok)} → 필요 {n}")
    photos = mix(left + [got[i] for i in ok])
    story["_left"] = photos[n:]
    return photos[:n]


def mix(photos):
    """같은 인물 사진이 연달아 나오지 않게 인물·행사·장소를 번갈아 배치"""
    groups = {}
    for p in photos:
        groups.setdefault(TITLE.get(p[0], ("", ""))[1], []).append(p)
    gs, out = list(groups.values()), []
    while any(gs):
        for g in gs:
            if g:
                out.append(g.pop(0))
    return out


# ───────────── 4. 화면 구성·글 ─────────────
def build_scenes(data, today_label):
    """인사 없이 첫 소식부터 바로 시작"""
    scenes = []
    uniq = lambda xs: list(dict.fromkeys(x.strip() for x in xs if x and x.strip()))
    for s in data["stories"]:
        story = {"films": uniq(s.get("films") or [])[:2],
                 "people": uniq(p for l in s["lines"] for p in l.get("people") or []),
                 "queries": uniq(q for l in s["lines"] for q in l.get("image_queries") or [])}
        scenes.append({"tag": s["tag"], "title": s["title"].replace("\\n", "\n"), "lines": [dict(l, _story=story) for l in s["lines"]]})
    scenes.append({"tag": "영화 소식", "title": "내일 아침 9시에\n또 만나요",
                   "lines": [{"text": "내일 아침 새 영화 소식으로 올게요.", "image_queries": None}]})
    return scenes


NUMS = "①②③④⑤⑥⑦⑧"
FOOT = ["※ 해외 영화 전문지와 국내 언론 기사를 바탕으로 AI가 자동 정리했습니다. 자세한 내용은 원문 기사를 확인해 주세요.",
        "사진: Wikimedia Commons (화면 아래 저작자·라이선스 표기)", ""]


def _t(s):
    return s["title"].replace("\\n", " ").replace("\n", " ")


def make_caption(data, date_label):
    lines = [f"🎬 {date_label} 전세계 영화 소식, 핵심만 빠르게", ""]
    lines += [f"{NUMS[i]} {_t(s)}" for i, s in enumerate(data["stories"])]
    return "\n".join(lines + [""] + FOOT + ["#영화소식 #영화뉴스 #영화추천 #박스오피스 #할리우드"])[:2100]


def make_carousel_caption(data, date_label):
    st = data["stories"][:5]
    lines = [f"🎞️ {date_label} 영화 소식 한눈에 보기", f"옆으로 넘기면서 오늘의 영화계 소식 {len(st)}가지를 확인하세요 👉", ""]
    lines += [f"{NUMS[i]} [{s['tag']}] {_t(s)}" for i, s in enumerate(st)]
    lines += ["", "🎬 1분 영상 요약은 릴스 탭에서 볼 수 있어요. 매일 아침 9시에 올라옵니다.", ""]
    return "\n".join(lines + FOOT + ["#영화소식 #영화뉴스 #영화계소식 #카드뉴스 #영화스타그램"])[:2100]


def posted_today():
    r = D.ig("GET", f"{os.environ['IG_USER_ID']}/media", {"fields": "timestamp,caption,media_type", "limit": 10})
    today, out = D.now_kst().date(), {"reel": False, "carousel": False}
    for m in r.get("data", []):
        t = dt.datetime.strptime(m["timestamp"], "%Y-%m-%dT%H:%M:%S%z").astimezone(D.KST)
        if t.date() == today and "영화 소식" in (m.get("caption") or ""):
            out["carousel" if m.get("media_type") == "CAROUSEL_ALBUM" else "reel"] = True
    return out


for f in (fetch_news, check_freshness, write_script, fallback_script, vet_images, pick_images, build_scenes,
          make_caption, make_carousel_caption, posted_today):
    setattr(D, f.__name__, f)

if __name__ == "__main__":
    try:
        D.main()
    finally:
        os.makedirs("logs", exist_ok=True)
        open(f"logs/{D.now_kst():%Y%m%d_%H%M%S}.log", "w", encoding="utf-8").write("\n".join(D.LOG))
