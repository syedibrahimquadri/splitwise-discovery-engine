"""Discovery engine collectors: public, logged-out sources only.

Every record is written as one JSON line with the same fields:
  id, source, app, url, date, text, title, rating, context, query
Author names are never stored (only a short salted hash, to count unique voices).

Usage:  python collect.py <playstore|appstore|reddit|youtube|all> <out_dir>
Author: Syed Ibrahim Quadri
"""
import hashlib, json, os, sys, time, re
from datetime import datetime, timezone

import requests

UA = {"User-Agent": "discovery-research-script/0.1 (academic project)"}

APPS = {
    "splitwise": {"play": "com.Splitwise.SplitwiseMobile", "ios": "458023433"},
    "googlepay": {"play": "com.google.android.apps.nbu.paisa.user", "ios": "1193357041"},
    "phonepe":   {"play": "com.phonepe.app", "ios": "1170055821"},
}
# Google Pay / PhonePe are payment apps: keep only reviews about splitting/group money.
SPLIT_RE = re.compile(
    r"\bsplit|splitwise|group (?:expense|bill|payment)|\bowe[sd]?\b|settle|friends? (?:paid|pay)|"
    r"bill (?:with|among)|share(?:d)? (?:the )?(?:bill|expense|cost)|request money|collect money|"
    r"flatmate|roommate|room ?mate|trip expense|hisaab|hisab|udhar|udhaar",
    re.I)

REDDIT_SUBS = [
    "india", "indiasocial", "IndianPersonalFinance", "personalfinanceindia", "IndiaInvestments",
    "bangalore", "mumbai", "delhi", "pune", "hyderabad", "chennai", "kolkata", "gurgaon", "noida",
    "developersIndia", "Btechtards", "Indian_Academia", "JEENEETards", "IndiaTravel", "travelindia",
    "IndianRoommates", "AskIndia", "TwoXIndia", "IndianWorkplace", "CreditCardsIndia", "india_startups",
]
REDDIT_QUERIES = [
    "splitwise", "split expenses friends", "split bill friends", "friend owes me money",
    "flatmate rent split", "roommate owes", "trip expenses split", "gpay split", "phonepe split",
    "settle up friends", "asking friends for money back", "hisaab friends",
]
YT_QUERIES = [
    "splitwise app review india", "how to split expenses with friends india", "splitwise tutorial hindi",
    "flatmate expenses split india", "trip expenses split friends india", "google pay split bill",
    "phonepe split expense", "friends not returning money india", "roommate money problems india",
    "goa trip budget friends split",
]

_SALT = os.environ.get("HASH_SALT", "nl-discovery")


def h(x):
    return hashlib.sha256((_SALT + str(x)).encode()).hexdigest()[:12]


def write(out_dir, name, rows):
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, name + ".jsonl")
    seen, n = set(), 0
    with open(path, "w") as f:
        for r in rows:
            if not r.get("text") or r["id"] in seen:
                continue
            seen.add(r["id"]); n += 1
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"{name}: {n} rows -> {path}", flush=True)
    return n


def iso(ts):
    if isinstance(ts, (int, float)):
        return datetime.fromtimestamp(ts, timezone.utc).isoformat()
    return ts.isoformat() if hasattr(ts, "isoformat") else str(ts)


# ---------------- Play Store ----------------
def playstore(out_dir, only=None):
    from google_play_scraper import reviews, Sort
    for app, ids in APPS.items():
        if only and app not in only:
            continue
        cap = 20000 if app == "splitwise" else 40000  # payment apps: pull wide then filter
        rows, token, scanned = [], None, 0
        while scanned < cap:
            batch, token = reviews(ids["play"], lang="en", country="in", sort=Sort.NEWEST,
                                   count=200, continuation_token=token)
            if not batch:
                break
            scanned += len(batch)
            for r in batch:
                txt = r.get("content") or ""
                if app != "splitwise" and not SPLIT_RE.search(txt):
                    continue
                rows.append({"id": "ps_" + r["reviewId"], "source": "playstore", "app": app,
                             "url": f"https://play.google.com/store/apps/details?id={ids['play']}",
                             "date": iso(r["at"]), "text": txt, "title": "", "rating": r["score"],
                             "thumbs": r.get("thumbsUpCount", 0), "context": "", "query": "",
                             "author": h(r.get("userName"))})
            if token is None or token.token is None:
                break
            time.sleep(0.5)
        print(f"{app}: scanned {scanned} reviews", flush=True)
        write(out_dir, f"playstore_{app}", rows)


