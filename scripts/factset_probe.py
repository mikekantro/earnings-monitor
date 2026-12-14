#!/usr/bin/env python3
"""Diagnostic: ask FactSet for transcripts of a few tickers in several ways and record what
comes back (counts and headlines only) in factset_probe.json. Run from the FactSet probe workflow."""
import json, os, sys, time, datetime
import requests

BASE = "https://api.factset.com/content/events/v2"
AUTH = (os.environ["FACTSET_USERNAME"], os.environ["FACTSET_API_KEY"])
HDR = {"Accept": "application/json", "Content-Type": "application/json"}
ids = [x.strip().upper() for x in (os.environ.get("PROBE_IDS") or "").replace(";", ",").split(",") if x.strip()]
start = os.environ.get("PROBE_START") or "2026-09-15"
end = os.environ.get("PROBE_END") or datetime.date.today().isoformat()
extra = [x.strip() for x in (os.environ.get("PROBE_RAW_IDS") or "").split(",") if x.strip()]

def ask(label, data):
    out = {"variant": label}
    try:
        r = requests.post(f"{BASE}/transcripts", auth=AUTH, headers=HDR, timeout=60,
                          json={"data": data, "meta": {"pagination": {"limit": 50, "offset": 0}, "sort": ["-storyDateTime"]}})
        out["status"] = r.status_code
        if r.status_code != 200:
            out["body"] = r.text[:200]; return out
        rows = r.json().get("data", [])
        docs = []
        for row in rows:
            docs += row.get("documents") if "documents" in row else [row]
        out["docs"] = len(docs)
        out["first"] = [{"date": d.get("eventDate"), "type": d.get("eventType"), "headline": (d.get("headline") or "")[:110],
                         "primaryIds": d.get("primaryIds")} for d in docs[:4]]
    except Exception as e:
        out["error"] = type(e).__name__
    time.sleep(0.4)
    return out

res = {"at": datetime.datetime.utcnow().isoformat(timespec="minutes"), "window": [start, end], "ids": {}}
LIGHT = bool(os.environ.get("PROBE_LIGHT"))
for t in ids:
    v = []
    v.append(ask("as the digest asks (primaryId, dates)", {"ids": [f"{t}-US"], "primaryId": True, "startDate": start, "endDate": end, "dateType": "storyDateTime"}))
    if LIGHT:
        v.append(ask("no dates", {"ids": [f"{t}-US"], "primaryId": True}))
        res["ids"][t] = v; continue
    v.append(ask("any mention (dates)", {"ids": [f"{t}-US"], "primaryId": False, "startDate": start, "endDate": end, "dateType": "storyDateTime"}))
    v.append(ask("event dates", {"ids": [f"{t}-US"], "primaryId": True, "startDate": start, "endDate": end, "dateType": "eventDate"}))
    v.append(ask("no dates", {"ids": [f"{t}-US"], "primaryId": True}))
    v.append(ask("bare ticker (dates)", {"ids": [t], "primaryId": True, "startDate": start, "endDate": end, "dateType": "storyDateTime"}))
    res["ids"][t] = v
for raw in extra:
    res["ids"][raw] = [ask("raw id (dates)", {"ids": [raw], "primaryId": True, "startDate": start, "endDate": end, "dateType": "storyDateTime"}),
                       ask("raw id (no dates)", {"ids": [raw], "primaryId": True})]
json.dump(res, open("factset_probe.json", "w"), indent=1)
print("probe written:", {k: [x.get("docs", x.get("status")) for x in v] for k, v in res["ids"].items()})
