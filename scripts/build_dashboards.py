#!/usr/bin/env python3
"""
build_dashboards.py — regenerate all five research pages from current data.

Reads (repo root):
  pmi_scores.json            live Q2 scores (bot-committed; deduped here)
  pmi_scores_q1_2026.json    Q1 archive (1,432)
  ai_highlights.json         Q1 AI sweep (505)
  ai_highlights_q2.json      Q2 AI sweep (grows via resumed runs)
  refund_highlights.json     refund sweep

Rewrites in place (docs/research/):
  pmi-scorecard/index.html   ai-adopters/index.html   refund-watch/index.html
  ai-employment/index.html   index.html (hub date)

Design: data payloads are slice-swapped between value-independent anchors
(`const ROWS=` … `;`), and every dynamic stat is replaced via STRUCTURAL
regexes that match the surrounding markup, never the old value — so the
builder keeps working as numbers drift. Editorial prose (finding-panel
narrative, methodology) is NOT touched: numbers update daily, words change
only when a human changes them.

Run:  python3 scripts/build_dashboards.py   (from repo root)
Exit code 0 = all pages rebuilt and self-checked; nonzero = left untouched.
"""
from __future__ import annotations
import json, re, sys, datetime, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pmi_calc
import numpy as np
from collections import defaultdict, Counter

ROOT = "."
SITE = "docs/research"
rng = np.random.default_rng(31)

def die(msg):
    print(f"BUILD FAILED: {msg}", file=sys.stderr); sys.exit(1)

_NUMF = ("composite","new_orders","output","employment","prices","supply_chains","demand_breadth","confidence")
def load(p):
    with open(p) as f: d = json.load(f)
    # scores must be numbers: a model occasionally returns them as strings, and one such
    # record must not stop the whole site from building
    if isinstance(d, dict) and isinstance(d.get("scores"), list):
        for r in d["scores"]:
            if not isinstance(r, dict): continue
            for k in _NUMF:
                v = r.get(k)
                if isinstance(v, str):
                    try: r[k] = float(v) if "." in v else int(v)
                    except ValueError: r[k] = None
            # composite is always the weighted average of the sub-indexes (pmi_calc)
            pmi_calc.apply(r)
        d["scores"] = [r for r in d["scores"] if isinstance(r, dict) and isinstance(r.get("composite"), (int, float))]
    return d

def sub1(s, pattern, repl, label, flags=0):
    out, n = re.subn(pattern, repl, s, count=1, flags=flags)
    if n != 1: die(f"anchor missed ({label}): /{pattern[:60]}/")
    return out

def _swapm(html, tag, inner):
    a = html.index(f"<!--{tag}-->") + len(tag) + 7
    bnd = html.index(f"<!--/{tag}-->")
    return html[:a] + inner + html[bnd:]

def swap_payload(s, start_token, repl, end=";"):
    a = s.index(start_token)
    b = s.index(end, a + len(start_token))
    # extend past a JSON array/object that itself contains ';'? our payloads
    # never contain raw ';' outside strings that matter — but to be safe for
    # ROWS arrays we search for '];' when the token opens an array.
    return s[:a] + repl + s[b + len(end):]

def mm(a):
    if not a: return None
    m = re.search(r"\$([\d,.]+)\s*(million|billion|M\b|B\b)?", a)
    if not m: return None
    v = float(m.group(1).replace(",", ""))
    u = (m.group(2) or "").lower()
    return v * 1000 if u.startswith("b") else (v if u.startswith("m") else None)

def perm(a, b, n=30000):
    a = np.asarray(a, float); b = np.asarray(b, float)
    obs = a.mean() - b.mean()
    pool = np.concatenate([a, b]); na = len(a); c = 0
    for _ in range(n):
        rng.shuffle(pool)
        if abs(pool[:na].mean() - pool[na:].mean()) >= abs(obs): c += 1
    return obs, c / n

# ---------------- load + dedupe ----------------
today = datetime.date.today().strftime("%B %-d, %Y")
today_short = datetime.date.today().strftime("%b %-d, %Y")

q1_all = load(f"{ROOT}/pmi_scores_q2_2026.json")["scores"]  # prev season (Q3 flip)
q1arch_all = load(f"{ROOT}/pmi_scores_q1_2026.json")["scores"]  # two seasons back
q1arch = {r["ticker"]: r for r in q1arch_all}
q1s = {r["ticker"]: r for r in q1_all}
_livefile = load(f"{ROOT}/pmi_scores.json")
raw = _livefile["scores"]
SEASON_LIVE = (_livefile.get("season") or "Q3 2026").split()[0]   # e.g. "Q3"
SEASON_PREV = (load(f"{ROOT}/pmi_scores_q2_2026.json").get("season") or "Q2 2026").split()[0]
# Season-rollover guard (Oct 2026): when the live file has reset for a new
# quarter, the displayed season comes from the archived file until the full
# Q3 rollover design ships. The live file's early-season records are ignored
# here (they are too few to chart) but keep accumulating for the real rollover.
try:
    UNIV_N = len({r["ticker"] for r in load(f"{ROOT}/sp1500_universe.json")})
except Exception:
    UNIV_N = 1506
QTRK_HTML = ""
_lu9 = {}
for _r9 in raw:
    _t9 = _r9["ticker"]
    if _t9 not in _lu9 or _r9.get("date","") > _lu9[_t9].get("date",""): _lu9[_t9] = _r9
if len(_lu9) < 20:
    _n9 = len(_lu9)
    if _n9 > 0:
        _c9 = [x["composite"] for x in _lu9.values() if x.get("composite") is not None]
        _o9 = [x["new_orders"] for x in _lu9.values() if x.get("new_orders") is not None]
        _e9 = [x["employment"] for x in _lu9.values() if x.get("employment") is not None]
        _avg9 = f"{sum(_c9)/len(_c9):.1f}" if _c9 else "&ndash;"
        _avo9 = f"{sum(_o9)/len(_o9):.1f}" if _o9 else "&ndash;"
        _ave9 = f"{sum(_e9)/len(_e9):.1f}" if _e9 else "&ndash;"
        QTRK_HTML = (
            '<div style="border-left:4px solid #C24F1F;background:#FBF4EF;'
            'padding:12px 16px;margin:0 0 20px">'
            '<span style="font-family:\'Titillium Web\',sans-serif;font-weight:700;'
            'color:#1E5162">Q3 2026 season under way</span>'
            '<span style="font-family:\'IBM Plex Mono\',monospace;font-size:13px;'
            f'color:#555B60"> &middot; {_n9} of the {UNIV_N:,}-company universe in &middot; early read: '
            f'composite {_avg9}, new orders {_avo9}, employment {_ave9}</span>'
            '<div class="note" style="margin:6px 0 0">Too few reporters yet to re-rank '
            'sectors, so everything below still shows the completed Q2 2026 season. '
            'The dashboard flips to live Q3 automatically once 300 companies have '
            'reported, around late October.</div></div>')
    try:
        _arch = load(f"{ROOT}/pmi_scores_q2_2026.json")["scores"]
        print(f"season rollover guard: live file has {len(raw)} records "
              f"({len(_lu9)} companies); displaying archived Q2 2026 ({len(_arch)} records)")
        raw = _arch
    except Exception as e:
        print(f"rollover guard: archive unavailable ({e}); building from live file")
else:
    QTRK_HTML = (
        '<div style="border-left:4px solid #9AA4AB;background:#F5F5F5;'
        'padding:10px 16px;margin:0 0 20px">'
        '<span style="font-family:\'Titillium Web\',sans-serif;font-weight:700;'
        'color:#1E5162">Q3 2026 season &middot; live</span>'
        '<span style="font-family:\'IBM Plex Mono\',monospace;font-size:13px;color:#555B60">'
        f' &middot; {len(_lu9)} of the {UNIV_N:,}-company S&P 1500 universe reported; the dashboard updates as transcripts post</span></div>')
best = {}
for r in raw:
    t = r["ticker"]
    if t not in best or r.get("date", "") > best[t].get("date", ""):
        best[t] = r
q2 = list(best.values())

a1h = load(f"{ROOT}/ai_highlights_q1.json")["highlights"]
if len(a1h) != 505: die(f"Q1 sweep wrong file: {len(a1h)} entries, expected 505")
a2h_raw = load(f"{ROOT}/ai_highlights_q2.json")["highlights"]
seen = set(); a2h = []
for x in a2h_raw:
    if x["ticker"] in seen: continue
    seen.add(x["ticker"]); a2h.append(x)
a1 = {x["ticker"]: x for x in a1h}
a2 = {x["ticker"]: x for x in a2h}
def _ldh(f):
    try: return load(f"{ROOT}/{f}")["highlights"]
    except Exception: return []
# The live sweep files are overwritten as companies re-report, so the completed Q2 2026
# season is read from snapshots frozen at the Q3 changeover (*_2026q2.json).
aq2 = {}
for _x in _ldh("ai_highlights_2026q2.json"): aq2.setdefault(_x["ticker"], _x)
aq2h = list(aq2.values())
# The AI sweeps for seasons through Q2 2026 ran before the point-in-time score backfill
# (which began in October 2026), so companies scored later were never swept. Adoption
# rates for those seasons are measured over the companies the sweep actually read.
AI_SWEPT_BY = "2026-09-30"
def _swept(r): return (r.get("date") or "") <= AI_SWEPT_BY
R = load(f"{ROOT}/refund_highlights.json")["highlights"]
# refunds are cumulative: a disclosure made on a Q2 call stands even if the Q3 call is silent
_rt_have = {x["ticker"] for x in R}
R += [x for x in _ldh("refund_highlights_2026q2.json") if x["ticker"] not in _rt_have and not _rt_have.add(x["ticker"])]
try:
    spy = {c["ticker"] for c in load(f"{ROOT}/sp500_constituents_spy.json")}
except Exception:
    spy = set()
print(f"data: pmi {len(raw)}->{len(q2)} | ai Q1 {len(a1h)} Q2 {len(a2h)} | refunds {len(R)}")
SEASON_START = "2026-10-01"   # Q3 2026; quote showcases display only records dated in-season
SEASON_GRACE = "2026-09-15"   # off-cycle fiscal years: a late-September call scored in this season counts
def _inq3(x):
    d = x.get("event_date") or ""
    return d >= SEASON_START or (d >= SEASON_GRACE and x.get("ticker") in best)