# ---------------- App Store (public RSS, max 10 pages x 50) ----------------
def appstore(out_dir):
    for app, ids in APPS.items():
        rows = []
        for page in range(1, 11):
            url = (f"https://itunes.apple.com/in/rss/customerreviews/page={page}/id={ids['ios']}"
                   f"/sortby=mostrecent/json")
            r = requests.get(url, headers=UA, timeout=30)
            if r.status_code != 200:
                break
            entries = r.json().get("feed", {}).get("entry", [])
            if isinstance(entries, dict):
                entries = [entries]
            entries = [e for e in entries if "im:rating" in e]
            if not entries:
                break
            for e in entries:
                txt = e["content"]["label"]; title = e["title"]["label"]
                if app != "splitwise" and not SPLIT_RE.search(title + " " + txt):
                    continue
                rows.append({"id": "as_" + e["id"]["label"], "source": "appstore", "app": app,
                             "url": f"https://apps.apple.com/in/app/id{ids['ios']}",
                             "date": e["updated"]["label"], "text": txt, "title": title,
                             "rating": int(e["im:rating"]["label"]), "context": "", "query": "",
                             "author": h(e["author"]["name"]["label"])})
            time.sleep(1)
        write(out_dir, f"appstore_{app}", rows)


# ---------------- Reddit (Pullpush archive + public search JSON) ----------------
def _pullpush(kind, q, sub):
    url = f"https://api.pullpush.io/reddit/search/{kind}/"
    try:
        r = requests.get(url, params={"q": q, "subreddit": sub, "size": 100}, headers=UA, timeout=40)
        return r.json().get("data", []) if r.status_code == 200 else []
    except Exception:
        return []


def _reddit_search(q):
    out, after = [], None
    for _ in range(3):
        try:
            r = requests.get("https://www.reddit.com/search.json",
                             params={"q": q, "limit": 100, "after": after, "sort": "relevance", "t": "all"},
                             headers=UA, timeout=30)
            if r.status_code != 200:
                break
            d = r.json()["data"]
        except Exception:
            break
        out += [c["data"] for c in d["children"]]
        after = d.get("after")
        if not after:
            break
        time.sleep(2)
    return out


def _pullpush_comments(post_id, limit=300):
    try:
        r = requests.get("https://api.pullpush.io/reddit/search/comment/",
                         params={"link_id": post_id, "size": 100}, headers=UA, timeout=40)
        return r.json().get("data", [])[:limit] if r.status_code == 200 else []
    except Exception:
        return []


def _reddit_comments(permalink, limit=200):
    """reddit.com JSON (often 403 from cloud IPs); Pullpush is the fallback."""
    try:
        r = requests.get(f"https://www.reddit.com{permalink}.json", params={"limit": limit},
                         headers=UA, timeout=30)
        if r.status_code != 200:
            return []
        out, stack = [], [c for c in r.json()[1]["data"]["children"]]
        while stack:
            c = stack.pop()
            if c.get("kind") != "t1":
                continue
            out.append(c["data"])
            rep = c["data"].get("replies")
            if isinstance(rep, dict):
                stack += rep["data"]["children"]
        return out
    except Exception:
        return []


def reddit(out_dir):
    india = {s.lower() for s in REDDIT_SUBS}
    posts = {}
    for q in REDDIT_QUERIES:
        for p in _reddit_search(q + " india" if "india" not in q else q):
            if p.get("subreddit", "").lower() in india:
                p["_q"] = q; posts[p["id"]] = p
        for sub in REDDIT_SUBS:
            for p in _pullpush("submission", q, sub):
                p["_q"] = q; posts.setdefault(p["id"], p)
            time.sleep(0.3)
    print(f"reddit candidate posts: {len(posts)}", flush=True)
    rows = []
    for p in posts.values():
        title, body = p.get("title", ""), p.get("selftext", "") or ""
        if body in ("[removed]", "[deleted]"):
            body = ""
        url = "https://www.reddit.com" + p.get("permalink", f"/comments/{p['id']}")
        rows.append({"id": "rd_" + p["id"], "source": "reddit", "app": "", "url": url,
                     "date": iso(p.get("created_utc", 0)), "text": (title + "\n\n" + body).strip(),
                     "title": title, "rating": None, "score": p.get("score"),
                     "context": "r/" + p.get("subreddit", ""), "query": p["_q"],
                     "author": h(p.get("author"))})
    # comments only for posts that look on-topic, to keep volume relevant
    topical = [p for p in posts.values()
               if SPLIT_RE.search(p.get("title", "") + " " + (p.get("selftext") or ""))
               and p.get("num_comments", 0) > 0]
    print(f"reddit topical posts for comments: {len(topical)}", flush=True)
    for p in topical:
        comments = _reddit_comments(p.get("permalink", f"/comments/{p['id']}")) or _pullpush_comments(p["id"])
        for c in comments:
            if not c.get("permalink"):
                c["permalink"] = f"{p.get('permalink', '/comments/' + p['id'])}{c.get('id','')}/"
            body = c.get("body", "")
            if body in ("[removed]", "[deleted]") or len(body) < 25:
                continue
            rows.append({"id": "rc_" + c["id"], "source": "reddit_comment", "app": "",
                         "url": "https://www.reddit.com" + c.get("permalink", ""),
                         "date": iso(c.get("created_utc", 0)), "text": body,
                         "title": "", "rating": None, "score": c.get("score"),
                         "context": f"r/{p.get('subreddit','')} | post: {p.get('title','')}",
                         "query": p["_q"], "author": h(c.get("author"))})
        time.sleep(1.2)
    write(out_dir, "reddit", rows)


