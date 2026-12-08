"""Composite score = weighted average of the six sub-indexes, computed in code.

The scoring prompt tells the model the same weights, but the model's own arithmetic
drifts by a point or more, so every consumer recomputes it here. Weights must match
PMI_SCORE_PROMPT in src/earnings_monitor.py.
"""
import math

WEIGHTS = {"new_orders": 0.30, "output": 0.25, "employment": 0.15,
           "prices": 0.15, "supply_chains": 0.10, "demand_breadth": 0.05}

def composite(rec):
    """Whole-number composite from a score record, or None if too little to go on.
    A missing sub-index is left out and the remaining weights are rescaled; with
    fewer than four sub-indexes there is no composite."""
    num = den = 0.0; n = 0
    for k, w in WEIGHTS.items():
        v = rec.get(k)
        if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v: continue
        num += w * v; den += w; n += 1
    if n < 4: return None
    return int(math.floor(num / den + 0.5))

def apply(rec):
    """Set rec['composite'] from the sub-indexes, keeping the model's figure in
    rec['composite_model'] the first time. Returns True if the value changed."""
    c = composite(rec)
    if c is None: return False
    old = rec.get("composite")
    if "composite_model" not in rec and isinstance(old, (int, float)) and not isinstance(old, bool):
        rec["composite_model"] = old
    rec["composite"] = c
    return old != c
