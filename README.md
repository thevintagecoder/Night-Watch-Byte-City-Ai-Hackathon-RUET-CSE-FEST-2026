# Night Watch: real-time rule engine (RUET CSE Fest 2K27, Mission 01)

One HTTP service: `GET /health` and `POST /decide`.

## Run locally
```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/uvicorn app.main:app --port 8000 --workers 1
```

## Test
```bash
.venv/bin/python -m pytest -q                                   # engine + parser tests
.venv/bin/python -m tests.replay http://127.0.0.1:8000 tests/data/Night_Watch_Night_0.json
```

## Deploy (any host, ONE worker, always-on)
- Docker: `docker build -t nightwatch . && docker run -p 8000:8000 nightwatch`
- Render / Railway: start command `uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1`
- Optional: set `ANTHROPIC_API_KEY` to enable the LLM fallback for rule texts the parser can't read.
- Never run more than one worker or replica (state is in memory). Don't restart during the 48 h evaluation.

## How it works (per event)
1. `validate.py`: 400 errors, no state touched
2. `session.py`: dedup (stored answers, 409 PAYLOAD_MISMATCH / STALE_SEQ) + reorder buffer with gap timeout
3. `pipeline.py`: dispatch → money in → frozen → funds → facts → rules → hold capacity → freeze → ledger
4. `parser.py`: English rule → condition tree (outcome regex, grouping words, signature match against the keyword table)
5. `llm_fallback.py`: only for rules the parser refuses; `compiler.py` validates and caches by text
6. `features.py`: all built-ins and f.* features, computed from the night's history on demand
7. `rules.py`: strict-type operators, missing → false, priority/stop/default

## Assumptions to confirm with the Participant Guidelines
- Several matched rules with different decisions: most severe wins (DECLINE > HOLD > APPROVE); reason codes are the distinct reasons of the rules that gave that decision, in evaluation order. One function: `rules.combine`.
- A rule that cannot be compiled is dropped and the ruleset is still ACKed (a 422 would discard every rule).
- Duplicate detection compares the payload without `received_at`.