# ---------------- YouTube comments (logged-out public pages) ----------------
def youtube(out_dir, per_query=12, per_video=400):
    import yt_dlp
    from youtube_comment_downloader import YoutubeCommentDownloader, SORT_BY_POPULAR
    dl = YoutubeCommentDownloader()
    vids = {}
    with yt_dlp.YoutubeDL({"quiet": True, "extract_flat": True, "skip_download": True}) as y:
        for q in YT_QUERIES:
            try:
                res = y.extract_info(f"ytsearch{per_query}:{q}", download=False)
            except Exception as e:
                print("yt search failed", q, e); continue
            for e in res.get("entries", []):
                vids.setdefault(e["id"], {"title": e.get("title", ""), "q": q})
    print(f"youtube videos: {len(vids)}", flush=True)
    rows = []
    for vid, meta in vids.items():
        try:
            for i, c in enumerate(dl.get_comments_from_url(f"https://www.youtube.com/watch?v={vid}",
                                                           sort_by=SORT_BY_POPULAR)):
                if i >= per_video:
                    break
                if len(c.get("text", "")) < 20:
                    continue
                rows.append({"id": "yt_" + c["cid"], "source": "youtube", "app": "",
                             "url": f"https://www.youtube.com/watch?v={vid}&lc={c['cid']}",
                             "date": "", "date_text": c.get("time", ""), "text": c["text"],
                             "title": "", "rating": None, "score": c.get("votes"),
                             "context": "video: " + meta["title"], "query": meta["q"],
                             "author": h(c.get("author"))})
        except Exception as e:
            print("yt comments failed", vid, e)
        time.sleep(1)
    write(out_dir, "youtube", rows)


# ---------------- YouTube via official Data API v3 (key in env YT_API_KEY, never saved) ----------------
def youtube_api(out_dir, per_query=15, per_video=300):
    key = os.environ["YT_API_KEY"]
    base = "https://www.googleapis.com/youtube/v3/"
    vids = {}
    for q in YT_QUERIES:
        r = requests.get(base + "search", params={"key": key, "q": q, "part": "snippet", "type": "video",
                         "maxResults": per_query, "regionCode": "IN", "relevanceLanguage": "en"}, timeout=30)
        if r.status_code != 200:
            print("search failed", q, r.status_code, r.text[:200], flush=True); continue
        for it in r.json().get("items", []):
            vids.setdefault(it["id"]["videoId"], {"title": it["snippet"]["title"], "q": q})
    print(f"youtube videos: {len(vids)}", flush=True)
    rows = []
    for vid, meta in vids.items():
        token, n = None, 0
        while n < per_video:
            r = requests.get(base + "commentThreads", params={"key": key, "videoId": vid, "part": "snippet,replies",
                             "maxResults": 100, "order": "relevance", "textFormat": "plainText",
                             "pageToken": token}, timeout=30)
            if r.status_code != 200:
                break  # comments disabled etc.
            d = r.json()
            for th in d.get("items", []):
                cs = [th["snippet"]["topLevelComment"]] + th.get("replies", {}).get("comments", [])
                for c in cs:
                    s = c["snippet"]; txt = s.get("textDisplay", "")
                    if len(txt) < 20:
                        continue
                    n += 1
                    rows.append({"id": "yt_" + c["id"], "source": "youtube", "app": "",
                                 "url": f"https://www.youtube.com/watch?v={vid}&lc={c['id']}",
                                 "date": s.get("publishedAt", ""), "text": txt, "title": "", "rating": None,
                                 "score": s.get("likeCount"), "context": "video: " + meta["title"],
                                 "query": meta["q"], "author": h(s.get("authorDisplayName"))})
            token = d.get("nextPageToken")
            if not token:
                break
    write(out_dir, "youtube", rows)


if __name__ == "__main__":
    what, out = sys.argv[1], sys.argv[2]
    fns = {"youtube_api": lambda o: youtube_api(o), "playstore": playstore, "playstore_payments": lambda o: playstore(o, ["googlepay", "phonepe"]), "appstore": appstore, "reddit": reddit, "youtube": youtube}
    for name in (["playstore", "appstore", "reddit", "youtube"] if what == "all" else [what]):
        try:
            fns[name](out)
        except Exception as e:
            print(f"{name} FAILED: {e}", flush=True)
