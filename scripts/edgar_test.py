#!/usr/bin/env python3
"""Test: can the earnings press release (8-K Item 2.02, Exhibit 99.1 on SEC EDGAR) stand in
for the earnings call when scoring the PMI?

Scores the press release for a sample of companies that already have a call-based score this
season, with the same prompt, model and text budget, and writes both side by side to
edgar_test.json. Nothing here feeds the dashboard.

SEC asks automated clients to identify themselves; the contact comes from SEC_CONTACT.
"""
import html, json, os, random, re, sys, time, datetime
import requests, anthropic
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pmi_prompt import PMI_SCORE_PROMPT
import pmi_calc

CONTACT = (os.environ.get("SEC_CONTACT") or "").strip()
if not CONTACT:
    sys.exit("SEC_CONTACT is not set: add it as a repository secret (the contact address the SEC asks for)")
UA = {"User-Agent": f"Piper Sandler Portfolio Strategy {CONTACT}", "Accept-Encoding": "gzip, deflate"}
MODEL = "claude-sonnet-4-6"
N = int(os.environ.get("EDGAR_N") or 50)
ONLY = [x.strip().upper() for x in (os.environ.get("EDGAR_TICKERS") or "").split(",") if x.strip()]
START = os.environ.get("EDGAR_START") or "2026-09-15"
END = os.environ.get("EDGAR_END") or datetime.date.today().isoformat()
KEYS = list(pmi_calc.WEIGHTS)

def get(url, **kw):
    for a in range(3):
        r = requests.get(url, headers=UA, timeout=40, **kw)
        if r.status_code == 200: time.sleep(0.15); return r
        time.sleep(1.5 * (a + 1))
    r.raise_for_status()

def release_for(cik):
    """Latest 8-K with Item 2.02 in the window -> (filing date, url, text) of its press release."""
    sub = get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json").json()
    f = sub["filings"]["recent"]
    for form, fd, acc, items, prim in zip(f["form"], f["filingDate"], f["accessionNumber"], f["items"], f["primaryDocument"]):
        if form != "8-K" or "2.02" not in (items or "") or not (START <= fd <= END): continue
        base = f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace('-', '')}"
        docs = get(f"{base}/index.json").json()["directory"]["item"]
        htm = [d for d in docs if d["name"].lower().endswith((".htm", ".html")) and d["name"] != prim
               and "index" not in d["name"].lower()]
        size = lambda d: int(d.get("size") or 0) if str(d.get("size") or "").isdigit() else 0
        pref = [d for d in htm if re.search(r"ex[-_]?99|99[-_.]?1|press|earn|release", d["name"].lower())]
        pick = max(pref or htm, key=size)["name"] if (pref or htm) else prim
        raw = get(f"{base}/{pick}").text
        raw = re.sub(r"(?is)<(script|style|head)[^>]*>.*?</\1>", " ", raw)
        txt = html.unescape(re.sub(r"(?s)<[^>]+>", " ", raw))
        txt = re.sub(r"[ \t\r\f\v\xa0]+", " ", txt); txt = re.sub(r"\s*\n\s*", "\n", txt).strip()
        return fd, f"{base}/{pick}", txt
    return None, None, None

def score(client, name, ticker, text):
    content = (f"COMPANY: {name} ({ticker})\n\n"
               f"EARNINGS ANALYSIS SUMMARY:\n\n\n"
               f"TRANSCRIPT EXCERPT:\n[Not available]\n\n"
               f"SEC FILING EXCERPT:\n{text[:8000]}\n")
    m = client.messages.create(model=MODEL, max_tokens=400, system=PMI_SCORE_PROMPT,
                               messages=[{"role": "user", "content": content}])
    sc = json.loads(re.sub(r"```json|```", "", m.content[0].text).strip())
    for k in KEYS + ["composite"]:
        if isinstance(sc.get(k), str):
            try: sc[k] = float(sc[k])
            except ValueError: sc[k] = None
    pmi_calc.apply(sc)
    return sc

def main():
    live = {}
    for r in json.load(open("pmi_scores.json"))["scores"]: live[r["ticker"]] = r
    cikmap = {v["ticker"].upper(): int(v["cik_str"]) for v in get("https://www.sec.gov/files/company_tickers.json").json().values()}
    if ONLY:
        sample = [t for t in ONLY if t in live]
    else:
        rng = random.Random(20261218)
        bysec = {}
        for t, r in sorted(live.items()):
            if t in cikmap and r.get("composite_model") is not None: bysec.setdefault(r.get("sector") or "?", []).append(t)
        sample = []
        while len(sample) < N and any(bysec.values()):
            for s in sorted(bysec):
                if bysec[s] and len(sample) < N:
                    sample.append(bysec[s].pop(rng.randrange(len(bysec[s]))))
    client = anthropic.Anthropic()
    rows, skipped = [], []
    for t in sample:
        r = live[t]
        try:
            fd, url, txt = release_for(cikmap[t])
            if not txt or len(txt) < 1500:
                skipped.append({"ticker": t, "why": "no 8-K 2.02 press release found in window" if not txt else "release too short"}); continue
            sc = score(client, r.get("name") or t, t, txt)
            rows.append({"ticker": t, "sector": r.get("sector"), "callDate": (r.get("date") or "")[:10], "filed": fd, "url": url,
                         "chars": len(txt),
                         "call": {k: r.get(k) for k in KEYS + ["composite", "confidence"]},
                         "release": {k: sc.get(k) for k in KEYS + ["composite", "confidence"]},
                         "releaseSignal": sc.get("key_signal")})
            print(t, "call", r.get("composite"), "release", sc.get("composite"), flush=True)
        except Exception as e:
            skipped.append({"ticker": t, "why": f"{type(e).__name__}: {str(e)[:120]}"})
    def stats(k):
        p = [(x["release"][k], x["call"][k]) for x in rows if isinstance(x["release"].get(k), (int, float)) and isinstance(x["call"].get(k), (int, float))]
        if len(p) < 5: return None
        d = [a - b for a, b in p]; n = len(d); md = sum(d) / n
        ma = sum(a for a, _ in p) / n; mb = sum(b for _, b in p) / n
        cov = sum((a - ma) * (b - mb) for a, b in p); va = sum((a - ma) ** 2 for a, _ in p); vb = sum((b - mb) ** 2 for _, b in p)
        return {"n": n, "meanCall": round(mb, 1), "meanRelease": round(ma, 1), "meanDiff": round(md, 1),
                "meanAbsDiff": round(sum(abs(x) for x in d) / n, 1),
                "corr": round(cov / (va * vb) ** 0.5, 2) if va and vb else None,
                "within5": round(sum(abs(x) <= 5 for x in d) / n, 2), "within10": round(sum(abs(x) <= 10 for x in d) / n, 2)}
    out = {"at": datetime.datetime.utcnow().isoformat(timespec="minutes"), "model": MODEL, "window": [START, END],
           "asked": len(sample), "scored": len(rows), "skipped": skipped,
           "summary": {k: stats(k) for k in ["composite"] + KEYS}, "rows": rows}
    json.dump(out, open("edgar_test.json", "w"), indent=1)
    print(json.dumps(out["summary"], indent=1)); print("skipped:", skipped)

if __name__ == "__main__":
    main()
