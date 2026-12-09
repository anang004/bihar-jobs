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


MON = {m: i for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}
DATE = r"(\d{1,2})[\s./-]+(\d{1,2}|[A-Za-z]{3,9})[\s./,-]+(\d{4})"


def pdf_text(b):
    return "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(b)).pages[:8])[:14000]


def _d(m):
    try:
        mo = int(m.group(2)) if m.group(2).isdigit() else MON[m.group(2)[:3].lower()]
        return dt.date(int(m.group(3)), mo, int(m.group(1))).isoformat()
    except Exception:
        return None


def parse_rules(text, title, source):
    """Free mode: bina AI ke, shabdon ke pattern se details nikalta hai (kam sateek, par muft)."""
    t = " ".join(text.split())
    low = t.lower()
    if len(t) < 200 or not re.search(r"vacanc|recruit|advertis|भर्ती|रिक्ति", low) or not re.search(r"qualification|age|योग्यता|आयु", low) \
            or re.search(r"admit card|answer key|result|fake news|corrigendum|merit list|revised|extension", low[:500] + " " + title.lower()):
        return {"is_vacancy": False, "method": "rules"}
    ld = None
    for m in re.finditer(r"last date.{0,120}?" + DATE, t, re.I):
        ld = _d(m) or ld
    m = re.search(r"(?:as on|as of|reckoned (?:as )?on|calculated (?:as )?on)[^0-9]{0,30}" + DATE, t, re.I)
    cut = _d(m) if m else None

    def num(pat):
        m = re.search("(?:" + pat + r")[^0-9]{0,40}(\d{2})\b", t, re.I)
        v = int(m.group(1)) if m else None
        return v if v and 18 <= v <= 65 else None

    m = re.search(r"qualification|योग्यता", low)
    w = low[m.start(): m.start() + 500] if m else low[:1500]
    if re.search(r"post.?graduat|master", w): lvl = "postgraduate"
    elif re.search(r"graduat|bachelor|degree", w): lvl = "graduate"
    elif re.search(r"intermediate|12th|10\+2|higher secondary", w): lvl = "12th"
    elif re.search(r"matric|10th|secondary", w): lvl = "10th"
    else: lvl = "unknown"
    if re.search(r"engineer|b\.?tech|llb|mbbs|nursing|agricultur|pharma|b\.?ed\b", w): disc = "other"
    elif re.search(r"commerce|b\.?com|accountan", w): disc = "commerce"
    elif re.search(r"any (stream|discipline|subject|faculty)|any recogni[sz]ed|recogni[sz]ed university|graduate in any", w): disc = "any"
    else: disc = "unknown"
    nm = re.search(r"(?:post of|recruitment (?:for|of|to)(?: the)?)\s+([A-Za-z][A-Za-z ()&/,-]{4,70})", t, re.I)
    nv = re.search(r"(\d[\d,]*)\s+(?:vacanc|posts)", low)
    url = re.search(r"https?://[^\s)>,]+", t)
    return {"is_vacancy": True, "method": "rules", "department": source,
            "location": "Bihar" if re.search(r"bihar|patna", low) else "",
            "job_type": "contract" if re.search(r"contract|sanvida|संविदा|outsourc|ad.?hoc", low) else "government",
            "last_date": ld, "age_cutoff": cut, "apply_url": url.group(0).rstrip(".") if url and not is_pdf(url.group(0)) else None,
            "posts": [{"name": re.sub(r"^post of ", "", nm.group(1).strip(" ,-"), flags=re.I) if nm else title,
                       "vacancies": int(nv.group(1).replace(",", "")) if nv else None,
                       "qual_level": lvl, "qual_discipline": disc,
                       "age_min": num(r"minimum age|min\.? age|न्यूनतम आयु"),
                       "age_max_ur": num(r"maximum age|max\.? age|upper age limit|अधिकतम आयु"),
                       "age_max_obc": num(r"\b(?:obc|e?bc|backward class\w*)\b")}]}


def extract(text):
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
    done, cap = 0, (MAXN if API else 80)
    for v in items:
        if done >= cap:
            break
        if v.get("notice") or v.get("tries", 0) >= 2 or not is_pdf(v["url"]):
            continue
        done += 1
        v["tries"] = v.get("tries", 0) + 1
        try:
            text = pdf_text(fetch(v["url"]).content)
            v["notice"] = extract(text) if API else parse_rules(text, v["title"], v["source"])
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
