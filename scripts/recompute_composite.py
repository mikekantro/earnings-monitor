#!/usr/bin/env python3
"""One-off (idempotent): rewrite every stored score file with the composite computed
from its sub-indexes. The model's own figure is kept as composite_model."""
import glob, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pmi_calc
tot = chg = 0; diffs = []
for p in sorted(glob.glob("pmi_scores*.json")):
    txt = open(p).read(); d = json.loads(txt)
    if not isinstance(d, dict) or not isinstance(d.get("scores"), list): continue
    c = 0
    for r in d["scores"]:
        if not isinstance(r, dict): continue
        for k in list(pmi_calc.WEIGHTS) + ["composite"]:
            v = r.get(k)
            if isinstance(v, str):
                try: r[k] = float(v) if "." in v else int(v)
                except ValueError: r[k] = None
        tot += 1
        if pmi_calc.apply(r):
            c += 1
            if isinstance(r.get("composite_model"), (int, float)): diffs.append(abs(r["composite"] - r["composite_model"]))
    chg += c
    if txt.lstrip().startswith("{\n"): out = json.dumps(d, indent=2)
    else: out = json.dumps(d, separators=(",", ":"))
    open(p, "w").write(out)
    print(f"{p}: {len(d['scores'])} records, {c} changed")
diffs.sort()
if diffs:
    print(f"total {tot} records, {chg} changed; median move {diffs[len(diffs)//2]}, max {diffs[-1]}, moved >3: {sum(1 for x in diffs if x > 3)}")
