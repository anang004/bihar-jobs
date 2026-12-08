"""Sites se bharti PDF dhundhta hai, Claude se padhwata hai, data/vacancies.json banata hai."""
import datetime as dt, hashlib, io, json, os, re
from urllib.parse import urljoin
import requests, urllib3
from bs4 import BeautifulSoup
from pypdf import PdfReader

urllib3.disable_warnings()
ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data")
KEY = re.compile(r"recruit|vacanc|advertis|notification|bharti|online appl|apply|भर्ती|विज्ञापन|रिक्ति|अधिसूचना|आवेदन", re.I)
LIST = re.compile(r"advertis|recruit|vacanc|career|भर्ती|विज्ञापन|रिक्ति", re.I)
API = os.getenv("ANTHROPIC_API_KEY")
MAXN = 25  # ek run me max kitne PDF padhne hain (kharch par kaabu)
PROMPT = """Below is text of an Indian government notice. Reply with ONE JSON object only, no other text:
{"is_vacancy": true if it is a job recruitment advertisement (false for results, admit cards, fake-news rebuttals, corrections, date extensions),
 "department": str, "location": "state/city of the job or ''", "job_type": "government|contract|private" (contract/outsourced/sanvida => contract),
 "last_date": "YYYY-MM-DD" or null, "age_cutoff": "YYYY-MM-DD" date on which age is reckoned, or null, "apply_url": str or null,
 "posts": [{"name": str, "vacancies": int or null,
   "qual_level": "10th|12th|diploma|graduate|postgraduate|professional|other|unknown" (minimum required; any-stream graduate = graduate),
   "qual_discipline": "any|commerce|other|unknown" (any = any stream; commerce = B.Com/accounts/commerce accepted; other = engineering/law/medical/etc only),
   "age_min": int or null, "age_max_ur": int or null (general male), "age_max_obc": int or null (OBC/BC/EBC male)}]}
Notice text:
"""


def fetch(url):
    h = {"User-Agent": "Mozilla/5.0 (compatible; BiharJobTracker/1.0)"}
    try:
        r = requests.get(url, headers=h, timeout=40)
    except requests.exceptions.SSLError:  # kai sarkari sites ka certificate kharab hota hai
        r = requests.get(url, headers=h, timeout=40, verify=False)
    r.raise_for_status()
    return r


def page_links(url):
    r = fetch(url)
    r.encoding = r.apparent_encoding
    for a in BeautifulSoup(r.text, "html.parser").find_all("a", href=True):
        h = urljoin(url, a["href"]).split("#")[0]
        if h.startswith("http"):
            yield " ".join(a.get_text().split())[:200], h


def is_pdf(u):
    return u.lower().split("?")[0].endswith(".pdf")


def extract(pdf_bytes):
    text = "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(pdf_bytes)).pages[:8])[:14000]
    r = requests.post("https://api.anthropic.com/v1/messages", timeout=120,
                      headers={"x-api-key": API, "anthropic-version": "2023-06-01"},
                      json={"model": "claude-haiku-5-5", "max_tokens": 1800,
                            "messages": [{"role": "user", "content": PROMPT + text}]})
    r.raise_for_status()
    t = r.json()["content"][0]["text"]
    return json.loads(t[t.index("{"): t.rindex("}") + 1])


def notify(items):
    tok, chat = os.getenv("TELEGRAM_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if not (tok and chat):
        return
    for v in items[:20]:
        requests.post(f"https://api.telegram.org/bot{tok}/sendMessage", timeout=20,
                      data={"chat_id": chat, "text": f"🆕 {v['source']}: {v['title']}\n{v['url']}"})


def main():
    os.makedirs(DATA, exist_ok=True)
    vf = os.path.join(DATA, "vacancies.json")
    first = not os.path.exists(vf)
    items = [] if first else json.load(open(vf, encoding="utf-8"))
    seen = {v["id"] for v in items}
    today = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
    new, status = [], []

    def add(text, href, src):
        i = hashlib.sha1(href.encode()).hexdigest()[:16]
        if i in seen:
            return 0
        seen.add(i)
        new.append({"id": i, "title": text or href.rsplit("/", 1)[-1], "url": href, "source": src,
                    "first_seen": today, "seed": first})
        return 1

    for s in json.load(open(os.path.join(ROOT, "sources.json"), encoding="utf-8")):
        try:
            n = pages = 0
            for t, h in page_links(s["url"]):
                if len(t) < 6 or not (KEY.search(t) or (is_pdf(h) and KEY.search(h))):
                    continue
                if is_pdf(h):
                    n += add(t, h, s["name"])
                elif LIST.search(t) and pages < 3:  # "Advertisements" jaise page ke andar ke PDF
                    pages += 1
                    try:
                        for t2, h2 in page_links(h):
                            if is_pdf(h2):
                                n += add(t2, h2, s["name"])
                    except Exception:
                        pass
            status.append({"source": s["name"], "ok": True, "new": n})
        except Exception as e:
            status.append({"source": s["name"], "ok": False, "error": str(e)[:120]})

    items = new + items
    if API:
        done = 0
        for v in items:
            if done >= MAXN:
                break
            if v.get("notice") or v.get("tries", 0) >= 2 or not is_pdf(v["url"]):
                continue
            done += 1
            v["tries"] = v.get("tries", 0) + 1
            try:
                v["notice"] = extract(fetch(v["url"]).content)
                v.pop("error", None)
            except Exception as e:
                v["error"] = str(e)[:100]
    json.dump(items[:3000], open(vf, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump({"updated": dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes"), "api": bool(API),
               "sources": status}, open(os.path.join(DATA, "status.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    if not first:
        notify(new)
    print(f"{len(new)} naye PDF mile")


if __name__ == "__main__":
    main()
