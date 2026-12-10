# Night Watch: real-time rule engine (RUET CSE Fest 2K27, Mission 01)

Byte City AI Hackathon, online preliminary. One HTTP service: `GET /health` and `POST /decide`.

## What it does
Night Watch is Byte City Bank's real-time fraud rule engine. The grader streams simulated banking nights to it;
for every event it returns exactly one decision (`APPROVE`, `HOLD`, `DECLINE` or `ACK`), with reason codes,
matched rules, facts and the account's balance.

- **Rules arrive as spoken English and change mid-night.** A deterministic parser (no LLM, no API key) turns each
  rule into an exact condition tree using the published keyword table and the desk's wording conventions.
- **Money is real.** A per-night ledger tracks balances, holds, freezes and hourly analyst capacity; a per-night lock
  means concurrent withdrawals can never overdraw an account.
- **Delivery is messy.** Events are put back in `seq` order with a reorder buffer and a 1500 ms gap timeout;
  duplicates return the stored answer, late copies get `409 STALE_SEQ`.
- **Features see the whole night.** Every event is kept, and all 49 `f.*` features are computed from that history,
  so a rule added mid-night still sees what happened before it.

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

Hosted on Render (Docker, from this repository, single instance). The free plan sleeps after 15 idle minutes,
and waking takes longer than the grader's 8 s limit. The [`keep-alive` GitHub Actions workflow](.github/workflows/keepalive.yml)
therefore pings `/health` every 4 minutes through the evaluation window (10–12 Dec 2026). A fresh run starts every
30 minutes, and it stops by itself after 12 Dec 2026, 17:00 UTC.

> **Do not push to `main` during the evaluation window.** Render redeploys on every push, and a restart wipes the
> nights held in memory.

## Parser results
The parser is tested against generated rewordings that follow the desk's conventions (Rule Language §1.7), each
with its exact expected compiled rule. A wrong parse is treated as worse than a refusal, and the suite asserts zero.

| Test set | Exact | Refused | Wrong |
|---|---|---|---|
| Night 0 rules, 200 rewordings each | 400 / 400 | 0 | 0 |
| Every single-condition phrasing | 505 / 505 | 0 | 0 |
| Generated paraphrases (two random seeds) | 1500 / 1500 per seed | 0 | 0 |
| Holdout wordings written after tuning | 25 / 26 | 0 | 1* |

\*Compiles `segment in ["ELDERLY"]` instead of `segment eq "ELDERLY"`: always the same result.
Parsing takes about 0.7 ms per rule on average.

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

The engine tests cover validation errors, the gap timeout and stale seqs, duplicates and payload mismatches,
30 concurrent withdrawals on one account, freeze, hold capacity, analyst verdicts and missing-fact semantics.

## Deploy (any host, ONE worker, always-on)
- Docker: `docker build -t nightwatch . && docker run -p 8000:8000 nightwatch`
- Without Docker: start command `uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1`
- Never run more than one worker or replica (state is in memory). Don't restart during the 48 h evaluation.

## How it works (per event)
1. `main.py`: the two endpoints; parses the JSON body and creates a night on `SESSION_START`
2. `validate.py`: 400 errors, no state touched
3. `session.py`: dedup (stored answers, 409 PAYLOAD_MISMATCH / STALE_SEQ) + reorder buffer with gap timeout + per-night lock
4. `pipeline.py`: dispatch → money in → frozen → funds → facts → rules → hold capacity → freeze → ledger
5. `ledger.py`: available balances, open holds, frozen accounts, holds used per Dhaka clock hour, analyst verdicts
6. `parser.py`: English rule → condition tree (outcome words, grouping words, signature match against the keyword table)
7. `compiler.py`: validates each parsed rule and caches by text
8. `features.py`: all built-ins and f.* features, computed from the night's history on demand
9. `rules.py`: strict-type operators, missing → false, priority/stop/default

## Assumptions to confirm with the Participant Guidelines
- Several matched rules with different decisions: most severe wins (DECLINE > HOLD > APPROVE); reason codes are the distinct reasons of the rules that gave that decision, in evaluation order. One function: `rules.combine`.
- A rule that cannot be compiled is dropped and the ruleset is still ACKed (a 422 would discard every rule).
- Duplicate detection compares the payload without `received_at`.
