"""Change a file from outside while the agent is working, at a repeatable moment.

    python3 scripts/watch.py LOGDIR FILE LINE &

When a new log file in LOGDIR gets its first line, wait 0.3 s and append LINE to
FILE, then stop. Gives up after 120 s. Used by the lesson 4 walkthrough (step 5)
to make the stale-file check fire: start it just before an `ask` command.
"""
import sys, time
from pathlib import Path
logdir, target, line = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
before = set(logdir.glob("*.jsonl")) if logdir.exists() else set()
t0 = time.time()
while time.time() - t0 < 120:
    new = [p for p in (logdir.glob("*.jsonl") if logdir.exists() else []) if p not in before]
    if new and new[0].stat().st_size > 0:
        time.sleep(0.3)
        with open(target, "a") as f: f.write(line + "\n")
        print(f"[watch] {time.strftime('%H:%M:%S')} appended {line!r} to {target} after the first log line of {new[0].name}", file=sys.stderr)
        break
    time.sleep(0.02)
