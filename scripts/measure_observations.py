"""Token cost of page observations for qwen/qwen3.8-27b, counted by LM Studio.

Used for the "Measured so far" table in lessons/12-the-browser/OUTLINE.md.

For each page: Playwright's AI accessibility snapshot (whole page, with refs),
the same capped at 20,000 chars, cut to interactive lines, cut to the
1280x720 viewport, and both; the page's visible text; and a 1280x720 viewport
JPEG screenshot. Tokens = prompt_tokens(Hi + observation) - prompt_tokens(Hi).

Needs LM Studio on port 1234 with the 27B loaded, internet access, and
Playwright (not a project dependency):

    uv run --with playwright python -m playwright install chromium
    uv run --with playwright python scripts/measure_observations.py OUTDIR

Prints one JSON line per page, and writes obs_tokens.json plus each page's
snapshot (snap_N.txt) and viewport snapshot (vp_N.txt) to OUTDIR.
"""
import base64, json, re, sys
from pathlib import Path
from openai import OpenAI
from playwright.sync_api import sync_playwright

PAGES = [
    ("example.com", "https://example.com/"),
    ("httpbin form", "https://httpbin.org/forms/post"),
    ("Hacker News", "https://news.ycombinator.com/"),
    ("Wikipedia: Quokka", "https://en.wikipedia.org/wiki/Quokka"),
    ("Python docs: pathlib", "https://docs.python.org/3/library/pathlib.html"),
    ("GitHub: qwen-code repo", "https://github.com/QwenLM/qwen-code"),
]
INTERACTIVE = re.compile(r"^\s*- (button|link|textbox|searchbox|checkbox|radio|combobox|option|menuitem|tab|slider|spinbutton|switch)\b")
CAP = 20_000
BOX = re.compile(r" \[box=(-?\d+),(-?\d+),(\d+),(\d+)\]")
CHUNK = 30_000  # chars per counting request, to stay inside the 32K context

c = OpenAI(base_url="http://localhost:1234/v1", api_key="x")
M = "qwen/qwen3.8-27b"

def prompt_tokens(content):
    r = c.chat.completions.create(model=M, messages=[{"role": "user", "content": content}], max_tokens=1)
    return r.usage.prompt_tokens

BASE = prompt_tokens([{"type": "text", "text": "Hi"}])

def text_tokens(s):
    return sum(prompt_tokens([{"type": "text", "text": "Hi"}, {"type": "text", "text": s[i:i + CHUNK]}]) - BASE
               for i in range(0, len(s), CHUNK)) if s else 0

def image_tokens(jpeg):
    url = "data:image/jpeg;base64," + base64.b64encode(jpeg).decode()
    return prompt_tokens([{"type": "text", "text": "Hi"}, {"type": "image_url", "image_url": {"url": url}}]) - BASE

out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
rows = []
with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(viewport={"width": 1280, "height": 720})
    for name, url in PAGES:
        pg = ctx.new_page()
        try:
            pg.goto(url, wait_until="load", timeout=30_000)
            pg.wait_for_timeout(1000)
            snap = pg.aria_snapshot(mode="ai")
            boxed = pg.aria_snapshot(mode="ai", boxes=True)
            vp, keep = [], False
            for l in boxed.splitlines():
                m = BOX.search(l)
                if m:
                    x, y, w, h = map(int, m.groups())
                    keep = w > 0 and h > 0 and y < 720 and y + h > 0 and x < 1280 and x + w > 0
                if keep:
                    vp.append(BOX.sub("", l))
            vp_snap = "\n".join(vp)
            vp_inter = "\n".join(l for l in vp if INTERACTIVE.match(l))
            inter = "\n".join(l for l in snap.splitlines() if INTERACTIVE.match(l))
            text = pg.inner_text("body")
            shot = pg.screenshot(type="jpeg", quality=80)
            row = dict(page=name,
                       snap_chars=len(snap), snap_tok=text_tokens(snap),
                       cap_tok=text_tokens(snap[:CAP]),
                       inter_lines=inter.count("\n") + 1 if inter else 0, inter_chars=len(inter), inter_tok=text_tokens(inter),
                       text_chars=len(text), text_tok=text_tokens(text),
                       vp_snap_tok=text_tokens(vp_snap), vp_inter_lines=len([l for l in vp if INTERACTIVE.match(l)]), vp_inter_tok=text_tokens(vp_inter),
                       shot_tok=image_tokens(shot))
            open(out / f"vp_{len(rows)}.txt", "w").write(vp_snap)
            open(out / f"snap_{len(rows)}.txt", "w").write(snap)
        except Exception as e:
            row = dict(page=name, error=f"{type(e).__name__}: {str(e)[:200]}")
        rows.append(row)
        print(json.dumps(row), flush=True)
        pg.close()
    b.close()
json.dump(rows, open(out / "obs_tokens.json", "w"), indent=1)
