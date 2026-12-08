"""Official sites ke recruitment links dhundhta hai aur data/vacancies.json me nayi entries jodta hai."""
import datetime as dt, hashlib, json, os, re
from urllib.parse import urljoin
import requests, urllib3
from bs4 import BeautifulSoup

urllib3.disable_warnings()
ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data")
KEY = re.compile(r"recruit|vacanc|advertis|notification|bharti|online appl|apply|भर्ती|विज्ञापन|रिक्ति|अधिसूचना|आवेदन", re.I)
REL = re.compile(r"account|audit|clerk|assistant|cashier|commerce|b\.?com|graduate|tax|finance|cooperative|revenue|treasury|लेखा|सहायक|लिपिक|स्नातक|कोषागार|सहकारी|राजस्व", re.I)


def fetch(url):
    h = {"User-Agent": "Mozilla/5.0 (compatible; BiharJobTracker/1.0)"}
    try:
        r = requests.get(url, headers=h, timeout=30)
    except requests.exceptions.SSLError:  # kai sarkari sites ka certificate kharab hota hai
        r = requests.get(url, headers=h, timeout=30, verify=False)
    r.raise_for_status()
    r.encoding = r.apparent_encoding
    return r.text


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
    first_run = not os.path.exists(vf)
    old = [] if first_run else json.load(open(vf, encoding="utf-8"))
    seen = {v["id"] for v in old}
    today = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
    new, status = [], []
    for s in json.load(open(os.path.join(ROOT, "sources.json"), encoding="utf-8")):
        try:
            soup = BeautifulSoup(fetch(s["url"]), "html.parser")
            n = 0
            for a in soup.find_all("a", href=True):
                text = " ".join(a.get_text().split())[:200]
                href = urljoin(s["url"], a["href"])
                if not href.startswith("http") or len(text) < 6:
                    continue
                if not (KEY.search(text) or (href.lower().endswith(".pdf") and KEY.search(href))):
                    continue
                i = hashlib.sha1(href.encode()).hexdigest()[:16]
                if i in seen:
                    continue
                seen.add(i)
                n += 1
                new.append({"id": i, "title": text, "url": href, "source": s["name"],
                            "first_seen": today, "seed": first_run, "relevant": bool(REL.search(text))})
            status.append({"source": s["name"], "ok": True, "new": n})
        except Exception as e:
            status.append({"source": s["name"], "ok": False, "error": str(e)[:120]})
    json.dump((new + old)[:3000], open(vf, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump({"updated": dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes"), "sources": status},
              open(os.path.join(DATA, "status.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    if not first_run:
        notify(new)
    print(f"{len(new)} naye links mile")


if __name__ == "__main__":
    main()
