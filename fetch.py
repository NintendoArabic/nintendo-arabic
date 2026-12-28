import json, os, re, html, time, urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

FEEDS = {
    "Nintendo UK": "https://www.nintendo.com/en-gb/news.xml",
    "Nintendo of America (YouTube)": "https://www.youtube.com/feeds/videos.xml?channel_id=UCGIY_O-8vW4rfX98KlMkvRg",
}
KEY = os.environ["GEMINI_API_KEY"]
MODELS = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]
A = "{http://www.w3.org/2005/Atom}"

def get(url, data=None, headers={}):
    req = urllib.request.Request(url, data, {"User-Agent": "Mozilla/5.0", **headers})
    return urllib.request.urlopen(req, timeout=120).read()

def clean(s):
    return html.unescape(re.sub("<[^>]+>", " ", s or "")).strip()[:600]

def read(name, url):
    root = ET.fromstring(get(url))
    for i in root.iter("item"):
        yield dict(source=name, original=clean(i.findtext("title")), text=clean(i.findtext("description")),
                   link=i.findtext("link"), date=parsedate_to_datetime(i.findtext("pubDate")).isoformat())
    for e in root.iter(A + "entry"):
        yield dict(source=name, original=clean(e.findtext(A + "title")), text="",
                   link=e.find(A + "link").get("href"), date=e.findtext(A + "published"))

def translate(items):
    prompt = ("ترجم أخبار نينتدو التالية إلى العربية. أبقِ أسماء الألعاب والأجهزة بالإنجليزية ولا تضف معلومات. "
              "أعد مصفوفة JSON بنفس العدد والترتيب، كل عنصر فيه title و summary (فارغ إن لم يوجد نص).\n"
              + json.dumps([{"title": n["original"], "text": n["text"]} for n in items]))
    body = {"contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json"}}
    for attempt in range(4):
        model = MODELS[attempt % 2]
        try:
            res = json.loads(get(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                                 json.dumps(body).encode(), {"x-goog-api-key": KEY, "Content-Type": "application/json"}))
            out = json.loads(res["candidates"][0]["content"]["parts"][0]["text"])
            assert len(out) == len(items)
            return out
        except Exception as e:
            print("translation failed:", model, e)
            time.sleep(20 * (attempt + 1))
    return []

old = json.load(open("news.json", encoding="utf-8"))
seen = {n["link"] for n in old}
new, ok = [], 0
for name, url in FEEDS.items():
    try:
        found = list(read(name, url))[:10]
        print(name, "found", len(found))
        new += [n for n in found if n["link"] not in seen]
        ok += 1
    except Exception as e:
        print("feed failed:", name, e)

new = new[:20]
if new:
    for n, t in zip(new, translate(new)):
        old.append({**{k: n[k] for k in ("source", "original", "link", "date")},
                    "title": t["title"], "summary": t.get("summary", "")})
    print("saved total:", len(old))

old.sort(key=lambda n: n["date"], reverse=True)
json.dump(old[:200], open("news.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
if not ok:
    raise SystemExit("all feeds failed")
