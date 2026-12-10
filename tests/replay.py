"""Replay a Night file (like Night_Watch_Night_0.json) against a running server
and diff every response.  Usage:
    python -m tests.replay http://127.0.0.1:8000 tests/data/Night_Watch_Night_0.json [--session NEWID]
"""
import asyncio
import json
import sys

import httpx

GRADED = ["decision", "reason_codes", "matched_rules", "actions", "balance_after", "facts", "error"]


def groups(deliveries):
    """Consecutive deliveries of the same out-of-order wave block go together."""
    out, cur, key = [], [], None
    for d in deliveries:
        k = (d["wave"], d.get("block")) if d["wave"] != "seq" else None
        if k is None or k != key:
            if cur:
                out.append(cur)
            cur = []
        cur.append(d)
        key = k
    if cur:
        out.append(cur)
    return out


def diff(exp_status, exp_body, status, body):
    errs = []
    if status != exp_status:
        errs.append(f"status {status} != {exp_status}")
    for f in GRADED:
        if f == "facts":
            for k, v in (exp_body.get("facts") or {}).items():
                got = (body.get("facts") or {}).get(k, "<absent>")
                if got != v or type(got) is not type(v):
                    errs.append(f"facts.{k}: {got!r} != {v!r}")
            continue
        if f in exp_body and body.get(f) != exp_body[f]:
            errs.append(f"{f}: {body.get(f)!r} != {exp_body[f]!r}")
    return errs


async def run(base, path, session_override=None):
    night = json.load(open(path))
    ok = bad = 0
    async with httpx.AsyncClient(base_url=base, timeout=10) as c:
        async def send(d, delay):
            await asyncio.sleep(delay)
            ev = dict(d["event"])
            if session_override:
                ev["session_id"] = session_override
            r = await c.post("/decide", json=ev)
            return d, r.status_code, r.json()

        orders = [w["order"] for w in night.get("waves", []) if w.get("kind") == "ooo"]
        for g in groups(night["deliveries"]):
            seqs = {d["event"]["seq"] for d in g}
            for order in orders:
                if seqs and seqs <= set(order):
                    g.sort(key=lambda d: order.index(d["event"]["seq"]))
            res = await asyncio.gather(*(send(d, i * 0.05) for i, d in enumerate(g)))
            for d, st, body in res:
                errs = diff(d["status"], d["body"], st, body)
                tag = f"seq {d['event']['seq']:>3} {d['event']['type']:<16}"
                if errs:
                    bad += 1
                    print(f"FAIL {tag} " + "; ".join(errs))
                else:
                    ok += 1
                    print(f"ok   {tag} {body.get('decision', body.get('error'))}")
    print(f"\n{ok} ok, {bad} failed")
    return bad == 0


if __name__ == "__main__":
    sess = sys.argv[sys.argv.index("--session") + 1] if "--session" in sys.argv else None
    sys.exit(0 if asyncio.run(run(sys.argv[1], sys.argv[2], sess)) else 1)
