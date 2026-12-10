# Night Watch: real-time rule engine (RUET CSE Fest 2K27, Mission 01)

One HTTP service: `GET /health` and `POST /decide`.

## Live deployment
**Base URL:** https://night-watch-byte-city-ai-hackathon.onrender.com

| Endpoint | Purpose |
|---|---|
| `GET /health` | returns `{"status":"ok"}` |
| `POST /decide` | one event in, one decision out (Problem Statement §7–8) |

```bash
curl https://night-watch-byte-city-ai-hackathon.onrender.com/health
.venv/bin/python -m tests.replay https://night-watch-byte-city-ai-hackathon.onrender.com tests/data/Night_Watch_Night_0.json --session CHECK-1
```

Checked against the live URL on 10 Dec 2026:
- Night 0 replay: 7/7 responses exact, including the out-of-order wave; a second replay of the same session returns the stored answers (idempotency)
- 20 nights replayed concurrently: all correct, 1.5 s total
- Error codes: `400 MALFORMED_JSON`, `400 UNKNOWN_SESSION`
- `GET /health` round trip: about 0.11 s

Hosted on Render (Docker, from this repository, single instance). The free plan sleeps after 15 idle minutes and waking takes longer than the grader's 8 s limit, so `/health` is kept pinged during the evaluation window (10–12 Dec 2026) by the
[`keep-alive` GitHub Actions workflow](.github/workflows/keepalive.yml): a ping every 4 minutes,
a fresh run every 30 minutes, stopping by itself after 12 Dec 2026, 17:00 UTC.

## Run locally
```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/uvicorn app.main:app --port 8000 --workers 1
```

## Test
```bash
.venv/bin/python -m pytest -q                                   # engine + parser tests (44)
.venv/bin/python -m tests.paraphrases                           # parser vs ~1900 generated rewordings
.venv/bin/python -m tests.holdout                               # parser vs untuned wordings
.venv/bin/python -m tests.replay http://127.0.0.1:8000 tests/data/Night_Watch_Night_0.json
```

## Deploy (any host, ONE worker, always-on)
- Docker: `docker build -t nightwatch . && docker run -p 8000:8000 nightwatch`
- Render / Railway: start command `uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1`
- Never run more than one worker or replica (state is in memory). Don't restart during the 48 h evaluation.

## How it works (per event)
1. `validate.py`: 400 errors, no state touched
2. `session.py`: dedup (stored answers, 409 PAYLOAD_MISMATCH / STALE_SEQ) + reorder buffer with gap timeout
3. `pipeline.py`: dispatch → money in → frozen → funds → facts → rules → hold capacity → freeze → ledger
4. `parser.py`: English rule → condition tree (outcome regex, grouping words, signature match against the keyword table)
5. `compiler.py`: validates each parsed rule and caches by text (parser only, no LLM)
6. `features.py`: all built-ins and f.* features, computed from the night's history on demand
7. `rules.py`: strict-type operators, missing → false, priority/stop/default

## Assumptions to confirm with the Participant Guidelines
- Several matched rules with different decisions: most severe wins (DECLINE > HOLD > APPROVE); reason codes are the distinct reasons of the rules that gave that decision, in evaluation order. One function: `rules.combine`.
- A rule that cannot be compiled is dropped and the ruleset is still ACKed (a 422 would discard every rule).
- Duplicate detection compares the payload without `received_at`.
