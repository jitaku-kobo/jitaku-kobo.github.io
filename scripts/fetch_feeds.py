"""note（と YouTube）の新着を取ってきて data/feed.json に書く。
GitHub Actions が毎日実行する。手元でも python scripts/fetch_feeds.py で動く。"""
import json, re, urllib.request, xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

NOTE_RSS = "https://note.com/lively_dill985/rss"
# YouTube のチャンネルID（UC で始まる）を入れると、動画の新着も載る。空なら載せない。
YOUTUBE_CHANNEL_ID = "UCeknjYDUOHBUVGiIGR7lMFg"
MAX_ITEMS = 12
UA = {"User-Agent": "Mozilla/5.0 (homepage feed fetcher)"}

def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
        return r.read()

def note_items():
    root = ET.fromstring(get(NOTE_RSS))
    ns = {"media": "http://search.yahoo.com/mrss/"}
    out = []
    for it in root.iter("item"):
        thumb = it.find("media:thumbnail", ns)
        out.append({
            "src": "note",
            "title": it.findtext("title", "").strip(),
            "url": it.findtext("link", "").strip(),
            "date": parsedate_to_datetime(it.findtext("pubDate")).astimezone(timezone.utc).isoformat(),
            "thumb": thumb.text.strip() if thumb is not None and thumb.text else "",
        })
    return out

def youtube_items():
    if not YOUTUBE_CHANNEL_ID:
        return []
    root = ET.fromstring(get(f"https://www.youtube.com/feeds/videos.xml?channel_id={YOUTUBE_CHANNEL_ID}"))
    ns = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}
    out = []
    for e in root.findall("a:entry", ns):
        vid = e.findtext("yt:videoId", "", ns)
        out.append({
            "src": "youtube",
            "title": e.findtext("a:title", "", ns),
            "url": f"https://www.youtube.com/watch?v={vid}",
            "date": e.findtext("a:published", "", ns),
            "thumb": f"https://i.ytimg.com/vi/{vid}/mqdefault.jpg",
        })
    return out

def main():
    path = Path(__file__).resolve().parent.parent / "data" / "feed.json"
    old = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"items": []}
    items = []
    for fn in (note_items, youtube_items):
        try:
            items += fn()
        except Exception as ex:  # 片方が落ちても、前回の分を残す
            print("skip", fn.__name__, ex)
            items += [i for i in old["items"] if i["src"] == fn.__name__.split("_")[0]]
    items.sort(key=lambda i: i["date"], reverse=True)
    items = items[:MAX_ITEMS]
    if items == old.get("items"):
        print("変化なし"); return
    path.write_text(json.dumps({"updated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                "items": items}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(items)} 件を書き込み")

if __name__ == "__main__":
    main()
