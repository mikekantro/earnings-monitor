#!/usr/bin/env python3
"""One step of the point-in-time constituent backfill.

backfill_queue.json holds one item per historical season: the scores file,
the call-date window, and the tickers that were index members that quarter
but have no score. Each run takes the first item with targets left, scores
as many as fit in the time budget (the digest saves per company), then
prunes the queue. A season is retired when a run finds nothing left to
discover; whatever remains is recorded as unavailable (no transcript).
"""
import json, os, subprocess, sys, datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QP = os.path.join(ROOT, "backfill_queue.json")
LOG = os.path.join(ROOT, "backfill_log.json")

def scored(path):
    try:
        return {r["ticker"] for r in json.load(open(os.path.join(ROOT, path)))["scores"]}
    except Exception:
        return set()

def main():
    # GitHub can start a scheduled run hours late. Outside 22:00-05:59 UTC the live
    # digest and refresh own the FactSet allowance, so a late run does nothing.
    _h = datetime.datetime.utcnow().hour
    if not (_h >= 22 or _h < 6) and not os.environ.get("BACKFILL_FORCE"):
        print(f"backfill: {_h:02d}h UTC is outside the overnight window; skipping")
        return
    # After FactSet refuses a run, stay away for six hours so the live digest gets the
    # allowance back first.
    try:
        _last = json.load(open(LOG))[-1]
        _age = datetime.datetime.utcnow() - datetime.datetime.fromisoformat(_last["at"])
        if str(_last.get("probe")) == "403" and _age < datetime.timedelta(hours=6) and not os.environ.get("BACKFILL_IGNORE_COOLDOWN"):
            print(f"backfill: FactSet refused {_age} ago; cooling down")
            return
    except Exception:
        pass
    q = json.load(open(QP))
    _want = (os.environ.get("BACKFILL_SEASON") or "").strip().lower()
    item = next((x for x in q if x.get("targets") and (not _want or x["key"] == _want)), None)
    if not item:
        print("backfill: queue empty — nothing to do")
        return
    before = scored(item["file"])
    targets = [t for t in item["targets"] if t not in before and not t.startswith("@")]
    if not targets:
        item["targets"] = []
        json.dump(q, open(QP, "w"), separators=(",", ":"))
        print(f"backfill: {item['key']} already complete")
        return

    # live season first: hard cap on backfill scoring per rolling 20 hours
    cap = int(os.environ.get("BACKFILL_DAILY_CAP", "500"))
    # Saturday and Sunday (UTC) have no earnings calls and no live digest, so the backfill
    # gets a much larger allowance. Monday starts with the weekend's count still inside the
    # rolling window, which keeps the backfill quiet while the live runs catch up.
    if datetime.datetime.utcnow().weekday() >= 5:
        cap = max(cap, int(os.environ.get("BACKFILL_WEEKEND_CAP") or cap))
    try: _log = json.load(open(LOG))
    except Exception: _log = []
    _cut = (datetime.datetime.utcnow() - datetime.timedelta(hours=20)).isoformat(timespec="minutes")
    used = sum(int(e.get("scored") or 0) for e in _log if e.get("at", "") >= _cut)
    room = cap - used
    if room <= 0:
        print(f"backfill: daily cap reached ({used}/{cap}); leaving quota for the live season")
        return
    targets = targets[:min(room, 120)]

    tf = os.path.join(ROOT, ".backfill_targets.json")
    json.dump(targets, open(tf, "w"))
    label = item.get("season") or f"Q{item['key'][-1]} {item['key'][:4]}"
    env = dict(os.environ, DIGEST_START=item["start"], DIGEST_END=item["end"],
               SCORES_FILE=item["file"], SEASON_LABEL=label, TARGETS_FILE=tf, SKIP_EMAIL="1")
    print(f"backfill: {item['key']} — {len(targets)} targets, window {item['start']}..{item['end']}")
    err_tail, rc = "", None
    errp = os.path.join(ROOT, ".backfill_stderr.txt")
    try:
        with open(errp, "w") as ef:
            r = subprocess.run([sys.executable, os.path.join(ROOT, "src", "earnings_monitor.py")],
                               env=env, cwd=ROOT, stderr=ef,
                               timeout=int(os.environ.get("BACKFILL_BUDGET_S", "2900")))
        rc = r.returncode
    except subprocess.TimeoutExpired:
        print("backfill: time budget reached (scores are saved per company)")
    try:
        import re
        raw = open(errp).read()[-600:]
        # the log is committed to a public repo: strip anything that looks like an address or key
        err_tail = re.sub(r"[\w.+-]+@[\w-]+\.[\w.-]+", "<email>", raw)
        err_tail = re.sub(r"[A-Za-z0-9_\-]{28,}", "<redacted>", err_tail)[-400:]
        os.remove(errp)
    except Exception:
        pass
    finally:
        try: os.remove(tf)
        except OSError: pass

    after = scored(item["file"])
    gained = sorted((after - before) & set(targets))
    remaining = [t for t in item["targets"] if t not in after and not t.startswith("@")]

    # did the run get to look? (throttled runs must not retire a season)
    diag = {}
    try: diag = json.load(open(os.path.join(ROOT, "digest_diag.json")))
    except Exception: pass
    looked = (str(diag.get("transcripts_probe")) == "200"
              and (diag.get("window") or [""])[0][:10] == item["start"])
    exhausted = (looked and not gained and int(diag.get("to_process") or 0) == 0
                 and len(targets) >= len(remaining))
    if looked and not gained and not exhausted:
        # this slice had no transcripts: set it aside so the next run tries new names
        item.setdefault("unavailable", []).extend(targets)
        remaining = [t for t in remaining if t not in set(targets)]

    item["targets"] = [] if exhausted else remaining
    if exhausted:
        item["unavailable"] = sorted(set(item.get("unavailable") or []) | set(remaining))
    json.dump(q, open(QP, "w"), separators=(",", ":"))

    try: log = json.load(open(LOG))
    except Exception: log = []
    log.append({"at": datetime.datetime.utcnow().isoformat(timespec="minutes"), "season": item["key"],
                "scored": len(gained), "remaining": len(item["targets"]),
                "retired": bool(exhausted), "probe": diag.get("transcripts_probe"),
                "window": (diag.get("window") or [""])[0][:10], "rc": rc, "err": err_tail})
    json.dump(log[-200:], open(LOG, "w"), indent=1)
    left = sum(len(x.get("targets") or []) for x in q)
    # Tell the workflow whether to start another run: only when THIS run scored something.
    # (Reading the last log entry instead looped forever once the cap was reached, because
    # a capped run exits early without writing a log entry.)
    if gained and os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as _go: _go.write("chain=1\n")
    print(f"backfill: {item['key']} +{len(gained)} scored, {len(item['targets'])} left in season"
          f"{' (retired; ' + str(len(remaining)) + ' unavailable)' if exhausted else ''}; {left} left overall")

if __name__ == "__main__":
    main()
