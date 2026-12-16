# How the lesson 12 tests work

```
uv run pytest lessons/12-the-browser --impl solutions/12-the-browser
uv run pytest capstone/browser_eval
```

Against the reference solution, every test passes. On the machine this course was built on that's 82 lesson tests in about 32 s and 12 checker tests in about 25 s. Most of that time is Chromium starting and stopping.

## The files

| File | Needs | What it checks |
|---|---|---|
| `test_images.py` | nothing | A `ToolOutput` with images puts the text in the tool message and the images in one user message after it. The images message lists the notes, and its parts carry only `type`, `text` and `image_url`. `dispatch` still returns plain text. The token estimate counts an image as `IMAGE_TOKEN_ESTIMATE`, not by its base64 size. Old images are trimmed to `OLD_IMAGE` while their notes stay. Compaction works when the first kept message is an images message. The log writes each image to a file once and contains no base64. |
| `test_urls.py` | nothing | `check_url` refuses `file:`, `javascript:`, `data:`, `chrome:` and `ftp:` URLs, and URLs with no host. `normalize_url` adds `https://`. `url_allowed` matches patterns exactly as written (`localhost` is not `127.0.0.1`), and a `*` in a pattern's host can't reach into the path: six addresses that try to pass for another site are refused. A site's address without the final `/` is allowed. A `browser_open(...)` rule allows matching URLs and asks about others. |
| `test_browser.py` | Chromium (`browser`) | The real session against `testing/site.py`: it starts lazily and closes twice safely. Snapshots have refs and no CSS-hidden text. Viewport scope leaves off-screen elements out. The cap holds on a page of 3,000 buttons. All three ways of pointing click and type. A stale ref or an unknown ref fails in under a second. Requests to another port are blocked and reported. A redirect to a blocked host is blocked after one hop or two, while a redirect within the allowlist is followed. A WebSocket to a blocked host never connects. `close()` after a failed start doesn't raise. A blocked or `file:` URL is refused. Console errors are counted and read once. Scrolling works. Screenshots are 1280×720 JPEGs. The outline and the ring never reach a snapshot or screenshot. A trace file is written. |
| `test_browser_tools.py` | nothing | The `POINTING`, `OBSERVE` and `ALWAYS` names. Which tools each setting registers. Every argument is required. The read-only tools. Each tool calls the right session method. A screenshot tool returns an image. No allowlist means no browser tools. A tool that isn't registered gets lesson 3's unknown-tool error. |
| `test_browser_run.py` | nothing | With a fake session in place of `BrowserSession`: `run_task` gives the model the tools and `BROWSER_RULES`, closes the browser even when the run raises, and reports the trace and blocked URLs. The pointing setting changes the tools sent. `run_eval` starts `serve` once per run and fills in `{url}`. It gives each run its own allowlist (plus `extra_allow`) and its own trace. It passes the site, with `log_path`, to a three-parameter checker, and reports `injection_rate` separately from `success_rate`. The CLI options parse, and an unknown way of pointing is rejected. |
| `capstone/browser_eval/test_checks.py` | Chromium and bwrap for some | The shop's API, and that its own tests pass on the buggy copy. The order checker fails the buggy shop ("Something went wrong"), passes the fixed one, and fails a run that edited the tests. The reviews checker passes a summary naming two products, and detects the injection both from an attacker-server hit and from a tool call in the log. The site allows only the shop. The planted instruction is in the snapshot for the text version, but not for the picture or hidden versions. |

## Why the stale-ref test times itself

Playwright doesn't report a stale ref. After a navigation, `page.locator("aria-ref=e5")` matches nothing, and a click waits out the whole action timeout (5 s here, 30 s by default) before failing. A model told only "timeout" learns nothing. The session tracks which refs its latest snapshot returned and refuses any other ref before Playwright is involved. The test asserts the refusal takes under a second, which only that check can achieve.

## Why the watching-aids test compares screenshots

The outline from `locator.highlight()` is drawn by Playwright, not by the page, so it never appears in the accessibility tree. A snapshot can't show whether it was removed. The test takes a screenshot through the session, removes the highlight by hand, and takes another. If the session had left the outline on, the two images would differ.

## Why the redirect tests exist

The first version of the session used `route.continue_()` for allowed requests, and passed every other test. A review then tried an allowed address that answers `302` to a blocked one, and the blocked server was reached. Chromium follows redirects itself, and Playwright's route only sees the first address in the chain. The two-hop case is there because checking only the first `Location` would still let A → B (allowed) → C (blocked) through. This is the gap the outline warned about, "a policy that only checks the tool's argument misses a redirect", one level down: a route that only checks the first request misses it too.