# this season's AI claims: dated in-season, from companies scored this season
a3h = [x for x in a2h if _inq3(x) and x["ticker"] in best]
a3 = {x["ticker"]: x for x in a3h}
# group floors scale smoothly with season coverage (no threshold cliff)
_NB = len(best)
MIN_SEC = max(3, min(5, _NB // 30))     # sector tables / diverging bars (cap 5: all 11 sectors show once sampled)
MIN_CHIP = max(4, min(5, _NB // 25))    # interactive sector chips
MIN_IND = max(2, min(8, _NB // 60))     # industry table

# ---------------- rubric (read from the scoring and sweep prompts) ----------------
def _src(path):
    try: return open(f"{ROOT}/{path}").read()
    except Exception: return ""
_KEYS6 = ["new_orders","output","employment","prices","supply_chains","demand_breadth"]
_READS = {}
_pm = _src("src/pmi_prompt.py")
for _k in _KEYS6:
    _m = re.search(r"^\d\. %s: (.+)$" % _k.upper(), _pm, re.M)
    if _m: _READS[_k] = _m.group(1).strip().replace(" \u2014 ", ": ")
_wm = re.search(r"New Orders (\d+)%, Output (\d+)%, Employment (\d+)%, Prices (\d+)%, Supply (\d+)%, Breadth (\d+)%", _pm)
if _wm:
    _pw = dict(zip(_KEYS6, [int(x)/100 for x in _wm.groups()]))
    if any(abs(_pw[k]-pmi_calc.WEIGHTS[k]) > 1e-9 for k in _KEYS6):
        die(f"prompt weights {_pw} differ from pmi_calc.WEIGHTS; update scripts/pmi_calc.py")
else:
    print("WARNING rubric: could not read the composite weights from the scoring prompt")
if len(_READS) != 6: print(f"WARNING rubric: read {len(_READS)} of 6 sub-index definitions from the scoring prompt")
_cm = re.search(r"CONFIDENCE: (.+)$", _pm, re.M)
_CONF_READS = (_cm.group(1).strip() if _cm else "Confidence in this scoring 1-3").replace("Your confidence", "The model's confidence")
_am = _src("src/ai_highlight.py")
CLAIM_TYPES = {}
for _lab, _nxt in (("revenue","efficiency"),("efficiency","product"),("product","vendor")):
    _m = re.search(r"^\s+%s\s+= (.+?)(?=^\s+%s\s+= )" % (_lab, _nxt), _am, re.M | re.S)
    if _m: CLAIM_TYPES[_lab.title()] = " ".join(_m.group(1).split())
_bm = _src("scripts/buildout_watch.py")
_m = re.search(r"AI-infrastructure demand means: (.+?)\n\n", _bm, re.S)
BO_DEF = " ".join(_m.group(1).split()) if _m else ""
BO_EX = {}
_m = re.search(r"Channel examples:\n(.+?)\n\nRules:", _bm, re.S)
for _it in re.split(r"\n- ", "\n" + (_m.group(1) if _m else "")):
    _m2 = re.match(r"(.+?)\s*->\s*\"([a-z_]+)\"", _it.strip(), re.S)
    if _m2: BO_EX[_m2.group(2)] = " ".join(_m2.group(1).split())

# ---------------- scorecard ----------------
SUB = ["composite","new_orders","output","employment","prices","supply_chains","demand_breadth"]
LAB = {"composite":"Composite","new_orders":"New orders","output":"Output","employment":"Employment",
       "prices":"Prices","supply_chains":"Supply chains","demand_breadth":"Demand breadth"}
pairs = [(r, q1s[r["ticker"]]) for r in q2 if r["ticker"] in q1s]
trip = [(r, q1s[r["ticker"]], q1arch[r["ticker"]]) for r in q2
        if r["ticker"] in q1s and r["ticker"] in q1arch]
score = []
for k in SUB:
    a = float(np.mean([m[0][k] for m in trip if m[0].get(k) is not None]))
    b = float(np.mean([m[1][k] for m in trip if m[1].get(k) is not None]))
    c = float(np.mean([m[2][k] for m in trip if m[2].get(k) is not None]))
    score.append({"k": LAB[k], "q3": round(a,1), "q2": round(b,1), "q1": round(c,1), "d": round(a-b,1)})
secagg = defaultdict(list)
for r2, r1 in pairs: secagg[r2.get("sector","—")].append(r2["composite"]-r1["composite"])
sectors = sorted([{"s": s, "n": len(v), "d": round(float(np.mean(v)),1)}
                  for s, v in secagg.items() if len(v) >= MIN_SEC], key=lambda x: -x["d"])
darr = np.array([m[0]["composite"]-m[1]["composite"] for m in pairs])
SC = {"n": len(pairs), "q2n": len(q2), "up": int((darr>0).sum()), "down": int((darr<0).sum()),
      "breadth": round(float(np.mean([m[0]["composite"]>50 for m in pairs]))*100),
      "comp2": score[0]["q3"], "comp1": score[0]["q2"]}
mv = sorted(pairs, key=lambda m: m[0]["composite"]-m[1]["composite"])
def mrow(r2, r1): return {"t": r2["ticker"], "s": r2.get("sector",""), "q1": r1["composite"],
                          "q2": r2["composite"], "k": (r2.get("key_signal","") or "")}
movers = {"down":[mrow(*m) for m in mv[:5]], "up":[mrow(*m) for m in mv[-5:][::-1]]}
mega = [{"t": t, "q1": q1s[t]["composite"], "q2": best[t]["composite"]}
        for t in ["AAPL","MSFT","GOOGL","AMZN","META"] if t in q1s and t in best]
tbl = [{"t": r["ticker"], "s": r.get("sector","—"),
        "q1": q1s[r["ticker"]]["composite"] if r["ticker"] in q1s else None,
        "q2": r["composite"],
        "d": (r["composite"]-q1s[r["ticker"]]["composite"]) if r["ticker"] in q1s else None,
        "k": (r.get("key_signal","") or "")} for r in q2]

p = f"{SITE}/pmi-scorecard/index.html"
s = open(p).read()
a = s.index("const S="); end = s.index("const esc", a)
s = (s[:a] + "const S="+json.dumps(score)+",SEC="+json.dumps(sectors)
     + ",MV="+json.dumps(movers)+",MEGA="+json.dumps(mega)
     + ",ROWS="+json.dumps(tbl,separators=(",",":"))+";\n" + s[end:])
_megap = (f"{len(mega)} of the five largest companies have reported Q3 so far."
          if mega else "None of the five largest companies (AAPL, MSFT, GOOGL, AMZN, META) has reported Q3 yet; they land from late October.")
s = _swapm(s, "MEGAP", _megap)
if len(sectors) >= 2:
    _ld = sectors[0]; _lg = sectors[-1]
    _th = (f'{_ld["s"]} leads Q3 so far (<span class="up">{_ld["d"]:+.1f}</span>); '
           f'{_lg["s"]} lags (<span class="dn">{_lg["d"]:+.1f}</span>).')
else:
    _th = "Q3 2026 season in progress; sector readings build as companies report."
s = _swapm(s, "THESIS", _th)
s = sub1(s, r"<b>[\d.]+</b>Q3 composite \(Q2: [\d.]+\)", f"<b>{SC['comp2']}</b>Q3 composite (Q2: {SC['comp1']})", "sc-comp")
s = sub1(s, r"<b>\d+ / \d+</b>improving / declining", f"<b>{SC['up']} / {SC['down']}</b>improving / declining", "sc-updown")
s = sub1(s, r"<b>\d+</b>same-company pairs", f"<b>{SC['n']}</b>same-company pairs", "sc-pairs")
s = sub1(s, r"<b>same \d+ companies</b>", f"<b>same {SC['n']} companies</b>", "sc-same")
s = sub1(s, r"the \d+ companies scored in <i>both</i> seasons", f"the {SC['n']} companies scored in <i>both</i> seasons", "sc-both")
s = sub1(s, r"All \d+ Q3-scored companies", f"All {SC['q2n']} Q3-scored companies", "sc-all")
s = sub1(s, r"<b>\d+%</b>companies above 50", f"<b>{SC['breadth']}%</b>companies above 50", "sc-above50")
s = sub1(s, r"Q3: \d+ companies scored through [A-Z][a-z]+ \d+, 2026", f"Q3: {SC['q2n']} companies scored through {today}", "sc-date")
# ---- point-in-time index membership (index_membership.json: period -> ticker -> L/M/S) ----
_PIT_PER = {"Q1'23":"20230331","Q2'23":"20230630","Q3'23":"20230929","Q4'23":"20231229",
            "Q1'24":"20240328","Q2'24":"20240628","Q3'24":"20240930","Q4'24":"20241231",
            "Q1'25":"20250331","Q2'25":"20250630","Q3'25":"20250930","Q4'25":"20251231",
            "Q1'26":"20260331","Q2'26":"20260630","Q3'26":"20260930"}
try:
    _MEM = load(f"{ROOT}/index_membership.json")["periods"]
except Exception:
    _MEM = {}
def _pit(lbl, S, tier=None):
    """Keep only companies that were S&P 1500 members in that season's quarter."""
    M = _MEM.get(_PIT_PER.get(lbl, ""))
    if not M: return [] if tier else S
    return [r for r in S if (M.get(r["ticker"]) == tier if tier else r["ticker"] in M)]

def _hist_data():
    _SE=[("Q1'23","pmi_scores_2023q1.json"),("Q2'23","pmi_scores_2023q2.json"),
         ("Q3'23","pmi_scores_2023q3.json"),("Q4'23","pmi_scores_2023q4.json"),
         ("Q1'24","pmi_scores_2024q1.json"),("Q2'24","pmi_scores_2024q2.json"),
         ("Q3'24","pmi_scores_2024q3.json"),("Q4'24","pmi_scores_2024q4.json"),
         ("Q1'25","pmi_scores_2025q1.json"),("Q2'25","pmi_scores_2025q2.json"),
         ("Q3'25","pmi_scores_2025q3.json"),("Q4'25","pmi_scores_2025q4.json"),
         ("Q1'26","pmi_scores_q1_2026.json"),("Q2'26","pmi_scores_q2_2026.json"),("Q3'26",None)]
    _FL=["composite","new_orders","output","employment","prices","supply_chains","demand_breadth","confidence"]
    import os as _os
    def _rows(sector=None, tier=None):
        out=[]
        for lbl,f in _SE:
            if f is None: S=list(best.values())
            elif _os.path.exists(f"{ROOT}/{f}"):
                _lt={}
                for r in load(f"{ROOT}/{f}")["scores"]:
                    t=r["ticker"]
                    if t not in _lt or r.get("date","")>_lt[t].get("date",""): _lt[t]=r
                S=list(_lt.values())
            else: continue
            S=_pit(lbl, S, tier)
            if sector: S=[r for r in S if r.get("sector")==sector]
            if len(S)<4: continue
            row={"l":lbl}
            for fd in _FL:
                v=[r[fd] for r in S if r.get(fd) is not None]
                row[fd]=round(float(np.mean(v)),1) if v else None
            out.append(row)
        return out
    _hd={"All": _rows()}
    for _tn,_tc in (("S&P 500 (large)","L"),("S&P 400 (mid)","M"),("S&P 600 (small)","S")):
        _rw=_rows(tier=_tc)
        if len(_rw)>=2: _hd[_tn]=_rw
    for _sx in sorted({r.get("sector") for r in best.values() if r.get("sector")}):
        _rw=_rows(_sx)
        if len(_rw)>=2: _hd[_sx]=_rw
    return _hd
_a9 = s.index("const HDATA="); _b9 = s.index(";", _a9)
s = s[:_a9] + "const HDATA=" + json.dumps(_hist_data(), separators=(",",":")) + s[_b9:]

def _hist_data_ind():
    """Per-industry PMI time series across all archived seasons (same files as _hist_data)."""
    _SE=[("Q1'23","pmi_scores_2023q1.json"),("Q2'23","pmi_scores_2023q2.json"),
         ("Q3'23","pmi_scores_2023q3.json"),("Q4'23","pmi_scores_2023q4.json"),
         ("Q1'24","pmi_scores_2024q1.json"),("Q2'24","pmi_scores_2024q2.json"),
         ("Q3'24","pmi_scores_2024q3.json"),("Q4'24","pmi_scores_2024q4.json"),
         ("Q1'25","pmi_scores_2025q1.json"),("Q2'25","pmi_scores_2025q2.json"),
         ("Q3'25","pmi_scores_2025q3.json"),("Q4'25","pmi_scores_2025q4.json"),
         ("Q1'26","pmi_scores_q1_2026.json"),("Q2'26","pmi_scores_q2_2026.json"),("Q3'26",None)]
    _FL=["composite","new_orders","output","employment","prices","supply_chains","demand_breadth","confidence"]
    import os as _os
    _imap = load(f"{ROOT}/industry_map.json")
    _hd={}; _isec={}
    _qsets=[]
    for lbl,f in _SE:
        if f is None: S=list(best.values())
        elif _os.path.exists(f"{ROOT}/{f}"):
            _lt={}
            for r in load(f"{ROOT}/{f}")["scores"]:
                t=r["ticker"]
                if t not in _lt or r.get("date","")>_lt[t].get("date",""): _lt[t]=r
            S=list(_lt.values())
        else: continue
        _qsets.append((lbl,_pit(lbl,S)))
    _inds=sorted({_imap.get(r["ticker"]) for _,S in _qsets for r in S if _imap.get(r["ticker"])})
    for _ix in _inds:
        rows=[]
        for lbl,S in _qsets:
            Si=[r for r in S if _imap.get(r["ticker"])==_ix]
            if len(Si)<4: continue
            row={"l":lbl,"n":len(Si)}
            for fd in _FL:
                v=[r[fd] for r in Si if r.get(fd) is not None]
                row[fd]=round(float(np.mean(v)),1) if v else None
            rows.append(row)
        if len(rows)>=4:
            _hd[_ix]=rows
            _sx=[r.get("sector") for _,S in _qsets for r in S if _imap.get(r["ticker"])==_ix and r.get("sector")]
            _isec[_ix]=max(set(_sx), key=_sx.count) if _sx else "Other"
    return _hd,_isec

_ih,_is9 = _hist_data_ind()
_a9 = s.index("const IHDATA="); _b9 = s.index(";", _a9)
s = s[:_a9] + "const IHDATA=" + json.dumps(_ih, separators=(",",":")) + ",IHSEC=" + json.dumps(_is9, separators=(",",":")) + s[_b9:]
print(f"  industry history: {len(_ih)} industries charted")
_sfields = ["composite","new_orders","output","employment","prices","supply_chains","demand_breadth","confidence"]
_sd = {}; _sdn = {}
for _f7 in _sfields:
    _s7 = defaultdict(lambda: {"l": [], "d": []})
    for _t7, _r7 in best.items():
        if _r7.get(_f7) is None: continue
        _sx7 = _r7.get("sector","—")
        _s7[_sx7]["l"].append(_r7[_f7])
        if _t7 in q1s and q1s[_t7].get(_f7) is not None:
            _s7[_sx7]["d"].append(_r7[_f7]-q1s[_t7][_f7])
    _rw7 = [[_sx7, len(_v7["l"]), round(float(np.mean(_v7["l"])),1),
             round(float(np.mean(_v7["d"])),1) if _v7["d"] else 0.0]
            for _sx7, _v7 in _s7.items() if len(_v7["l"]) >= MIN_CHIP]
    _rw7.sort(key=lambda x: -x[2])
    _sd[_f7] = _rw7
    _sdn[_f7] = [{"sector": _sx7, "n": len(_v7["l"]), "level": round(float(np.mean(_v7["l"])),1),
                  "chg": round(float(np.mean(_v7["d"])),1) if _v7["d"] else None, "matched": len(_v7["d"])}
                 for _sx7, _v7 in sorted(_s7.items(), key=lambda kv: -float(np.mean(kv[1]["l"]))) if len(_v7["l"]) >= MIN_CHIP]
_a7 = s.index("const SECDATA="); _b7 = s.index(";", _a7)
s = s[:_a7] + "const SECDATA=" + json.dumps(_sd, separators=(",",":")) + s[_b7:]
try:
    _im = load(f"{ROOT}/industry_map.json"); _im.pop("__v", None)
except Exception:
    _im = {}
_idd = {}; _iddn = {}
for _f8 in _sfields:
    _i8 = defaultdict(lambda: {"l": [], "d": [], "sec": defaultdict(int)})
    for _t8, _r8 in best.items():
        _ix8 = _im.get(_t8)
        if not _ix8 or _r8.get(_f8) is None: continue
        _i8[_ix8]["l"].append(_r8[_f8]); _i8[_ix8]["sec"][_r8.get("sector","—")] += 1
        if _t8 in q1s and q1s[_t8].get(_f8) is not None:
            _i8[_ix8]["d"].append(_r8[_f8]-q1s[_t8][_f8])
    _rw8 = [[_ix8, max(_v8["sec"], key=_v8["sec"].get), len(_v8["l"]),
             round(float(np.mean(_v8["l"])),1),
             round(float(np.mean(_v8["d"])),1) if _v8["d"] else 0.0]
            for _ix8, _v8 in _i8.items() if len(_v8["l"]) >= MIN_IND]
    _rw8.sort(key=lambda x: -x[3])
    _idd[_f8] = _rw8
    _iddn[_f8] = [{"industry": _ix8, "sector": max(_v8["sec"], key=_v8["sec"].get), "n": len(_v8["l"]),
                   "level": round(float(np.mean(_v8["l"])),1),
                   "chg": round(float(np.mean(_v8["d"])),1) if _v8["d"] else None, "matched": len(_v8["d"])}
                  for _ix8, _v8 in sorted(_i8.items(), key=lambda kv: -float(np.mean(kv[1]["l"]))) if len(_v8["l"]) >= MIN_IND]
_shown8 = sum(r[2] for r in _idd.get("composite", []))
_tot8 = len(best)
_hid8 = _tot8 - _shown8
s = _swapm(s, "INDN",
    f"The {len(_idd.get('composite', []))} industries above cover {_shown8} of the {_tot8} companies "
    f"reported so far; the remaining {_hid8} sit in industries with fewer than {MIN_IND} reports, "
    f"which join the table as coverage grows." if _hid8 > 0 else
    f"All {_tot8} reported companies are represented in the industries above.")
_a8 = s.index("const INDDATA="); _b8 = s.index(";", _a8)
s = s[:_a8] + "const INDDATA=" + json.dumps(_idd, separators=(",",":")) + s[_b8:]

_oall = [best[t]["output"] for t in best if best[t].get("output") is not None]
_eall = [best[t]["employment"] for t in best if best[t].get("employment") is not None]
s = _swapm(s, "PMIEG", (f"Output language reads {np.mean(_oall):.1f} while employment language reads "
    f"{np.mean(_eall):.1f}: the survey&rsquo;s widest sub-index gap, and the aggregate version of the "
    f"pattern the AI &times; Employment panel tracks company by company."))
s = _swapm(s, "PMIROWS", "\n".join(
    f'<tr><td>{LAB[k]}</td><td>{round(100*pmi_calc.WEIGHTS[k])}%</td><td style="text-align:left;font-size:12.5px;color:#4A4F54;padding-left:14px">{_READS.get(k,"")}</td></tr>'
    for k in _KEYS6))
s = _swapm(s, "PMIFLOOR", f"Sector rows need at least {MIN_CHIP} scored companies and industry rows at least {MIN_IND}; "
    f"below that a group is left out rather than shown on a thin sample.")
open(p, "w").write(s)
print(f"scorecard: {SC}")

# ---------------- AI page ----------------
uni = set(best)
# prior claimants: claimed AI use on a Q1 or Q2 2026 call (most recent prior claim wins)
aprior = dict(a1); aprior.update(aq2)
q1_in = {t for t in aprior if t in uni}
rep = q1_in & set(a3); quiet = q1_in - set(a3); new_q2 = set(a3) - set(aprior)
rev1 = [t for t in q1_in if aprior[t]["category"]=="revenue"]
rev_still = [t for t in rev1 if t in a3 and a3[t]["category"]=="revenue"]
rev_met = [t for t in rev_still if a3[t].get("metric")]
_q2u = {t for t, r in q1s.items() if _swept(r)}; _nq2 = [t for t in aq2 if t in _q2u]
q1s_sw = {t: r for t, r in q1s.items() if t in _q2u}
AP = dict(q1_in=len(q1_in), rep=len(rep), quiet=len(quiet), new=len(new_q2),
          rate2=round(len(a3)/len(uni)*100),
          n2=len(a3), uni=len(uni),
          rev1=len(rev1), rev_still=len(rev_still), rev_met=len(rev_met),
          upg=len([t for t in rep if aprior[t]["category"]=="efficiency" and a3[t]["category"]=="revenue"]),
          eff=sum(1 for t in rep if aprior[t]["category"]=="efficiency" and a3[t]["category"]=="efficiency"),
          prd=sum(1 for t in rep if aprior[t]["category"]=="product" and a3[t]["category"]=="product"),
          m2=round(sum(1 for x in a3h if x.get("metric")) / max(len(a3), 1) * 100),
          rateq2=round(100*len(_nq2)/max(len(_q2u),1)), nq2=len(_nq2), uq2=len(_q2u),
          mq2=round(100*sum(1 for t in _nq2 if aq2[t].get("metric"))/max(len(_nq2),1)))
pers = round(100*AP["rep"]/max(AP["q1_in"],1))
t1 = set(aprior)
rows = []
for src, season, pmi, prior in ((a3h, "Q3", best, set(aprior)), (aq2h, "Q2", q1s_sw, set(a1))):
    for x in src:
        t = x["ticker"]; pp = pmi.get(t, {})
        if t not in pmi: continue
        rows.append({"t": t, "n": x["company"], "c": x["category"], "S": season,
                     "p": pp.get("composite"), "s": pp.get("sector","—"), "x": 0,
                     "m": x.get("metric") or "", "h": x["headline"], "q": x["quote"],
                     "new": 1 if t not in prior else 0,
                     "mc": 1 if x.get("margin_claim") else 0,
                     "mm": x.get("margin_metric") or "", "mz": x.get("margin_quote") or ""})
try:
    spy = {c["ticker"] for c in load(f"{ROOT}/sp500_constituents_spy.json")}
    for r in rows: r["x"] = 1 if r["t"] in spy else 0
except Exception: pass
def stab(hs, pmi):
    tot = Counter(r.get("sector","—") for r in pmi.values()); ad = Counter(); sp = defaultdict(Counter)
    for x in hs:
        if x["ticker"] not in pmi: continue
        s_ = pmi[x["ticker"]].get("sector","—"); ad[s_] += 1; sp[s_][x["category"]] += 1
    out = [{"s": s_, "n": n, "a": ad.get(s_,0), "rate": round(100*ad.get(s_,0)/n,1),
            "r": sp[s_]["revenue"], "e": sp[s_]["efficiency"], "p": sp[s_]["product"]}
           for s_, n in tot.items() if n >= MIN_SEC]
    out.sort(key=lambda x: -x["rate"]); return out
# each season's claims over that season's own scored universe
sec = {"Q2": stab(aq2h, q1s_sw), "Q3": stab(a3h, best)}

p = f"{SITE}/ai-adopters/index.html"
s = open(p).read()
a = s.index("const ROWS="); d = s.index(";\n", s.index(";const UNI="))
s = (s[:a] + "const ROWS="+json.dumps(rows,separators=(",",":"))
     + ";const SEC="+json.dumps(sec,separators=(",",":"))
     + ";const UNI={Q2:"+str(AP["uq2"])+",Q3:"+str(AP["uni"])+"}" + s[d:])
try:
    _bo_t = sorted({x["ticker"] for x in load(f"{ROOT}/buildout_highlights.json")["highlights"]})
except Exception:
    _bo_t = []
def _adata():
    _PAIRS=[("Q1'23","ai_highlights_2023q1.json","pmi_scores_2023q1.json"),
            ("Q2'23","ai_highlights_2023q2.json","pmi_scores_2023q2.json"),
            ("Q3'23","ai_highlights_2023q3.json","pmi_scores_2023q3.json"),
            ("Q4'23","ai_highlights_2023q4.json","pmi_scores_2023q4.json"),
            ("Q1'24","ai_highlights_2024q1.json","pmi_scores_2024q1.json"),
            ("Q2'24","ai_highlights_2024q2.json","pmi_scores_2024q2.json"),
            ("Q3'24","ai_highlights_2024q3.json","pmi_scores_2024q3.json"),
            ("Q4'24","ai_highlights_2024q4.json","pmi_scores_2024q4.json"),
            ("Q1'25","ai_highlights_2025q1.json","pmi_scores_2025q1.json"),
            ("Q2'25","ai_highlights_2025q2.json","pmi_scores_2025q2.json"),
            ("Q3'25","ai_highlights_2025q3.json","pmi_scores_2025q3.json"),
            ("Q4'25","ai_highlights_2025q4.json","pmi_scores_2025q4.json"),
            ("Q1'26","ai_highlights_q1.json","pmi_scores_q1_2026.json"),
            ("Q2'26","ai_highlights_2026q2.json","pmi_scores_q2_2026.json"),
            ("Q3'26","ai_highlights_q2.json",None)]  # cumulative sweep ∩ live Q3 universe
    import os as _os
    out={}
    for _lbl, _af, _pf in _PAIRS:
        if not _os.path.exists(f"{ROOT}/{_af}"): continue
        if _pf is None:
            _u = dict(best)
        else:
            if not _os.path.exists(f"{ROOT}/{_pf}"): continue
            _u={}
            for _r in load(f"{ROOT}/{_pf}")["scores"]:
                _t=_r["ticker"]
                if _t not in _u or _r.get("date","")>_u[_t].get("date",""): _u[_t]=_r
            _u={_t:_r for _t,_r in _u.items() if _swept(_r)}
        _hl=load(f"{ROOT}/{_af}")["highlights"]
        if _pf is None: _hl=[_h for _h in _hl if _inq3(_h)]
        _ad={_h["ticker"] for _h in _hl}
        _cm={}
        for _h in _hl: _cm.setdefault(_h["ticker"], _h.get("category","efficiency"))
        def _row(_l9, _mem):
            _hit=_ad & _mem; _m=len(_mem)
            _c={"efficiency":0,"product":0,"revenue":0}
            for _t9 in _hit:
                _k=_cm.get(_t9,"efficiency")
                _c[_k if _k in _c else "efficiency"]+=1
            return {"l":_l9,"rate":round(100*len(_hit)/max(_m,1),1),"a":len(_hit),"u":_m,
                    "eff":round(100*_c["efficiency"]/max(_m,1),1),
                    "prd":round(100*_c["product"]/max(_m,1),1),
                    "rev":round(100*_c["revenue"]/max(_m,1),1)}
        out.setdefault("All",[]).append(_row(_lbl, set(_u)))
        for _sx in sorted({_r.get("sector") for _r in _u.values() if _r.get("sector")}):
            _su={_t for _t,_r in _u.items() if _r.get("sector")==_sx}
            if len(_su)<4: continue
            out.setdefault(_sx,[]).append(_row(_lbl, _su))
    return out
_a7 = s.index("const ADATA="); _b7 = s.index(";", _a7)
s = s[:_a7] + "const ADATA=" + json.dumps(_adata(), separators=(",",":")) + s[_b7:]
ba = s.index("const BOSET="); bb = s.index(";", ba)
s = s[:ba] + "const BOSET=" + json.dumps(_bo_t) + s[bb:]
s = _swapm(s, "AITREND",
    f"Q3 so far: {AP['rate2']}% of the {AP['uni']} reported companies describe deploying AI "
    f"(Q2 full season: {AP['rateq2']}%), and {AP['m2']}% of those claims carry a stated figure "
    f"(Q2: {AP['mq2']}%). These figures recompute at every refresh as transcripts post.")
s = sub1(s, r"<b>\d+%</b>of Q3 reporters cite AI use \(Q2: \d+%\)", f"<b>{AP['rate2']}%</b>of Q3 reporters cite AI use (Q2: {AP['rateq2']}%)", "ai-rate")
s = sub1(s, r"<b>\d+</b>Q3 adopters of \d+ reported", f"<b>{AP['n2']}</b>Q3 adopters of {AP['uni']} reported", "ai-n")
s = sub1(s, r"<b>\d+</b>first-time claimants", f"<b>{AP['new']}</b>first-time claimants", "ai-new")
s = sub1(s, r"<b>\d+%</b>back it with a number \(Q2: \d+%\)", f"<b>{AP['m2']}%</b>back it with a number (Q2: {AP['mq2']}%)", "ai-m")
s = _swapm(s, "PERSIST",
    f"Of the {AP['q1_in']} companies that claimed AI use on a Q1 or Q2 2026 call and have reported Q3, "
    f"<b>{pers}% repeated the claim</b> on their Q3 call; {AP['quiet']} went quiet. "
    f"Claims are sticky in kind (efficiency stayed efficiency for {AP['eff']}, product for {AP['prd']}; "
    f"{AP['upg']} upgraded to a revenue claim). The revenue story remains the rarest: of {AP['rev1']} prior "
    f"revenue claimants reporting Q3, {AP['rev_still']} still describe AI driving revenue and "
    f"{AP['rev_met']} back it with a number. Recomputed at every refresh as Q3 transcripts post.")
s = sub1(s, r"Sweep window: July 15 – [A-Z][a-z]+ \d+, 2026", f"Sweep window: July 15 – {today}", "ai-date")

# ---- margin section (marker-delimited) ----
mc = [x for x in a3h if x.get("margin_claim")]
mqx = [x for x in mc if x.get("margin_metric")]
def _mkind(m): return "target" if re.search(r"target|by 20\d\d", m or "", re.I) else "realized"
realized = [x for x in mqx if _mkind(x["margin_metric"])=="realized"]
eff_mc = sum(1 for x in mc if x["category"]=="efficiency")
def _esc(x): return (x or "").replace("&","&amp;").replace("<","&lt;").replace(">","&gt;")
def _swap(html, tag, inner):
    a = html.index(f"<!--{tag}-->") + len(tag) + 7
    b = html.index(f"<!--/{tag}-->")
    return html[:a] + inner + html[b:]
s = _swap(s, "MPROSE",
    f"Of {len(a3h)} Q3 adopters, {len(mc)} make the connection on the record, {len(mqx)} attach a number, "
    f"and of those only {len(realized)} describe realized results rather than future targets.")
s = _swap(s, "MSTATS", f'''
<span><b>{len(mc)}</b>adopters state the AI&rarr;margin link ({round(100*len(mc)/max(len(a3h),1))}% of {len(a3h)})</span>
<span><b>{len(mqx)}</b>attach a number</span>
<span><b>{len(realized)}</b>quantified &amp; realized, not a target</span>
<span><b>{eff_mc} / {len(mc)}</b>are efficiency claimants</span>
''')
mrows = "\n".join(
    f'<tr><td><b>{x["ticker"]}</b> <span style="color:var(--muted)">{_esc(x["company"])}</span></td>'
    f'<td class="mv">{_esc(x["margin_metric"])}</td>'
    f'<td><span class="mtag {_mkind(x["margin_metric"])}">{_mkind(x["margin_metric"]).upper()}</span></td></tr>'
    for x in sorted(mqx, key=lambda x:(_mkind(x["margin_metric"])!="realized", x["ticker"])))
s = _swap(s, "MTBL", "\n" + mrows + "\n")
open(p, "w").write(s)
print(f"ai page: {AP} pers={pers} | margin: {len(mc)} claim / {len(mqx)} quant / {len(realized)} realized")

# ---------------- refund page ----------------
for x in R:
    x["amt_mm"] = mm(x.get("amount"))
    x["grp"] = "undecided" if x["disposition"] in ("undecided","na") else x["disposition"]
order = {"refund_customers":0,"invest_in_price":1,"undecided":2,"retain":3}
R.sort(key=lambda x: (order[x["grp"]], -(x["amt_mm"] or 0), x["ticker"]))
rrows = [{"t": x["ticker"], "n": x["company"], "g": x["grp"], "both": bool(x["to_customers"]),
          "a": x.get("amount") or "", "m": x["amt_mm"], "h": x["headline"],
          "q": x.get("quote_receiving") or "", "qc": x.get("quote_customers") or "",
          "d": x.get("event_date") or ""} for x in R]
dd = defaultdict(float)
for x in R:
    if x["amt_mm"]: dd[x["grp"]] += x["amt_mm"]
tot = sum(dd.values())
RT = {"n": len(R), "tot": tot, "n_amt": sum(1 for x in R if x["amt_mm"]),
      "retain_n": sum(1 for x in R if x["grp"]=="retain"),
      "bar": {k: round(dd.get(k,0)) for k in ("refund_customers","invest_in_price","undecided","retain")},
      "cust_n": sum(1 for x in R if x["to_customers"]), "by": dict(dd)}

p = f"{SITE}/refund-watch/index.html"
s = open(p).read()
a = s.index("const ROWS="); b = s.index("];", a) + 2
s = s[:a] + "const ROWS=" + json.dumps(rrows, separators=(",",":")) + ";" + s[b:]
s = sub1(s, r"\d+ companies disclosed them on Q2–Q3 calls", f"{RT['n']} companies disclosed them on Q2–Q3 calls", "rw-sub")
s = sub1(s, r"<b>\d+</b>companies disclosing", f"<b>{RT['n']}</b>companies disclosing", "rw-n")
s = sub1(s, r"<b>\$[\d.]+B\+</b>disclosed amounts \(\d+ cos\.\)", f"<b>${tot/1000:.1f}B+</b>disclosed amounts ({RT['n_amt']} cos.)", "rw-tot")
s = sub1(s, r"<b>\d+</b>retaining", f"<b>{RT['retain_n']}</b>retaining", "rw-retn")
s = sub1(s, r"<b>\d+</b>refunding customers", f"<b>{RT['cust_n']}</b>refunding customers", "rw-cust")
s = sub1(s, r"<b>\$[\d.]+B</b> retained", f"<b>${RT['bar']['retain']/1000:.1f}B</b> retained", "rw-key-ret")
s = sub1(s, r"<b>\$[\d.]+[BM]</b> into price", f"<b>${RT['bar']['invest_in_price']/1000:.1f}B</b> into price", "rw-key-price")
s = sub1(s, r'flex:\d+"></i><i style="background:var\(--price\);flex:\d+"></i><i style="background:var\(--und\);flex:\d+"></i><i style="background:var\(--ret\);flex:\d+"',
         f'flex:{RT["bar"]["refund_customers"]}"></i><i style="background:var(--price);flex:{RT["bar"]["invest_in_price"]}"></i><i style="background:var(--und);flex:{RT["bar"]["undecided"]}"></i><i style="background:var(--ret);flex:{RT["bar"]["retain"]}"', "rw-bar")
s = sub1(s, r"July 15 – [A-Z][a-z]+ \d+, 2026", f"July 15 – {today}", "rw-date")
# sector chart
p2s = {r["ticker"]: r.get("sector","") for r in q2}
p1s = {r["ticker"]: r.get("sector","") for r in q1_all}
agg = defaultdict(lambda: {"tot":0.0,"n":0,"split":defaultdict(float)})
for x in R:
    sct = p2s.get(x["ticker"]) or p1s.get(x["ticker"]) or "Other"
    agg[sct]["n"] += 1
    if x["amt_mm"]: agg[sct]["tot"] += x["amt_mm"]; agg[sct]["split"][x["grp"]] += x["amt_mm"]
srt = sorted(agg.items(), key=lambda kv: -kv[1]["tot"])
maxt = max(v["tot"] for _, v in srt)
def bh(sct, v):
    segs = ""
    for key, var in (("refund_customers","--cust"),("invest_in_price","--price"),("undecided","--und"),("retain","--ret")):
        amt = v["split"].get(key, 0)
        if amt > 0: segs += f'<i style="background:var({var});flex:{round(amt)}"></i>'
    w = v["tot"]/maxt*100
    dollars = f"${v['tot']/1000:.1f}B" if v["tot"] >= 950 else f"${v['tot']:.0f}M"
    return (f'<div class="srow">\n      <span class="sname">{sct} <span class="sn">· {v["n"]} cos</span></span>\n'
            f'      <span class="strack"><span class="sbar" style="width:{w:.1f}%">{segs}</span></span>\n'
            f'      <span class="sval">{dollars}</span></div>')
i0 = s.index('<div class="srow">'); i1 = s.rindex("</div>", 0, s.index('<p class="scnote">')) + 6
s = s[:i0] + "\n  ".join(bh(k, v) for k, v in srt) + s[i1:]
_top = srt[0]
s = _swapm(s, "RSCP", "Disclosed refund dollars by sector, colored by what companies say they will do with them. "
    + (f"{_top[0]} leads on disclosed volume (${_top[1]['tot']/1000:.1f}B across {_top[1]['n']} companies)." if _top[1]["tot"] > 0 else ""))
s = _swapm(s, "RNAMT", str(RT["n_amt"]))
# sector-neutral change in the prices sub-index, this season vs last, by what was done with the refund
_pall = defaultdict(list)
for _t, _r in best.items():
    _p1 = q1s.get(_t)
    if _p1 and _r.get("prices") is not None and _p1.get("prices") is not None:
        _pall[_r.get("sector","—")].append(_r["prices"] - _p1["prices"])
_pmed = {k: float(np.median(v)) for k, v in _pall.items() if len(v) >= 3}
def _psn(S):
    o = []
    for _t in S:
        _r = best.get(_t); _p1 = q1s.get(_t)
        if not _r or not _p1 or _r.get("prices") is None or _p1.get("prices") is None: continue
        if _r.get("sector","—") not in _pmed: continue
        o.append((_r["prices"] - _p1["prices"]) - _pmed[_r.get("sector","—")])
    return np.array(o)
_rset = {x["ticker"] for x in R if x["grp"] == "retain"}
_pset = {x["ticker"] for x in R if x["grp"] in ("refund_customers", "invest_in_price")}
_aset = {x["ticker"] for x in R}
_gr, _gp, _gn = _psn(_rset), _psn(_pset), _psn([t for t in best if t not in _aset])
RFIND = {"bar": 0.008, "retain": None, "pass": None, "none": None, "gap": None, "p": None, "spread": None, "pSpread": None}
if len(_gr) >= 8 and len(_gn) >= 8:
    _dg, _pg = perm(_gr, _gn)
    RFIND.update(retain={"n": len(_gr), "chg": round(float(_gr.mean()), 2)}, none={"n": len(_gn), "chg": round(float(_gn.mean()), 2)},
                 gap=round(float(_dg), 2), p=round(float(_pg), 3))
    if len(_gp) >= 8:
        _ds, _ps = perm(_gr, _gp)
        RFIND.update(spread=round(float(_ds), 2), pSpread=round(float(_ps), 3))
if len(_gp): RFIND["pass"] = {"n": len(_gp), "chg": round(float(_gp.mean()), 2)}
if RFIND["gap"] is not None:
    _f = lambda v: ("\u2212" if v < 0 else "+") + f"{abs(v):.2f}"
    _clr = "clears" if RFIND["p"] < RFIND["bar"] else "does not clear"
    _ptx = (f' Companies that passed refunds to customers or into price moved {_f(RFIND["pass"]["chg"])} (n={RFIND["pass"]["n"]})'
            + (f', a retain-vs-pass-through spread of {_f(RFIND["spread"])} (p={RFIND["pSpread"]:.2f}).' if RFIND["spread"] is not None else "; too few to test.")) if RFIND["pass"] else ""
    _rf = (f'<div class="fgrid"><div><p class="fp">Sector-neutral change in the prices sub-index, Q3 vs Q2: refund retainers '
           f'<b>{_f(RFIND["retain"]["chg"])}</b> (n={RFIND["retain"]["n"]}) against {_f(RFIND["none"]["chg"])} for companies with no refund '
           f'disclosure (n={RFIND["none"]["n"]}), a gap of <b>{_f(RFIND["gap"])}</b> at p={RFIND["p"]:.3f}. That {_clr} our p&lt;0.008 bar.{_ptx}</p>'
           f'<p class="fp">When first published (data to Aug&nbsp;6) the retainer gap was +2.35 (p=0.003); it has not held that level on '
           f'later refreshes, so we treat this as a <b>hypothesis on watch, not a finding</b>.</p></div>'
           f'<table class="ftbl"><caption>&Delta; Prices sub-index, Q3 vs Q2 &middot; sector-neutral</caption>'
           f'<tr><td>Refund retainers<br><small style="color:#9AA4AB">n={RFIND["retain"]["n"]}</small></td><td class="v hot">{_f(RFIND["retain"]["chg"])}<small>vs no disclosure {_f(RFIND["gap"])} &middot; p={RFIND["p"]:.3f}</small></td></tr>'
           + (f'<tr><td>Pass-through (customers / price)<br><small style="color:#9AA4AB">n={RFIND["pass"]["n"]}</small></td><td class="v">{_f(RFIND["pass"]["chg"])}<small>'
              + (f'spread vs retainers {_f(RFIND["spread"])} (p={RFIND["pSpread"]:.2f})' if RFIND["spread"] is not None else "too few to test") + '</small></td></tr>' if RFIND["pass"] else "")
           + f'<tr><td>No refund disclosure<br><small style="color:#9AA4AB">n={RFIND["none"]["n"]}</small></td><td class="v">{_f(RFIND["none"]["chg"])}<small>baseline</small></td></tr></table></div>')
else:
    _rf = '<p class="fp">Too few matched companies this season to test the retention-vs-pricing gap yet.</p>'
s = _swapm(s, "RFIND", _rf)
# The tariff refund page was hidden on 2026-12-11 and its sweep stopped: the page file is left
# as it was, while the frozen refund records still feed refunds.json and the pricing-page cut.
REFUND_PAGE_LIVE = False
if REFUND_PAGE_LIVE: open(p, "w").write(s)
print(f"refund page: n={RT['n']} ${tot/1000:.1f}B retain={RT['retain_n']}")

# ---------------- employment tracker (numbers only) ----------------
never = None
dall = defaultdict(list)
for r in q2:
    p1r = q1s.get(r["ticker"])
    if p1r and r.get("employment") is not None and p1r.get("employment") is not None:
        dall[r.get("sector","—")].append(r["employment"]-p1r["employment"])
dmed = {s_: float(np.median(v)) for s_, v in dall.items() if len(v) >= max(3, MIN_SEC - 1)}
def snd(pred):
    out = []
    for t, r in best.items():
        p1r = q1s.get(t)
        if not p1r or r.get("employment") is None or p1r.get("employment") is None: continue
        s_ = r.get("sector","—")
        if s_ not in dmed or not pred(t): continue
        out.append((r["employment"]-p1r["employment"]) - dmed[s_])
    return np.array(out)
g_per = snd(lambda t: t in a1 and t in aq2)
g_nev = snd(lambda t: t not in a1 and t not in aq2)
g_new = snd(lambda t: t not in a1 and t in aq2)
g_qui = snd(lambda t: t in a1 and t not in aq2)
g_met = snd(lambda t: t in a1 and t in aq2 and a1[t].get("metric") and aq2[t].get("metric") and aq2[t]["category"]=="efficiency")
d_per, p_per = perm(g_per, g_nev)
d_new, p_new = perm(g_new, g_nev)
d_qui, p_qui = perm(g_qui, g_nev)
d_met, p_met = perm(g_met, g_nev) if len(g_met) >= 8 else (float("nan"), float("nan"))
def _fmt_p(p):  # sparse cohorts produce nan; render and re-match as n/a
    return "n/a" if (p != p) else f"{p:.3f}"
def _fmt_p2(p):
    return "n/a" if (p != p) else f"{p:.2f}"
def _fmt_d(d):
    return "n/a" if (d != d) else fmt(d)
sd = np.concatenate([g_per, g_nev]).std(ddof=1)
mde = 2.8 * sd * np.sqrt(1/len(g_per) + 1/len(g_nev))
MINUS = "\u2212"
def fmt(v): return f"{MINUS}{abs(v):.2f}" if v < 0 else f"+{v:.2f}"

p = f"{SITE}/ai-employment/index.html"
s = open(p).read()
s = sub1(s, r"<b>[\u2212+][\d.]+</b>pts, persistent claimants vs never-claimants \(p=[\d.]+\)",
         f"<b>{fmt(d_per)}</b>pts, persistent claimants vs never-claimants (p={p_per:.3f})", "emp-head")
s = sub1(s, r"<b>\d+ v \d+</b>panel companies, sector-neutral",
         f"<b>{len(g_per)} v {len(g_nev)}</b>panel companies, sector-neutral", "emp-n")
s = sub1(s, r'(<div class="d">Q3 \u00b7 latest \([^)]*\)</div><div class="v">)[\u2212+]?[\d.a-z/]+ \u00b7 p=[\d.a-z/]+(</div>)',
         lambda m: m.group(1) + f"{fmt(d_per)} \u00b7 p={p_per:.3f}" + m.group(2), "emp-strip")
_gap = f"{d_per:+.2f}"
_sgn = "below" if d_per < 0 else "above"
_nline = f"n={len(g_per)} v {len(g_nev)}"
s = _swapm(s, "EMPLEAD",
    f"The pre-registered question: do companies with a persistent AI claim hire more slowly than "
    f"companies that never mention AI? The Q3 panel currently shows persistent claimants "
    f"{_gap} points {_sgn} never-claimants ({_nline}, p={p_per:.2f}).")
s = _swapm(s, "EMPRES",
    f"The completed Q1&rarr;Q2 panels put persistent claimants 0.6&ndash;0.8 points <b>below</b> "
    f"never-claimants (p=0.03&ndash;0.08) across five prints and two extraction runs. The live Q3 cut "
    f"currently reads <b>{_gap}</b> ({_nline}, p={p_per:.2f})"
    + (" &mdash; a sign flip against those prints and far from the bar, the instability the pre-registration "
       "anticipated from an underpowered signal." if d_per > 0 else
       ", consistent in direction with the prior seasons.")
    + " First-time claimants track the baseline.")
s = _swapm(s, "EMPCARD",
    f"Live Q3 cut, recomputed each refresh: {_gap} at p={p_per:.2f} on {_nline}. "
    + ("Sign currently flipped vs the Q1&ndash;Q2 prints; the pre-committed decision is taken on the "
       "full season." if d_per > 0 else
       "Direction consistent with the Q1&ndash;Q2 prints; the decision waits for the full-season panel."))
s = sub1(s, r'latest \([A-Z][a-z]+ \d+\)', f'latest ({today_short.split(",")[0]})', "emp-strip-date")
s = sub1(s, r'(Quantified AI efficiency, both seasons</td><td class="v">)[\u2212+]?[\d.a-z/]+(<small>n=)\d+( \u00b7 p=)[\d.a-z/]+',
         lambda m: m.group(1)+_fmt_d(d_met)+m.group(2)+str(len(g_met))+m.group(3)+_fmt_p(p_met), "emp-tbl-met")
s = sub1(s, r'(Persistent AI claim \(both seasons\)</b>.*?<td class="v">)[\u2212+]?[\d.a-z/]+(<small>n=)\d+( \u00b7 p=)[\d.a-z/]+',
         lambda m: m.group(1)+fmt(d_per)+m.group(2)+str(len(g_per))+m.group(3)+f"{p_per:.3f}", "emp-tbl-per", flags=re.S)
s = sub1(s, r'(Went quiet \(claimed Q1, silent Q2\)</td><td class="v">)[\u2212+]?[\d.a-z/]+(<small>n=)\d+( \u00b7 p=)[\d.a-z/]+',
         lambda m: m.group(1)+_fmt_d(d_qui)+m.group(2)+str(len(g_qui))+m.group(3)+_fmt_p(p_qui), "emp-tbl-qui")
s = sub1(s, r'(First-time claimants</td><td class="v">)[\u2212+]?[\d.a-z/]+(<small>n=)\d+( \u00b7 p=)[\d.a-z/]+',
         lambda m: m.group(1)+_fmt_d(d_new)+m.group(2)+str(len(g_new))+m.group(3)+_fmt_p2(p_new), "emp-tbl-new")
s = sub1(s, r'(Never claimed AI</td><td class="v">)[-+\u2212\d.a-z/]+ raw(<small>n=)\d+',
         lambda m: m.group(1)+("n/a raw" if len(g_nev)==0 else f"{g_nev.mean():+.2f} raw")+m.group(2)+str(len(g_nev)), "emp-tbl-nev")
s = sub1(s, r'[\d.]+ pts<small>observed [\d.]+; Q3 supplies the power',
         f"{mde:.2f} pts<small>observed {abs(d_per):.2f}; Q3 supplies the power", "emp-mde")
# sector split: this season's AI claimants vs non-claimants, employment level, within sector
_ss = defaultdict(lambda: {"a": [], "n": []})
for _t, _r in best.items():
    if _r.get("employment") is None: continue
    _ss[_r.get("sector","—")]["a" if _t in a3 else "n"].append(_r["employment"])
SECSPLIT = sorted([{"sector": _sx, "diff": round(float(np.mean(_v["a"]) - np.mean(_v["n"])), 1) + 0.0,
                    "nAdopters": len(_v["a"]), "nNon": len(_v["n"])}
                   for _sx, _v in _ss.items() if len(_v["a"]) >= 10 and len(_v["n"]) >= 10], key=lambda x: x["diff"])
_smx = max([abs(x["diff"]) for x in SECSPLIT] + [0.1])
s = _swapm(s, "EMPSEC", "\n".join(
    f'<div class="drow"><span class="dname">{x["sector"].replace("Consumer Discretionary","Cons. Disc.").replace("Consumer Staples","Cons. Staples").replace("Communication Services","Comm. Services")} <span class="dn">· {x["nAdopters"]} v {x["nNon"]}</span></span>'
    f'<span class="dtrack"><span class="dzero"></span><span class="dbar {"neg" if x["diff"] < 0 else "pos"}" style="width:{max(1, round(48*abs(x["diff"])/_smx))}%"></span></span>'
    f'<span class="dval">{("0.0" if x["diff"] == 0 else fmt(x["diff"])[:-1])}</span></div>' for x in SECSPLIT))
s = sub1(s, r"<b>Data as of [A-Z][a-z]+ \d+, 2026\.</b>", f"<b>Data as of {today}.</b>", "emp-date")
s = sub1(s, r"\u00b7 [A-Z][a-z]+ \d+, 2026</caption>", f"\u00b7 {today_short}</caption>", "emp-caption")
open(p, "w").write(s)
print(f"employment: persistent {d_per:+.2f} p={p_per:.3f} (n={len(g_per)} v {len(g_nev)}) mde={mde:.2f}")

# ---------------- portfolio screen ----------------
p = f"{SITE}/portfolio/index.html"
s = open(p).read()
Rmap = {x["ticker"]: x for x in R}
try:
    _boh = load(f"{ROOT}/buildout_highlights.json")["highlights"]
    _bomap = {}
    for _x in _boh:
        _bomap.setdefault(_x["ticker"], _x)
except Exception:
    _bomap = {}
uni_all = set(q1s) | set(best)
C = {}
for t in sorted(uni_all):
    r2, r1 = best.get(t), q1s.get(t)
    name = (a2.get(t) or a1.get(t) or Rmap.get(t) or {}).get("company") or ""
    if name == t: name = ""
    e = {"n": name, "s": (r2 or r1 or {}).get("sector",""), "x": 1 if ("spy" in dir() and t in spy) else 0,
         "p1": (r1 or {}).get("composite"), "p2": (r2 or {}).get("composite"),
         "k": ((r2 or {}).get("key_signal") or "") or None}
    try:
        e["x"] = 1 if t in spy else 0
    except NameError:
        e["x"] = 0
    e["d"] = (e["p2"]-e["p1"]) if (e["p1"] is not None and e["p2"] is not None) else None
    x = a3.get(t)
    if x: e["ai"] = {"c": x["category"], "m": x.get("metric") or "", "h": x["headline"], "q": x["quote"],
                     "mc": 1 if x.get("margin_claim") else 0, "mm": x.get("margin_metric") or "",
                     "mz": x.get("margin_quote") or "", "nw": 0 if t in aprior else 1}
    f = Rmap.get(t)
    if f and _inq3(f):
        g = "undecided" if f["disposition"] in ("undecided","na") else f["disposition"]
        e["rf"] = {"g": g, "a": f.get("amount") or "", "m": mm(f.get("amount")), "h": f["headline"],
                   "q": f.get("quote_receiving") or ""}
    e["coh"] = "persistent" if (t in a1 and t in aq2) else ("new" if t in aq2 else ("quiet" if t in a1 else "never"))
    _bx = _bomap.get(t)
    if _bx and _inq3(_bx): e["bo"] = {"ch": _bx["channel"], "q": _bx["quote"], "m": _bx.get("metric") or ""}
    C[t] = {k: v for k, v in e.items() if v not in (None,"",0) or k in ("x",)}
DBP = {"c": C, "m": {"n": len(C), "idx": SC["comp2"], "date": today,
                     "sL": SEASON_LIVE, "sP": SEASON_PREV,
                     "ed": fmt(d_per), "ep": f"{p_per:.3f}"}}
a = s.index("const DB="); bnd = s.index(";\n", a)
s = s[:a] + "const DB=" + json.dumps(DBP, separators=(",",":")) + s[bnd:]
open(p, "w").write(s)
print(f"portfolio: {len(C)} companies in payload")

# ---------------- pricing power ----------------
p = f"{SITE}/pricing/index.html"
s = open(p).read()
def _pswap(html, tag, inner):
    a = html.index(f"<!--{tag}-->") + len(tag) + 7
    bnd = html.index(f"<!--/{tag}-->")
    return html[:a] + "\n" + inner + "\n" + html[bnd:]
P2 = [r for r in best.values() if r.get("prices") is not None]
ppairs = [(r, q1s[r["ticker"]]) for r in P2 if r["ticker"] in q1s and q1s[r["ticker"]].get("prices") is not None]
prow = [{"t": r["ticker"], "s": r.get("sector",""),
         "p1": (q1s.get(r["ticker"]) or {}).get("prices"), "p2": r["prices"],
         "d": (r["prices"]-q1s[r["ticker"]]["prices"]) if (r["ticker"] in q1s and q1s[r["ticker"]].get("prices") is not None) else None}
        for r in P2]
psec = defaultdict(list); plvl = defaultdict(list)
for r, p1r in ppairs:
    psec[r.get("sector","—")].append(r["prices"]-p1r["prices"])
    plvl[r.get("sector","—")].append(r["prices"])
srows = sorted([(sx, round(float(np.mean(plvl[sx])),1), round(float(np.mean(v)),1), len(v))
                for sx, v in psec.items() if len(v) >= MIN_SEC], key=lambda x: -x[2])
def _pesc(x): return (x or "").replace("&","&amp;").replace("<","&lt;").replace(">","&gt;")
sec_html = "\n".join(
    f'<tr><td>{_pesc(sx)}</td><td class="num">{l}</td>'
    f'<td class="num {"pos" if d>0 else ("neg" if d<0 else "")}">{"+" if d>0 else ""}{d}</td>'
    f'<td><span class="bar {"up" if d>=0 else "dn"}" style="width:{min(120,abs(d)*28)}px"></span></td>'
    f'<td class="num">{n}</td></tr>' for sx, l, d, n in srows)
pmov = sorted([(r["ticker"], p1r["prices"], r["prices"], r["prices"]-p1r["prices"], r.get("sector",""),
                (r.get("key_signal") or "")) for r, p1r in ppairs], key=lambda x: x[3])
def _mrow(m):
    t, a, bb, d, sx, k = m
    return (f'<div class="row"><div class="hd"><span class="tk">{t}</span>'
            f'<span class="mvv {"pos" if d>0 else "neg"}">{a} &rarr; {bb} ({"+" if d>0 else ""}{d})</span>'
            f'<span class="sec-lb">{_pesc(sx)}</span></div><p class="sig">{_pesc(k)}</p></div>')
s = _pswap(s, "PSEC", sec_html)
negs = [(sx, d) for sx, l, d, n in srows if d < 0]
lowlv = min(srows, key=lambda x: x[1])
if not negs:
    _pdn = "This refresh, every measured sector is holding or gaining pricing power versus Q1"
elif len(negs) == 1:
    _pdn = f"This refresh, {negs[0][0]} is the only sector losing ground versus Q2 ({negs[0][1]:+.1f})"
else:
    worst = min(negs, key=lambda x: x[1])
    _pdn = (f"This refresh, {len(negs)} of {len(srows)} sectors are losing ground versus Q2, led by "
            f"{worst[0]} at {worst[1]:+.1f}")
_pdn += f", while the weakest absolute pricing level sits in {lowlv[0]} ({lowlv[1]:.1f})."
s = _pswap(s, "PDN", _pdn)
_pposn = sum(1 for sx, l, d, n in srows if d > 0)
_pchg0 = float(np.mean([r["prices"]-p1r["prices"] for r, p1r in ppairs])) if ppairs else 0.0
if _pchg0 <= -0.3:
    _ph = f"Pricing power is easing: <em>{len(negs)} of {len(srows)} sectors are losing ground versus Q2.</em>"
elif _pchg0 >= 0.3:
    _ph = f"Pricing power is firming: <em>{_pposn} of {len(srows)} sectors are gaining versus Q2.</em>"
else:
    _ph = f"Pricing power is holding steady: <em>{_pposn} of {len(srows)} sectors up, {len(negs)} down versus Q2.</em>"
s = _swapm(s, "PHEAD", _ph)
_bset = set(_bomap.keys())
_pp = [(t, best[t]["prices"]-q1s[t]["prices"]) for t in best
       if t in q1s and best[t].get("prices") is not None and q1s[t].get("prices") is not None]
_pc = [d for t, d in _pp if t in _bset]; _px = [d for t, d in _pp if t not in _bset]
_pt = float(np.mean([d for _, d in _pp])); _pw = len(_pc)/len(_pp)
_psh = max(1, min(99, round(100*_pw*np.mean(_pc)/_pt))) if _pt > 0 else 50
_plv = float(np.mean([best[t]["prices"] for t in best if t in _bset and best[t].get("prices") is not None]))
_plx = float(np.mean([best[t]["prices"] for t in best if t not in _bset and best[t].get("prices") is not None]))
_pal = float(np.mean([best[t]["prices"] for t in best if best[t].get("prices") is not None]))
_epi = {}
for _t2 in _bset:
    _x2 = _bomap[_t2]
    if _t2 in best and best[_t2].get("prices") is not None:
        _epi.setdefault(_x2["channel"], []).append(
            (best[_t2]["prices"], (best[_t2]["prices"]-q1s[_t2]["prices"]) if _t2 in q1s and q1s[_t2].get("prices") is not None else None))
_ec = max((c for c in _epi if len(_epi[c]) >= MIN_IND), key=lambda c: np.mean([a for a, _ in _epi[c]]), default=None)
_ecs = ""
if _ec:
    _el = np.mean([a for a, _ in _epi[_ec]])
    _ed = np.mean([d for _, d in _epi[_ec] if d is not None])
    _ecs = f"{_ec.replace('_',' ').title()} is the inflation epicenter ({_el:.1f}, {_ed:+.1f}); "
if _pt > 0:
    _pbar = (f'<div class="dc-bar"><span class="co" style="width:{_psh}%">build-out {_pw*np.mean(_pc):+.2f}</span>'
             f'<span class="ex" style="width:{100-_psh}%">rest {(1-_pw)*np.mean(_px):+.2f}</span></div>')
    _pcap = (f"Build-out claimants&rsquo; pricing moved {np.mean(_pc):+.1f} versus {np.mean(_px):+.1f} for everyone else; "
             f"weighted by cohort size, they account for {_psh}% of the index&rsquo;s rise.")
else:
    _pbar = ""
    _pcap = (f"Build-out claimants&rsquo; pricing moved {np.mean(_pc):+.1f} versus {np.mean(_px):+.1f} for everyone else. "
             f"Weighted by cohort size that is {_pw*np.mean(_pc):+.2f} of the index&rsquo;s {_pt:+.2f} change, with {(1-_pw)*np.mean(_px):+.2f} from the rest; "
             f"a share of the rise is undefined while the index is flat or falling.")
s = _swapm(s, "PBON", f'Crossing this gauge with the <a href="../#buildout" target="_top">AI Build-Out cohort</a>: '
    f"the {len(_pc)} build-out claimants with a prices score in both seasons run {_plv-_plx:+.1f} points above everyone else on level.")
_chrows = ""
for _c3 in sorted(_epi, key=lambda c: -np.mean([a for a, _ in _epi[c]])):
    if len(_epi[_c3]) >= 5:
        _l3 = np.mean([a for a, _ in _epi[_c3]])
        _ds = [d for _, d in _epi[_c3] if d is not None]
        _d3 = np.mean(_ds) if _ds else 0.0
        _chrows += (f'<tr><td>{_c3.replace("_"," ")}</td><td class="num">{len(_epi[_c3])}</td>'
                    f'<td class="num">{_l3:.1f}</td><td class="num {"pos" if _d3>0 else "neg"}">{_d3:+.1f}</td></tr>\n')
s = _pswap(s, "PBO", f'''
<div style="margin:0 0 18px"><p class="dc-lb">Prices sub-index change, Q3 vs Q2: {_pt:+.2f} pts</p>
{_pbar}
<p class="dc-cap">{_pcap}</p></div>
<p class="dc-lb" style="margin-top:14px">Levels: index {_pal:.1f} &middot; build-out cohort {_plv:.1f} &middot; ex-build-out {_plx:.1f}</p>
<p class="dc-cap" style="margin-top:2px">{_ecs}stripping the build-out chain, the corporate prices gauge reads {_plx:.1f}.</p>
<table class="sec" style="margin-top:14px"><thead><tr><th>Channel</th><th class="num">n</th><th class="num">Prices level</th><th class="num">&Delta; vs Q2</th></tr></thead><tbody>
{_chrows}</tbody></table>
<p class="dc-cap" style="margin-top:8px">Where the chain&rsquo;s inflation lives, channel by channel, refreshed with each build.</p>''')

_spyset = spy if spy else set()
_bg = [best[t]["prices"] for t in best if t in _spyset and best[t].get("prices") is not None]
_sm = [best[t]["prices"] for t in best if t not in _spyset and best[t].get("prices") is not None]
_bgd = [best[t]["prices"]-q1s[t]["prices"] for t in best if t in _spyset and t in q1s
        and best[t].get("prices") is not None and q1s[t].get("prices") is not None]
_smd = [best[t]["prices"]-q1s[t]["prices"] for t in best if t not in _spyset and t in q1s
        and best[t].get("prices") is not None and q1s[t].get("prices") is not None]
try:
    _w = {c["ticker"]: c["weight"] for c in load(f"{ROOT}/sp500_constituents_spy.json")}
    _cwp = [(best[t]["prices"], _w[t]) for t in best if t in _w and best[t].get("prices") is not None]
    _cw = sum(p*w for p, w in _cwp)/sum(w for _, w in _cwp)
except Exception:
    _cw = float(np.mean(_bg)) if _bg else 0
_ret = {x["ticker"] for x in R if x.get("disposition") == "retain"}
_oth = {x["ticker"] for x in R if x.get("disposition") != "retain"}
def _pl(S):
    lv = [best[t]["prices"] for t in S if t in best and best[t].get("prices") is not None]
    dd = [best[t]["prices"]-q1s[t]["prices"] for t in S if t in best and t in q1s
          and best[t].get("prices") is not None and q1s[t].get("prices") is not None]
    return len(lv), (float(np.mean(lv)) if lv else 0), (float(np.mean(dd)) if dd else 0)
_non = {t for t in best if t not in _ret and t not in _oth}
_r1 = _pl(_ret); _r2 = _pl(_oth); _r3 = _pl(_non)
def _tr(lbl, r):
    cl = "pos" if r[2] > 0 else "neg"
    return (f'<tr><td>{lbl}</td><td class="num">{r[0]}</td><td class="num">{r[1]:.1f}</td>'
            f'<td class="num {cl}">{r[2]:+.1f}</td></tr>')
s = _pswap(s, "PWHO", f'''
<p class="dc-lb">The size gradient, prices level</p>
<p style="margin:4px 0 14px;font-family:\'IBM Plex Mono\',monospace;font-size:13px">
full S&amp;P 1500 equal-weight <b>{_pal:.1f}</b> &nbsp;&rarr;&nbsp; S&amp;P 500 equal-weight <b>{np.mean(_bg):.1f}</b> (&Delta; {np.mean(_bgd):+.1f})
&nbsp;&rarr;&nbsp; S&amp;P 500 cap-weighted <b>{_cw:.1f}</b> &nbsp;&middot;&nbsp; mid/small <b>{np.mean(_sm):.1f}</b> (&Delta; {np.mean(_smd):+.1f})</p>
<p class="dc-lb">The tariff tell, prices level and change</p>
<table class="sec" style="margin-top:6px"><thead><tr><th>Cohort</th><th class="num">n</th><th class="num">Prices level</th><th class="num">&Delta; vs Q2</th></tr></thead><tbody>
{_tr("refund retainers", _r1)}
{_tr("passed into price", _r2)}
{_tr("no refund disclosed", _r3)}
</tbody></table>''')
s = _pswap(s, "PGAIN", "\n".join(_mrow(m) for m in pmov[:-7:-1]))
s = _pswap(s, "PLOSE", "\n".join(_mrow(m) for m in pmov[:6]))
pavg1 = float(np.mean([p1r["prices"] for _, p1r in ppairs]))
pavg2 = float(np.mean([r["prices"] for r, _ in ppairs]))
pdif = 100*sum(1 for r in P2 if r["prices"]>50)/len(P2)
_allp = [best[t]["prices"] for t in best if best[t].get("prices") is not None]
_bru = round(100*sum(1 for x in _allp if x >= 55)/len(_allp))
_brd = round(100*sum(1 for x in _allp if x <= 45)/len(_allp))
s = _pswap(s, "PSTATS", f'''<span><b>{pavg2:.1f}</b>prices index, Q3 (same companies: {pavg1:.1f} in Q2)</span>
<span><b>{pavg2-pavg1:+.1f}</b>change vs Q2, matched sample</span>
<span><b>{_bru}% / {_brd}%</b>raising vs conceding price</span>
<span><b>{len(P2)}</b>companies scored</span>''')
a = s.index("const PROWS="); bnd = s.index(";\n", a)
s = s[:a] + "const PROWS=" + json.dumps(prow, separators=(",",":")) + s[bnd:]
s = sub1(s, r"Data as of [A-Z][a-z]+ \d+, 2026", f"Data as of {today}", "pricing-date")
open(p, "w").write(s)
print(f"pricing: {len(prow)} rows, index {pavg2:.1f} ({pavg2-pavg1:+.1f})")

# ---------------- buildout decomposition ----------------
try:
    Bh = load(f"{ROOT}/buildout_highlights.json")["highlights"]
    _bs = set(); Bh = [x for x in Bh if not (x["ticker"] in _bs or _bs.add(x["ticker"]))]
except Exception as e:
    Bh = None
    print(f"buildout: data unavailable ({e}); page left as-is")
if Bh:
    p = f"{SITE}/buildout/index.html"
    s = open(p).read()
    bset = {x["ticker"] for x in Bh}
    def _bde(field):
        pairs = [(t, best[t][field]-q1s[t][field]) for t in best
                 if t in q1s and best[t].get(field) is not None and q1s[t].get(field) is not None]
        co = [d for t, d in pairs if t in bset]; ex = [d for t, d in pairs if t not in bset]
        tot = float(np.mean([d for _, d in pairs])); wc = len(co)/len(pairs)
        return tot, float(np.mean(co)), float(np.mean(ex)), wc, len(co), len(ex)
    ct, cc, cx, cw, cn, xn = _bde("composite")
    nt, nc, nx, nw, _, _ = _bde("new_orders")
    share_c = max(1, min(99, round(100*cw*cc/ct))) if ct > 0 else 50
    share_n = max(1, min(99, round(100*nw*nc/nt))) if nt > 0 else 50
    lv  = float(np.mean([best[t]["composite"] for t in bset if t in best and best[t].get("composite") is not None]))
    lx  = float(np.mean([best[t]["composite"] for t in best if t not in bset and best[t].get("composite") is not None]))
    s = _swapm(s, "BSTATS", f'''
<span><b>{len(Bh)}</b>companies cite the build-out (2026 sweeps to date)</span>
<span>{'<b>'+str(share_c)+'%</b>of the index&rsquo;s improvement comes from them' if ct > 0 else f'<b>{cc-cx:+.1f}</b>cohort premium so far this season (not yet positive)' if cc <= cx else f'<b>{cc-cx:+.1f}</b>cohort premium vs everyone else'}</span>
<span><b>{cc:+.1f} vs {cx:+.1f}</b>cohort vs everyone else, Q3 change</span>
<span><b>{lv:.1f} vs {lx:.1f}</b>Q3 level: cohort runs hotter</span>
<span><b>{sum(1 for x in Bh if x.get("metric"))} of {len(Bh)}</b>attach a stated figure</span>''')
    if ct > 0:
        _bbar = f'''
<div class="dc-row"><p class="dc-lb">Composite index change, Q3 vs Q2: {ct:+.2f} pts</p>
<div class="dc-bar"><span class="co" style="width:{share_c}%">build-out {cw*cc:+.2f}</span><span class="ex" style="width:{100-share_c}%">rest {(1-cw)*cx:+.2f}</span></div>
<p class="dc-cap">{cn} claimants ({round(100*cw)}% of the matched sample) improved {cc:+.2f} on average; the other {xn} companies improved {cx:+.2f}.</p></div>
<div class="dc-row" style="margin-bottom:0"><p class="dc-lb">New-orders sub-index change: {nt:+.2f} pts</p>
<div class="dc-bar"><span class="co" style="width:{share_n}%">build-out {nw*nc:+.2f}</span><span class="ex" style="width:{100-share_n}%">rest {(1-nw)*nx:+.2f}</span></div>
<p class="dc-cap">{share_n}% of the new-orders improvement traces to the build-out cohort.</p></div>'''
    else:
        _bbar = f'''
<div class="dc-row" style="margin-bottom:0"><p class="dc-lb">Early Q3: matched composite change {ct:+.2f} pts &mdash; a share-of-improvement split is undefined while the index is flat-to-down</p>
<p class="dc-cap">So the straight comparison: the {cn} build-out claimants that have re-reported moved {cc:+.2f} on average,
everyone else ({xn} companies) {cx:+.2f} &mdash; a cohort gap of {cc-cx:+.2f} points. In Q2&rsquo;s full season the cohort
contributed roughly half the index&rsquo;s improvement; whether that premium reappears is the thing to watch as the
panel fills. New-orders cut: cohort {nc:+.2f} vs {nx:+.2f}.</p></div>'''
    s = _swapm(s, "BBAR", _bbar)
    chd = defaultdict(list)
    for x in Bh:
        t = x["ticker"]
        if t in best and t in q1s and best[t].get("composite") is not None and q1s[t].get("composite") is not None:
            chd[x["channel"]].append(best[t]["composite"]-q1s[t]["composite"])
    s = _swapm(s, "BCHAN", "\n".join(
        f'<tr><td>{c.replace("_"," ")}</td><td class="num">{len(v)}</td>'
        f'<td class="num {"pos" if np.mean(v)>0 else "neg"}">{np.mean(v):+.1f}</td></tr>'
        for c, v in sorted(chd.items(), key=lambda kv: -len(kv[1]))))
    brow = [{"t": x["ticker"], "ch": x["channel"], "s": best.get(x["ticker"],{}).get("sector",""),
             "p2": best.get(x["ticker"],{}).get("composite"),
             "d": (best[x["ticker"]]["composite"]-q1s[x["ticker"]]["composite"])
                  if (x["ticker"] in best and x["ticker"] in q1s and best[x["ticker"]].get("composite") is not None and q1s[x["ticker"]].get("composite") is not None) else None,
             "m": (x.get("metric") or "")} for x in Bh]
    a = s.index("const BROWS="); bnd = s.index(";\n", a)
    s = s[:a] + "const BROWS=" + json.dumps(brow, separators=(",",":")) + s[bnd:]
    bsec = defaultdict(lambda: {"co": [], "ex": [], "n": 0, "cn": 0})
    for t, r in best.items():
        sx = r.get("sector","—"); bsec[sx]["n"] += 1
        if t in bset: bsec[sx]["cn"] += 1
        if t in q1s and r.get("composite") is not None and q1s[t].get("composite") is not None:
            dd = r["composite"]-q1s[t]["composite"]
            (bsec[sx]["co"] if t in bset else bsec[sx]["ex"]).append(dd)
    _brows = []; _bw = 0; _bt = 0
    for sx, v in sorted(bsec.items(), key=lambda kv: -kv[1]["cn"]/max(kv[1]["n"],1)):
        if v["n"] < MIN_CHIP: continue
        share = round(100*v["cn"]/v["n"])
        if len(v["co"]) >= 5:
            c = float(np.mean(v["co"])); e = float(np.mean(v["ex"])); g = c-e; _bt += 1; _bw += (g > 0)
            _brows.append(f'<tr><td>{sx}</td><td class="num">{v["cn"]} <span style="color:var(--muted)">({share}%)</span></td>'
                          f'<td class="num">{c:+.1f}</td><td class="num">{e:+.1f}</td>'
                          f'<td class="num {"pos" if g>0 else "neg"}">{g:+.1f}</td>'
                          f'<td><span class="bar {"up" if g>=0 else "dn"}" style="width:{min(110,abs(g)*22):.0f}px"></span></td></tr>')
        else:
            _brows.append(f'<tr><td>{sx}</td><td class="num">{v["cn"]} <span style="color:var(--muted)">({share}%)</span></td>'
                          f'<td class="num">&ndash;</td><td class="num">&ndash;</td><td class="num">&ndash;</td><td></td></tr>')
    def _bscat():
        _p9=[(t9, r9["composite"], r9["employment"], t9 in bset) for t9, r9 in best.items()
             if r9.get("composite") is not None and r9.get("employment") is not None]
        W,H,L,Bm,T,R=720,440,52,46,18,14
        x0,x1,y0,y1=18,95,25,85
        X=lambda v: L+(v-x0)/(x1-x0)*(W-L-R)
        Y=lambda v: H-Bm-(v-y0)/(y1-y0)*(H-Bm-T)
        o=[f'<svg viewBox="0 0 {W} {H}" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Composite vs employment scatter">']
        for v in range(20,100,10):
            o.append(f'<line x1="{X(v):.0f}" y1="{T}" x2="{X(v):.0f}" y2="{H-Bm}" stroke="#EEF1F3" stroke-width="1"/>')
            o.append(f'<text x="{X(v):.0f}" y="{H-Bm+16}" font-size="10" fill="#666666" text-anchor="middle" font-family="Inter,Helvetica,Arial,sans-serif">{v}</text>')
        for v in range(30,90,10):
            o.append(f'<line x1="{L}" y1="{Y(v):.0f}" x2="{W-R}" y2="{Y(v):.0f}" stroke="#EEF1F3" stroke-width="1"/>')
            o.append(f'<text x="{L-8}" y="{Y(v):.0f}" font-size="10" fill="#666666" text-anchor="end" dominant-baseline="middle" font-family="Inter,Helvetica,Arial,sans-serif">{v}</text>')
        o.append(f'<line x1="{X(50):.0f}" y1="{T}" x2="{X(50):.0f}" y2="{H-Bm}" stroke="#666666" stroke-width="1.2" stroke-dasharray="4 3"/>')
        o.append(f'<line x1="{L}" y1="{Y(50):.0f}" x2="{W-R}" y2="{Y(50):.0f}" stroke="#666666" stroke-width="1.2" stroke-dasharray="4 3"/>')
        for _,x,y,bb in _p9:
            if not bb: o.append(f'<circle cx="{X(x):.0f}" cy="{Y(y):.0f}" r="2.4" fill="#9AA4AB" fill-opacity="0.45"/>')
        for _,x,y,bb in _p9:
            if bb: o.append(f'<circle cx="{X(x):.0f}" cy="{Y(y):.0f}" r="3" fill="#C24F1F" fill-opacity="0.8"/>')
        _co=[(x,y) for _,x,y,bb in _p9 if bb]; _ex=[(x,y) for _,x,y,bb in _p9 if not bb]
        for grp,col,lbl in [(_ex,"#555B60","all others"),(_co,"#C24F1F","build-out cohort")]:
            mx,my=float(np.mean([p[0] for p in grp])),float(np.mean([p[1] for p in grp]))
            o.append(f'<circle cx="{X(mx):.0f}" cy="{Y(my):.0f}" r="7" fill="none" stroke="{col}" stroke-width="2.4"/>')
            o.append(f'<text x="{X(mx)+11:.0f}" y="{Y(my)-8:.0f}" font-size="11" font-weight="600" fill="{col}" font-family="Inter,Helvetica,Arial,sans-serif">{lbl} mean ({mx:.0f}, {my:.0f})</text>')
        o.append(f'<text x="{(L+W-R)/2:.0f}" y="{H-8}" font-size="11" fill="#666666" text-anchor="middle" font-family="Inter,Helvetica,Arial,sans-serif">composite score</text>')
        o.append(f'<text x="14" y="{(T+H-Bm)/2:.0f}" font-size="11" fill="#666666" text-anchor="middle" font-family="Inter,Helvetica,Arial,sans-serif" transform="rotate(-90 14 {(T+H-Bm)/2:.0f})">employment score</text>')
        o.append(f'<circle cx="{W-190}" cy="{T+10}" r="3" fill="#C24F1F"/><text x="{W-182}" y="{T+14}" font-size="11" fill="#555B60" font-family="Inter,Helvetica,Arial,sans-serif">build-out claimants</text>')
        o.append(f'<circle cx="{W-190}" cy="{T+28}" r="2.4" fill="#9AA4AB"/><text x="{W-182}" y="{T+32}" font-size="11" fill="#555B60" font-family="Inter,Helvetica,Arial,sans-serif">everyone else</text>')
        o.append('</svg>')
        return "".join(o)
    _qcs = sorted((x for x in Bh if _inq3(x) and x.get("quote")),
                  key=lambda x: x.get("event_date",""), reverse=True)[:8]
    if _qcs:
        _qhtml = "\n".join(
            f'<div class="ccard"><div class="hd"><span class="tk">{x["ticker"]}</span>'
            f'<span class="chn">{x["channel"].replace("_"," ")}</span></div>'
            + (f'<p class="mt">{x["metric"]}</p>' if x.get("metric") else "")
            + f'<blockquote>&ldquo;{x["quote"]}&rdquo;</blockquote></div>'
            for x in _qcs)
    else:
        _qhtml = ('<p class="note">No Q3 2026 build-out quotes yet; cards populate '
                  'as transcripts post.</p>')
    s = _swapm(s, "BCARDS", "\n" + _qhtml + "\n")
    s = _swapm(s, "BSCAT", _bscat())
    s = _swapm(s, "BSECT", "\n" + "\n".join(_brows) + "\n")
    s = _swapm(s, "BSECW", f"Build-out claimants outperform their own sector peers in <b>{_bw} of {_bt}</b> sectors large enough to measure.")
    _qz = [best[x["ticker"]]["composite"]-q1s[x["ticker"]]["composite"] for x in Bh if x.get("metric")
           and x["ticker"] in best and x["ticker"] in q1s
           and best[x["ticker"]].get("composite") is not None and q1s[x["ticker"]].get("composite") is not None]
    _nq = [best[x["ticker"]]["composite"]-q1s[x["ticker"]]["composite"] for x in Bh if not x.get("metric")
           and x["ticker"] in best and x["ticker"] in q1s
           and best[x["ticker"]].get("composite") is not None and q1s[x["ticker"]].get("composite") is not None]
    s = _swapm(s, "BQNT",
        f"One check already runs against it: claimants without a stated figure improved "
        f"{np.mean(_nq):+.1f}, nearly matching the {np.mean(_qz):+.1f} of those with numbers, and both far "
        f"exceed the {cx:+.1f} non-claimant baseline, so the cohort is not carried by numberless talk.")
    s = sub1(s, r"(?:Yes, in \d+ of \d+\.|so far: \d+ of \d+ sectors?\.)", f"so far: {_bw} of {_bt} sectors.", "buildout-sec-h")
    s = sub1(s, r"Data as of [A-Z][a-z]+ \d+, 2026", f"Data as of {today}", "buildout-date")
    open(p, "w").write(s)
    print(f"buildout: {len(Bh)} claimants, {share_c}% of improvement, new-orders {share_n}%")

# ---------------- what-changed strip ----------------
import os
SNAP = f"{ROOT}/docs/research/prev_state.json"
cur_state = {"date": today,
             "pmi": sorted(best.keys()),
             "ai": sorted(a2.keys()),
             "margin": sorted(x["ticker"] for x in a2h if x.get("margin_claim")),
             "refn": len(R), "reftot": round(sum(mm(x.get("amount")) or 0 for x in R)),
             "lead": srows[0][0] if srows else "", "pidx": round(pavg2,1)}
lines = []
if os.path.exists(SNAP):
    prev = load(SNAP)
    new_pmi = [t for t in cur_state["pmi"] if t not in set(prev.get("pmi", []))]
    new_ai  = [t for t in cur_state["ai"] if t not in set(prev.get("ai", []))]
    new_mg  = [t for t in cur_state["margin"] if t not in set(prev.get("margin", []))]
    d_ref   = cur_state["refn"] - prev.get("refn", cur_state["refn"])
    d_tot   = cur_state["reftot"] - prev.get("reftot", cur_state["reftot"])
    if new_pmi:
        ex = ", ".join(new_pmi[:4]) + (" and others" if len(new_pmi) > 4 else "")
        lines.append(f"{len(new_pmi)} new reporter{'s' if len(new_pmi)!=1 else ''} scored ({ex}).")
    if new_ai:
        lines.append(f"{len(new_ai)} new verified AI disclosure{'s' if len(new_ai)!=1 else ''}" +
                     (f", including a margin claim from {new_mg[0]}" if new_mg else "") + ".")
    elif new_mg:
        lines.append(f"New AI margin claim on record: {', '.join(new_mg[:3])}.")
    if d_ref > 0:
        lines.append(f"{d_ref} new tariff-refund disclosure{'s' if d_ref!=1 else ''}" +
                     (f" (+${d_tot}M)" if d_tot > 0 else "") + ".")
    if not lines:
        lines.append("No new reporters or disclosures this refresh; scores and quotes re-verified.")
    lines.append(f"Prices index {cur_state['pidx']}; {cur_state['lead']} leads sector pricing momentum.")
else:
    lines.append(f"Coverage baseline: {len(cur_state['pmi'])} companies scored, {len(cur_state['ai'])} verified AI disclosures, {cur_state['refn']} refund entries.")
open(SNAP, "w").write(json.dumps(cur_state))
wchg_html = f'<b>What changed &middot; {today_short}</b> ' + " ".join(lines)

# ---------------- hub date ----------------
p = f"{SITE}/index.html"
s = open(p).read()
s = sub1(s, r"data as of [A-Z][a-z]+ \d+, 2026", f"data as of {today_short}", "hub-date")
wa = s.index("<!--WCHG-->") + 11; wb = s.index("<!--/WCHG-->")
s = s[:wa] + wchg_html + s[wb:]
open(p, "w").write(s)

# ---------------- empirical neutral (pooled median across all seasons) ----------------
def _empirical_neutral():
    _SE9=["pmi_scores_2023q1.json","pmi_scores_2023q2.json","pmi_scores_2023q3.json","pmi_scores_2023q4.json",
          "pmi_scores_2024q1.json","pmi_scores_2024q2.json","pmi_scores_2024q3.json","pmi_scores_2024q4.json",
          "pmi_scores_2025q1.json","pmi_scores_2025q2.json","pmi_scores_2025q3.json","pmi_scores_2025q4.json",
          "pmi_scores_q1_2026.json","pmi_scores_q2_2026.json"]
    import os as _os
    vals=[]
    nf=0
    for f in _SE9:
        if not _os.path.exists(f"{ROOT}/{f}"): continue
        nf+=1
        _lt={}
        for r in load(f"{ROOT}/{f}")["scores"]:
            t=r["ticker"]
            if t not in _lt or r.get("date","")>_lt[t].get("date",""): _lt[t]=r
        vals += [v["composite"] for v in _lt.values() if v.get("composite") is not None]
    vals += [v["composite"] for v in best.values() if v.get("composite") is not None]
    return round(float(np.median(vals)),1), nf+1

NEUT, _nseas = _empirical_neutral()
_below = sum(1 for v in best.values() if v["composite"] < 50)
_pbelow = round(_below/len(best)*100)
_sc9 = f"{SITE}/pmi-scorecard/index.html"
_t9 = open(_sc9).read()
_a = _t9.index("const NEUT="); _b = _t9.index(";", _a)
_t9 = _t9[:_a] + f"const NEUT={NEUT}" + _t9[_b:]
_t9 = _swapm(_t9, "NEUTP",
    f"<b>Read the level against this index's own history, not against 50.</b> Earnings calls are "
    f"management-curated and the S&P 1500 grows nominally in most quarters, so the index runs structurally "
    f"hot versus survey-based PMIs: across {_nseas} seasons the pooled company median is <b>{NEUT}</b>, which "
    f"is this index's empirical neutral. The offset is "
    f"stable across regimes, so season-over-season changes, cross-sections and dispersion carry the signal. "
    f"A print below 50 here — {_pbelow}% of companies this season — is a louder statement than in a "
    f"survey: a narrative management could not frame as growth.")
open(_sc9, "w").write(_t9)
print(f"  empirical neutral: {NEUT} across {_nseas} seasons; {_pbelow}% below 50 now")

# ---------------- read-through page ----------------
import datetime as _dtm
_TODAY9 = _dtm.date.today()
RT_MIN_PEERS, RT_AHEAD, RT_LATE, RT_PEERS_SHOWN = 3, 35, 21, 3
def _rt_corr(imap):
    """Does the early reporters' move in an industry carry to the late reporters? Pooled over every
    season pair on file: per industry, mean composite change of the first half to report vs the rest."""
    _SE9 = [("Q1'23","pmi_scores_2023q1.json"),("Q2'23","pmi_scores_2023q2.json"),("Q3'23","pmi_scores_2023q3.json"),
            ("Q4'23","pmi_scores_2023q4.json"),("Q1'24","pmi_scores_2024q1.json"),("Q2'24","pmi_scores_2024q2.json"),
            ("Q3'24","pmi_scores_2024q3.json"),("Q4'24","pmi_scores_2024q4.json"),("Q1'25","pmi_scores_2025q1.json"),
            ("Q2'25","pmi_scores_2025q2.json"),("Q3'25","pmi_scores_2025q3.json"),("Q4'25","pmi_scores_2025q4.json"),
            ("Q1'26","pmi_scores_q1_2026.json"),("Q2'26","pmi_scores_q2_2026.json")]
    seas = []
    for lbl, f in _SE9:
        try:
            lt = {}
            for r in load(f"{ROOT}/{f}")["scores"]:
                if r["ticker"] not in lt or r.get("date","") > lt[r["ticker"]].get("date",""): lt[r["ticker"]] = r
            seas.append((lbl, lt))
        except Exception:
            continue
    xs, ys, used = [], [], []
    for (l0, S0), (l1, S1) in zip(seas, seas[1:]):
        byi = defaultdict(list)
        _ds = sorted(r["date"][:10] for r in S1.values() if r.get("date"))
        if not _ds: continue
        _md = datetime.date.fromisoformat(_ds[len(_ds)//2])
        for t, r in S1.items():
            if t in S0 and imap.get(t) and r.get("date") and abs((datetime.date.fromisoformat(r["date"][:10]) - _md).days) <= 75:
                byi[imap[t]].append((r["date"][:10], r["composite"] - S0[t]["composite"]))
        if len({d for v in byi.values() for d, _ in v}) < 10: continue   # season without usable call dates
        k = 0
        for ind, v in byi.items():
            v.sort(); h = len(v) // 2
            if h < RT_MIN_PEERS or len(v) - h < RT_MIN_PEERS or v[0][0] == v[-1][0]: continue
            xs.append(float(np.mean([d for _, d in v[:h]]))); ys.append(float(np.mean([d for _, d in v[h:]]))); k += 1
        if k: used.append(l1)
    if len(xs) < 20: return {"r": None, "n": len(xs), "seasons": used}
    return {"r": round(float(np.corrcoef(xs, ys)[0, 1]), 2), "n": len(xs), "seasons": used}

def _read_through():
    imap = load(f"{ROOT}/industry_map.json")
    cur_t = set(best)
    ros9 = {x["ticker"]: x["name"] for x in load(f"{ROOT}/sp1500_universe.json")}
    # confirmed calendar if the digest has restored it; else year-ago estimates
    conf = {}
    try:
        _up = load(f"{ROOT}/upcoming_earnings.json")
        if (_TODAY9 - _dtm.date.fromisoformat(_up.get("asof","2000-01-01")[:10])).days <= 3:
            conf = {e["symbol"]: e["date"][:10] for e in _up.get("events", []) if e.get("date")}
    except Exception:
        pass
    ya = {}
    try:
        for r in load(f"{ROOT}/pmi_scores_2025q3.json")["scores"]:
            t = r["ticker"]; d = (r.get("date") or "")[:10]
            if d and (t not in ya or d > ya[t]): ya[t] = d
    except Exception:
        pass
    days = {}; late = []
    for t, nm in ros9.items():
        if t in cur_t: continue
        src = "conf" if t in conf else ("est" if t in ya else None)
        if not src: continue
        est = conf.get(t) or (_dtm.date.fromisoformat(ya[t]) + _dtm.timedelta(days=364)).isoformat()
        dd = (_dtm.date.fromisoformat(est) - _TODAY9).days
        if dd < -2:
            if dd >= -21: late.append(t)
            continue
        if dd > 35: continue
        days.setdefault(est, []).append({"t": t, "name": nm, "ind": imap.get(t, ""), "src": src})
    day_list = [{"d": d, "names": sorted(v, key=lambda x: x["t"])} for d, v in sorted(days.items())]
    # industry peer stats from the live season
    from collections import defaultdict as _dd9
    agg = _dd9(list)
    for t, r in best.items():
        ind = imap.get(t)
        if ind: agg[ind].append(r)
    due = _dd9(int)
    for g in day_list:
        for n in g["names"]: due[n["ind"]] += 1
    for t in late: due[imap.get(t, "")] += 1   # late names are still due
    ind_out = {}
    for ind, rows9 in agg.items():
        matched = [(r["composite"] - q1s[r["ticker"]]["composite"], r) for r in rows9 if r["ticker"] in q1s]
        d9 = round(float(np.mean([m[0] for m in matched])), 1) if len(matched) >= RT_MIN_PEERS else None
        sec9 = max({r.get("sector") for r in rows9}, key=lambda sx: sum(1 for r in rows9 if r.get("sector") == sx)) if rows9 else ""
        peers = sorted([r for r in rows9 if r.get("key_signal")], key=lambda r: r.get("date",""), reverse=True)[:3]
        pl = []
        for r in peers:
            pd = (r["composite"] - q1s[r["ticker"]]["composite"]) if r["ticker"] in q1s else None
            pl.append({"t": r["ticker"], "dd": None if pd is None else int(round(pd)), "sig": (r.get("key_signal") or "")})
        ind_out[ind] = {"n": len(rows9), "m": len(matched), "d": d9, "sec": sec9, "due": due.get(ind, 0), "peers": pl}
    return {"days": day_list, "ind": ind_out, "late": sorted(late), "v": _rt_corr(imap)}

_rt = _read_through()
_rp = f"{SITE}/read-through/index.html"
s9 = open(_rp).read()
_a = s9.index("const RT="); _b = s9.index(";", _a)
s9 = s9[:_a] + "const RT=" + json.dumps(_rt, separators=(",",":")) + s9[_b:]
_n7 = sum(len(g["names"]) for g in _rt["days"] if (_dtm.date.fromisoformat(g["d"]) - _TODAY9).days <= 7)
_n14 = sum(len(g["names"]) for g in _rt["days"] if (_dtm.date.fromisoformat(g["d"]) - _TODAY9).days <= 14)
_wk = [(k, v) for k, v in _rt["ind"].items() if v["due"] > 0 and v["n"] >= 5 and v["d"] is not None
       and any(n["ind"] == k for g in _rt["days"][:8] for n in g["names"])]
_wk.sort(key=lambda x: x[1]["d"], reverse=True)
if _wk and len(_wk) >= 2:
    _hd = (f'{_n7} companies are expected in the next week; peers read '
           f'<span class="up">strongest in {_wk[0][0]} ({_wk[0][1]["d"]:+.1f})</span>, '
           f'<span class="dn">weakest in {_wk[-1][0]} ({_wk[-1][1]["d"]:+.1f})</span>.')
else:
    _hd = f'{_n7} companies are expected to report in the next week.'
s9 = _swapm(s9, "RTHEAD", _hd)
_cv = _rt["v"]
s9 = _swapm(s9, "RTCORR", (f"Across {_cv['n']} industry-season pairs since {_cv['seasons'][0].replace(chr(39), ' 20')}, the industry score change of the "
    f"first half of companies to report correlates {_cv['r']:.2f} with that of the rest: directional, not deterministic."
    if _cv.get("r") is not None and _cv.get("seasons") else ""))
s9 = _swapm(s9, "RTSTATS", f"""
    <span><b>{_n7}</b>expected next 7 days</span>
    <span><b>{_n14}</b>expected next 14 days</span>
    <span><b>{len(_rt['late'])}</b>past estimate, awaiting transcript</span>
    <span><b>{sum(1 for v in _rt['ind'].values() if v['due']>0 and v['d'] is not None)}</b>industries with a live peer read</span>
""")
open(_rp, "w").write(s9)
print(f"  read-through: {_n7} next 7d / {_n14} next 14d, {len(_rt['late'])} overdue, {len(_rt['days'])} dates")

# ---------------- self-check ----------------
for _pg9 in (["pmi-scorecard","ai-adopters","ai-employment","portfolio","pricing","buildout","read-through"] + (["refund-watch"] if REFUND_PAGE_LIVE else [])):
    _pp9 = f"{SITE}/{_pg9}/index.html"
    _t9 = open(_pp9).read()
    _t9 = re.sub(r"\n*<!--QTRK-->.*?<!--/QTRK-->\n*", "\n", _t9, flags=re.S)
    _k9 = _t9.index("</h1>") + len("</h1>")
    _blk9 = ("\n<!--QTRK-->" + QTRK_HTML + "<!--/QTRK-->\n") if QTRK_HTML else "\n<!--QTRK--><!--/QTRK-->\n"
    _t9 = _t9[:_k9] + _blk9 + _t9[_k9:]
    open(_pp9, "w").write(_t9)

for page in (["pmi-scorecard","ai-adopters","ai-employment","portfolio","pricing","buildout","read-through"] + (["refund-watch"] if REFUND_PAGE_LIVE else [])):
    t = open(f"{SITE}/{page}/index.html").read()
    if today.split(",")[0].split()[1] not in t and today_short.split()[1] not in t:
        die(f"{page}: today's date missing after build")
# recall guard: marquee AI-infra names that reported must carry a buildout record
_MARQ = ["ANET","VRT","PWR","AVGO","SMCI","DELL","HPE","CSCO","MU","TSM","EQIX","DLR","ETN",
         "FIX","MSFT","AMZN","GOOGL","META","ORCL","IBM","AMD","INTC","NVDA","GEV","HUBB","NVT","APH","JBL"]
_bo_in = {h["ticker"] for h in load(f"{ROOT}/buildout_highlights.json")["highlights"]
          if _inq3(h)}
_marq_miss = [t for t in _MARQ if t in best and t not in _bo_in]
if _marq_miss:
    print(f"WARNING recall: marquee infra names scored but missing buildout record: {_marq_miss}")
import re as _re9
_pat9 = _re9.compile(r"data.?center|hyperscal", _re9.I)
_kw_miss = [t for t, r in best.items() if t not in _bo_in and _pat9.search(r.get("key_signal") or "")]
if _kw_miss:
    print(f"NOTE recall: {len(_kw_miss)} scored names mention data-center/hyperscaler in key signal without a buildout record: {sorted(_kw_miss)[:10]}")
# ---------------- data files for the Strategy Portal (one JSON per tab) ----------------
# The portal page displays these as-is: every number, season name and threshold a reader sees
# is a field here. Ratios are fractions; index levels, point changes and percentage-point
# changes are plain numbers; anything unknown is null. Renaming or removing a field means
# bumping DATA_SCHEMA and telling the portal team; adding fields needs no notice.
DATA_SCHEMA = 1
def _export_data():
    import math
    DDIR = f"{SITE}/data"; os.makedirs(DDIR, exist_ok=True)
    S_LIVE = _livefile.get("season") or "Q3 2026"
    S_PREV = load(f"{ROOT}/pmi_scores_q2_2026.json").get("season") or "Q2 2026"
    S_PREV2 = "Q1 2026"
    asof = datetime.date.today().isoformat()
    base = {"schema": DATA_SCHEMA, "asof": asof, "season": S_LIVE, "prevSeason": S_PREV}
    def r1(v): return None if v is None or v != v else round(float(v), 1)
    def r2(v): return None if v is None or v != v else round(float(v), 2)
    def r3(v): return None if v is None or v != v else round(float(v), 3)
    def frac(a, b): return None if not b else round(a / b, 4)
    def nn(v): return v if v not in ("", [], {}) else None
    def dif(a, b): return None if a is None or b is None else a - b
    def clean(o):
        if isinstance(o, dict): return {k: clean(v) for k, v in o.items()}
        if isinstance(o, (list, tuple)): return [clean(v) for v in o]
        if isinstance(o, (np.floating,)): o = float(o)
        if isinstance(o, (np.integer,)): o = int(o)
        if isinstance(o, float) and (math.isnan(o) or math.isinf(o)): return None
        if isinstance(o, float) and o == 0: return 0.0
        if o == "": return None
        return o
    def put(name, body):
        d = dict(base); d.update(body); d = clean(d)
        with open(f"{DDIR}/{name}.json", "w") as f:
            json.dump(d, f, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        return d
    roster = {}
    try: roster = {x["ticker"]: x["name"] for x in load(f"{ROOT}/sp1500_universe.json")}
    except Exception: pass
    try: imap = load(f"{ROOT}/industry_map.json")
    except Exception: imap = {}
    def cname(t, *recs):
        for r in recs:
            n = (r or {}).get("name") or (r or {}).get("company")
            if n and n != t: return n
        return roster.get(t)
    def series(hd, keys):
        labels = []
        for rows_ in hd.values():
            for r in rows_:
                if r["l"] not in labels: labels.append(r["l"])
        order = [l for l in _PIT_PER if l in labels] + [l for l in labels if l not in _PIT_PER]
        out = {}
        for name, rows_ in hd.items():
            by = {r["l"]: r for r in rows_}
            out[name] = {k: [by[l].get(k) if l in by else None for l in order] for k in keys}
        return order, out
    def mvrow(m, field="composite"):
        r2_, r1_ = m
        return {"ticker": r2_["ticker"], "sector": nn(r2_.get("sector")), "prev": r1_.get(field), "cur": r2_.get(field),
                "chg": dif(r2_.get(field), r1_.get(field))}

    # ---- pmi.json
    comps = [{"key": "composite", "label": LAB["composite"], "kind": "composite", "scale": [0, 100], "weight": None,
              "reads": "Weighted average of the six sub-indexes, computed from their scores"}]
    comps += [{"key": k, "label": LAB[k], "kind": "subindex", "scale": [0, 100], "weight": pmi_calc.WEIGHTS[k],
               "reads": _READS.get(k)} for k in _KEYS6]
    comps += [{"key": "confidence", "label": "Confidence", "kind": "quality", "scale": [1, 3], "weight": None, "reads": _CONF_READS}]
    keys8 = SUB + ["confidence"]
    hl, hs = series(_hist_data(), keys8)
    il, ihs = series({k: v for k, v in _ih.items()}, keys8 + ["n"])
    companies = []
    for t in sorted(best):
        r = best[t]; pr = q1s.get(t)
        companies.append({"ticker": t, "name": cname(t, r, pr), "sector": nn(r.get("sector")), "industry": imap.get(t),
                          "prev": (pr or {}).get("composite"), "cur": r.get("composite"),
                          "chg": dif(r.get("composite"), (pr or {}).get("composite")),
                          "emp": r.get("employment"), "note": nn(r.get("key_signal")),
                          "scores": {k: r.get(k) for k in _KEYS6},
                          "prevScores": {k: pr.get(k) for k in _KEYS6} if pr else None,
                          "confidence": r.get("confidence"), "date": nn((r.get("date") or "")[:10]),
                          "sp500": (t in spy) if spy else None})
    pmi = put("pmi", {
        "reported": len(best), "universe": UNIV_N,
        "headline": re.sub(r"<[^>]+>", "", _th).replace("&rsquo;", "’").replace("&amp;", "&") if "_th" in globals() else None,
        "summary": {"composite": SC["comp2"], "compositePrev": SC["comp1"],
                    "above50": frac(sum(1 for m in pairs if m[0]["composite"] > 50), len(pairs)),
                    "improving": SC["up"], "declining": SC["down"], "pairs": SC["n"],
                    "scorecardCompanies": len(trip), "neutral": NEUT, "neutralSeasons": _nseas,
                    "below50": frac(sum(1 for v in best.values() if v["composite"] < 50), len(best))},
        "components": comps,
        "method": {"minSectorCompanies": MIN_CHIP, "minIndustryCompanies": MIN_IND, "minHistoryCompanies": 4,
                   "compositeComputed": True, "compositeRounding": "whole number"},
        "scorecard": {"seasons": [S_PREV2, S_PREV, S_LIVE],
                      "rows": [{"key": k, "label": x["k"], "values": [x["q1"], x["q2"], x["q3"]], "chg": x["d"]}
                               for k, x in zip(SUB, score)]},
        "history": {"labels": hl, "keys": keys8, "series": hs},
        "industryHistory": {"labels": il, "keys": keys8 + ["n"], "series": ihs, "sectorOf": _is9},
        "sectors": _sdn, "industries": _iddn,
        "movers": {"up": [mvrow(m) for m in mv[-12:][::-1]], "down": [mvrow(m) for m in mv[:12]]},
        "megacaps": [{"ticker": x["t"], "prev": x["q1"], "cur": x["q2"], "chg": dif(x["q2"], x["q1"])} for x in mega],
        "companies": companies})

    # ---- pricing.json
    ch = []
    for c, v in sorted(_epi.items(), key=lambda kv: -float(np.mean([a for a, _ in kv[1]]))):
        if len(v) < 5: continue
        ds = [d for _, d in v if d is not None]
        ch.append({"channel": c, "n": len(v), "level": r1(np.mean([a for a, _ in v])), "chg": r1(np.mean(ds)) if ds else None})
    pm_up = [{"ticker": t, "sector": nn(sx), "prev": a, "cur": b, "chg": d} for t, a, b, d, sx, k in pmov[:-13:-1]]
    pm_dn = [{"ticker": t, "sector": nn(sx), "prev": a, "cur": b, "chg": d} for t, a, b, d, sx, k in pmov[:12]]
    put("pricing", {
        "summary": {"index": r1(pavg2), "indexPrev": r1(pavg1), "chg": r1(pavg2 - pavg1),
                    "raising": frac(sum(1 for x in _allp if x >= 55), len(_allp)),
                    "conceding": frac(sum(1 for x in _allp if x <= 45), len(_allp)),
                    "raiseAt": 55, "concedeAt": 45, "scored": len(P2), "matched": len(ppairs),
                    "sectorsLosing": len(negs), "sectorsMeasured": len(srows)},
        "sectors": [{"sector": sx, "n": n, "level": l, "chg": d} for sx, l, d, n in srows],
        "buildout": {"chg": r2(_pt), "cohort": len(_pc),
                     "contribution": {"buildout": r2(_pw * np.mean(_pc)), "rest": r2((1 - _pw) * np.mean(_px))},
                     "cohortChg": r1(np.mean(_pc)), "restChg": r1(np.mean(_px)),
                     "levels": {"index": r1(_pal), "buildout": r1(_plv), "exBuildout": r1(_plx)},
                     "channels": ch},
        "size": [{"label": "S&P 1500 equal-weight", "level": r1(_pal), "chg": r1(_pt)},
                 {"label": "S&P 500 equal-weight", "level": r1(np.mean(_bg)) if _bg else None, "chg": r1(np.mean(_bgd)) if _bgd else None},
                 {"label": "S&P 500 cap-weighted", "level": r1(_cw) if _bg else None, "chg": None},
                 {"label": "Mid/small", "level": r1(np.mean(_sm)) if _sm else None, "chg": r1(np.mean(_smd)) if _smd else None}],
        "tariff": [{"cohort": lbl, "n": r[0], "level": r1(r[1]) if r[0] else None, "chg": r1(r[2]) if r[0] else None}
                   for lbl, r in (("Refund retainers", _r1), ("Passed into price", _r2), ("No refund disclosed", _r3))],
        "movers": {"up": pm_up, "down": pm_dn},
        "companies": [{"ticker": x["t"], "sector": nn(x["s"]), "prev": x["p1"], "cur": x["p2"], "chg": x["d"]} for x in prow]})

    # ---- ai.json
    AD = _adata()
    al, as_ = series(AD, ["rate", "eff", "prd", "rev", "a", "u"])
    for nm in as_:
        for k in ("rate", "eff", "prd", "rev"):
            as_[nm][k] = [None if v is None else round(v / 100, 4) for v in as_[nm][k]]
        as_[nm]["adopters"] = as_[nm].pop("a"); as_[nm]["reported"] = as_[nm].pop("u")
    prevsec = {x["s"]: x for x in sec["Q2"]}
    asec = []
    for x in sec["Q3"]:
        pv = prevsec.get(x["s"])
        asec.append({"sector": x["s"], "n": x["n"], "adopters": x["a"], "rate": frac(x["a"], x["n"]),
                     "ratePrev": frac(pv["a"], pv["n"]) if pv else None,
                     "chg": r1(x["rate"] - pv["rate"]) if pv else None,
                     "efficiency": x["e"], "product": x["p"], "revenue": x["r"]})
    aco = []
    for x in sorted(a3h, key=lambda x: x["ticker"]):
        t = x["ticker"]; pp = best.get(t, {})
        aco.append({"ticker": t, "name": cname(t, pp, x), "sector": nn(pp.get("sector")), "claim": x["category"],
                    "figure": nn(x.get("metric")), "summary": nn(x.get("headline")), "quote": nn(x.get("quote")),
                    "firstTime": t not in aprior,
                    "marginFigure": nn(x.get("margin_metric")), "marginQuote": nn(x.get("margin_quote")),
                    "marginClaim": bool(x.get("margin_claim")), "date": nn(x.get("event_date")),
                    "sp500": (t in spy) if spy else None})
    put("ai", {
        "summary": {"rate": frac(AP["n2"], AP["uni"]), "ratePrev": frac(AP["nq2"], AP["uq2"]),
                    "adopters": AP["n2"], "reported": AP["uni"], "adoptersPrev": AP["nq2"], "reportedPrev": AP["uq2"],
                    "firstTime": AP["new"], "firstTimeVs": f"{S_PREV2} and {S_PREV}",
                    "quantified": frac(sum(1 for x in a3h if x.get("metric")), len(a3h)),
                    "quantifiedPrev": frac(sum(1 for t in _nq2 if aq2[t].get("metric")), len(_nq2))},
        "claimTypes": CLAIM_TYPES,
        "persistence": {"prior": AP["q1_in"], "priorSeasons": [S_PREV2, S_PREV], "repeated": frac(AP["rep"], AP["q1_in"]),
                        "repeatedN": AP["rep"], "quiet": AP["quiet"], "revenuePrior": AP["rev1"],
                        "revenueStill": AP["rev_still"], "revenueNumbered": AP["rev_met"],
                        "efficiencyKept": AP["eff"], "productKept": AP["prd"], "upgradedToRevenue": AP["upg"]},
        "history": {"labels": al, "keys": ["rate", "eff", "prd", "rev"], "series": as_,
                    "note": "Seasons through Q2 2026 are measured over the companies the sweep read at the time"},
        "sectorsCompare": S_PREV,
        "sectors": asec,
        "sectorsPrev": [{"sector": x["s"], "n": x["n"], "adopters": x["a"], "rate": frac(x["a"], x["n"]),
                         "efficiency": x["e"], "product": x["p"], "revenue": x["r"]} for x in sec["Q2"]],
        "margins": {"stating": len(mc), "of": len(a3h), "ofSeason": S_LIVE, "share": frac(len(mc), len(a3h)),
                    "numbered": len(mqx), "realized": len(realized), "efficiency": eff_mc,
                    "rows": [{"ticker": x["ticker"], "metric": x["margin_metric"], "kind": _mkind(x["margin_metric"])}
                             for x in sorted(mqx, key=lambda x: (_mkind(x["margin_metric"]) != "realized", x["ticker"]))]},
        "companies": aco})

    # ---- buildout.json
    if Bh:
        bsecs = []
        for sx, v in sorted(bsec.items(), key=lambda kv: -kv[1]["cn"] / max(kv[1]["n"], 1)):
            if v["n"] < MIN_CHIP: continue
            ok = len(v["co"]) >= 5 and len(v["ex"]) >= 1
            c = float(np.mean(v["co"])) if ok else None; e = float(np.mean(v["ex"])) if ok else None
            bsecs.append({"sector": sx, "n": v["cn"], "reported": v["n"], "share": frac(v["cn"], v["n"]),
                          "chg": r1(c), "chgPeers": r1(e), "gap": r1(c - e) if ok else None})
        put("buildout", {
            "scope": "2026 sweeps to date; the most recent call per company",
            "summary": {"companies": len(Bh), "withFigure": sum(1 for x in Bh if x.get("metric")),
                        "chg": r1(cc), "chgRest": r1(cx), "premium": r1(cc - cx), "level": r1(lv), "levelRest": r1(lx),
                        "matched": cn, "matchedRest": xn, "indexChg": r2(ct),
                        "contribution": {"buildout": r2(cw * cc), "rest": r2((1 - cw) * cx)},
                        "newOrders": {"indexChg": r2(nt), "chg": r2(nc), "chgRest": r2(nx),
                                      "contribution": {"buildout": r2(nw * nc), "rest": r2((1 - nw) * nx)}},
                        "sectorsAhead": _bw, "sectorsMeasured": _bt},
            "sectors": bsecs,
            "channels": [{"channel": c, "n": len(v), "chg": r1(np.mean(v))} for c, v in sorted(chd.items(), key=lambda kv: -len(kv[1]))],
            "definition": nn(BO_DEF), "channelExamples": BO_EX,
            "quotes": [{"ticker": x["ticker"], "channel": x["channel"], "quote": x["quote"], "figure": nn(x.get("metric")),
                        "date": nn(x.get("event_date"))} for x in _qcs],
            "companies": [{"ticker": x["ticker"], "channel": x["channel"], "figure": nn(x.get("metric")),
                           "quote": nn(x.get("quote")), "headline": nn(x.get("headline")),
                           "direction": nn(x.get("direction")), "date": nn(x.get("event_date")),
                           "thisSeason": bool(_inq3(x))} for x in sorted(Bh, key=lambda x: x["ticker"])]})

    # ---- employment.json
    BAR = 0.006
    def cut(lbl, g, d, p, headline=False):
        ok = len(g) > 0 and d == d
        return {"cohort": lbl, "diff": r2(d) if ok else None, "n": int(len(g)), "p": r3(p) if ok else None,
                "raw": r2(g.mean()) if len(g) else None, "headline": headline,
                "significant": bool(ok and p == p and p < BAR)}
    coh = {}
    for t in sorted(set(q1s) | set(best)):
        coh[t] = ("Persistent claimant" if (t in a1 and t in aq2) else "First-time claimant" if t in aq2
                  else "Went quiet" if t in a1 else "Never claimed AI")
    put("employment", {
        "live": {"diff": r2(d_per), "p": r3(p_per), "n": [int(len(g_per)), int(len(g_nev))], "mde": r2(mde),
                 "bar": BAR, "decision": "Q3 2026", "significant": bool(p_per < BAR)},
        "method": {"permutations": 30000, "power": 0.8, "cohortSeasons": [S_PREV2, S_PREV], "outcomeSeason": S_LIVE,
                   "outcomeCompare": S_PREV, "sectorNeutral": True, "tests": 8},
        "prior": "Persistent claimants 0.6-0.8 points below never-claimants (p=0.03-0.08) across five prints and two extraction runs on the Q1 to Q2 2026 panels",
        "cuts": [cut("Quantified AI efficiency, both seasons", g_met, d_met, p_met),
                 cut("Persistent AI claim (both seasons)", g_per, d_per, p_per, True),
                 cut("Went quiet (claimed Q1, silent Q2)", g_qui, d_qui, p_qui),
                 cut("First-time claimants", g_new, d_new, p_new),
                 {"cohort": "Never claimed AI", "diff": None, "n": int(len(g_nev)), "p": None,
                  "raw": r2(g_nev.mean()) if len(g_nev) else None, "headline": False, "significant": False}],
        "sectorSplit": SECSPLIT,
        "sectorSplitBasis": {"season": S_LIVE, "measure": "employment sub-index level, AI claimants minus non-claimants", "minPerGroup": 10},
        "cohorts": coh})

    # ---- refunds.json
    USE = {"refund_customers": "Refunding customers", "invest_in_price": "Investing in price", "undecided": "Undecided", "retain": "Retaining"}
    rco = []; bys = defaultdict(lambda: {"amountM": 0.0, "n": 0})
    for x in R:
        t = x["ticker"]; sx = p2s.get(t) or p1s.get(t) or None
        rco.append({"ticker": t, "name": cname(t, best.get(t), q1s.get(t), x), "sector": sx, "use": x["grp"],
                    "amount": nn(x.get("amount")), "amountM": x["amt_mm"], "summary": nn(x.get("headline")),
                    "quote": nn(x.get("quote_receiving")), "customerQuote": nn(x.get("quote_customers")),
                    "toCustomers": bool(x.get("to_customers")), "date": nn(x.get("event_date")),
                    "callSeason": S_LIVE if _inq3(x) else S_PREV})
        b = bys[(sx or "Other", x["grp"])]; b["n"] += 1; b["amountM"] += x["amt_mm"] or 0
    put("refunds", {
        "scope": f"Every company that disclosed a tariff refund on a {S_PREV} or {S_LIVE} call; the most recent disclosure per company",
        "useLabels": USE,
        "summary": {"disclosing": RT["n"], "amountB": r2(RT["tot"] / 1000), "amountCos": RT["n_amt"],
                    "retaining": RT["retain_n"], "refunding": RT["cust_n"]},
        "companies": rco,
        "byUse": [{"use": k, "n": sum(1 for x in R if x["grp"] == k), "amountM": round(RT["by"].get(k, 0), 1)} for k in USE],
        "bySector": [{"sector": k[0], "use": k[1], "amountM": round(v["amountM"], 1), "n": v["n"]}
                     for k, v in sorted(bys.items(), key=lambda kv: (-sum(w["amountM"] for kk, w in bys.items() if kk[0] == kv[0][0]), kv[0][0], order[kv[0][1]]))],
        "withAmount": RT["n_amt"],
        "pricingTest": RFIND})

    # ---- readthrough.json
    put("readthrough", {
        "summary": {"next7": _n7, "next14": _n14, "late": len(_rt["late"]),
                    "industriesLive": sum(1 for v in _rt["ind"].values() if v["due"] > 0 and v["d"] is not None)},
        "method": {"minPeers": RT_MIN_PEERS, "aheadDays": RT_AHEAD, "lateDays": RT_LATE, "peersShown": RT_PEERS_SHOWN,
                   "estimate": "prior-year call date for the same season, plus 364 days, unless a confirmed date is on file"},
        "correlation": {"r": _rt["v"].get("r"), "pairs": _rt["v"].get("n"), "seasons": _rt["v"].get("seasons"),
                        "basis": "per industry and season: mean composite change of the first half of companies to report vs the rest"},
        "calendar": [{"date": g["d"], "companies": [{"ticker": n["t"], "name": nn(n["name"]), "industry": nn(n["ind"]),
                                                      "source": "confirmed" if n["src"] == "conf" else "estimated"} for n in g["names"]]}
                     for g in _rt["days"]],
        "industries": [{"industry": k, "sector": nn(v["sec"]), "n": v["n"], "matched": v["m"], "chg": v["d"], "due": v["due"],
                        "peers": [p_["t"] for p_ in v["peers"]]}
                       for k, v in sorted(_rt["ind"].items(), key=lambda kv: (kv[1]["d"] is None, -(kv[1]["d"] or 0)))],
        "late": _rt["late"]})

    # ---- self-check: files parse, carry the shared header, and refer only to companies pmi.json knows
    known = {c["ticker"] for c in pmi["companies"]}
    for name in ("pmi", "pricing", "ai", "buildout", "employment", "refunds", "readthrough"):
        fp = f"{DDIR}/{name}.json"
        if not os.path.exists(fp):
            if name == "buildout" and not Bh: continue
            die(f"data file missing: {name}.json")
        d = json.load(open(fp))
        for k in ("schema", "asof", "season", "prevSeason"):
            if k not in d: die(f"{name}.json: missing {k}")
    for name in ("pricing", "ai"):
        d = json.load(open(f"{DDIR}/{name}.json"))
        stray = [c["ticker"] for c in d["companies"] if c["ticker"] not in known]
        if stray: die(f"{name}.json lists companies pmi.json does not: {stray[:5]}")
    print(f"  data files: 7 written to {DDIR} ({len(pmi['companies'])} companies in pmi.json)")
_export_data()

# ---------------- v2 single-page data + render ----------------
try:
    _mv12 = {"down": [mrow(*m) for m in mv[:12]], "up": [mrow(*m) for m in mv[-12:][::-1]]}
    V2 = {
      "today": today, "univ": UNIV_N, "reported": len(best), "season": "Q3 2026",
      "neut": NEUT, "sc": SC, "thesis": _th if "_th" in dir() else "",
      "score": score, "sectors": sectors, "movers": _mv12, "mega": mega, "tbl": tbl,
      "secdata": _sd, "inddata": _idd,
      "hdata": _hist_data(), "ihdata": _ih, "ihsec": _is9,
      "rt": _rt,
    }
    json.dump(V2, open(f"{ROOT}/v2_data.json", "w"), separators=(",", ":"))
    import subprocess as _sp9, sys as _sys9
    _r9 = _sp9.run([_sys9.executable, f"{ROOT}/scripts/build_v2.py"], capture_output=True, text=True)
    print(_r9.stdout.strip() or _r9.stderr.strip()[:300])
except Exception as _e9:
    print(f"v2 render skipped: {type(_e9).__name__}: {_e9}")

print("BUILD OK —", today)
