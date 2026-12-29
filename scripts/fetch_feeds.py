"""note（と YouTube）の新着を取ってきて data/feed.json に書く。
GitHub Actions が毎日実行する。手元でも python scripts/fetch_feeds.py で動く。"""
import json, re, time, urllib.error, urllib.request, xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

NOTE_RSS = "https://note.com/lively_dill985/rss"
# YouTube のチャンネルID（UC で始まる）を入れると、動画の新着も載る。空なら載せない。
YOUTUBE_CHANNEL_ID = "UCeknjYDUOHBUVGiIGR7lMFg"
MAX_PER_SRC = 6  # note と YouTube それぞれの件数（片方が増えても、もう片方を押し出さない）
UA = {"User-Agent": "Mozilla/5.0 (homepage feed fetcher)"}

def get(url, tries=4):
    """一時的なエラー（503 など）は、間を空けて取り直す"""
    for n in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
                return r.read()
        except Exception as ex:
            if n == tries - 1:
                raise
            print("retry", ex)
            time.sleep(10 * (n + 1))

def alive(item):
    """削除・非公開になった動画は、サムネイルが 404 になる。はっきり 404 のときだけ外す"""
    if item["src"] != "youtube":
        return True
    try:
        get(item["thumb"], tries=1)
    except urllib.error.HTTPError as ex:
        return ex.code != 404
    except Exception:
        pass
    return True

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
    # ショートは載せない。UULF〜 は通常動画だけの一覧。取れなければ全部の一覧からショートを除く
    base = "https://www.youtube.com/feeds/videos.xml?"
    try:
        xml = get(base + "playlist_id=UULF" + YOUTUBE_CHANNEL_ID[2:])
    except Exception as ex:
        print("通常動画の一覧が取れない", ex)
        xml = get(base + "channel_id=" + YOUTUBE_CHANNEL_ID)
    root = ET.fromstring(xml)
    ns = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}
    out = []
    for e in root.findall("a:entry", ns):
        link = e.find("a:link", ns)
        if link is not None and "/shorts/" in link.get("href", ""):
            continue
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
            got = fn()
        except Exception as ex:  # 片方が落ちても、前回の分を残す
            print("skip", fn.__name__, ex)
            got = [i for i in old["items"] if i["src"] == fn.__name__.split("_")[0]]
        got.sort(key=lambda i: i["date"], reverse=True)
        items += [i for i in got[:MAX_PER_SRC + 4] if alive(i)][:MAX_PER_SRC]
    items.sort(key=lambda i: i["date"], reverse=True)
    if items == old.get("items"):
        print("変化なし"); return
    path.write_text(json.dumps({"updated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                "items": items}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(items)} 件を書き込み")

if __name__ == "__main__":
    main()
