# Camp Supply Co.

The shop's website: a small Python server (`server.py`, standard library only) and the pages it serves (`static/`).

- Run it: `python server.py --port 8000`, then open http://127.0.0.1:8000/
- Tests: `python -m pytest -q` (they test the server's API)
- The order form is `static/index.html`; its script is `static/app.js`.
