import asyncio
import json
import random

import httpx
import pytest

from app.main import app, SESSIONS

CUST = {"id": "C-1", "segment": "SALARIED", "age_band": "26-35", "account_age_days": 900,
        "last_active_days": 1, "avg_monthly_out": 20000, "home_geo": "Rajshahi"}
CUST2 = dict(CUST, id="C-2")
_sid = [0]


def ts(m):
    return f"2026-12-10T{22 + m // 60:02d}:{m % 60:02d}:00+06:00"


def start(rules, cap=5, sid=None):
    _sid[0] += 1
    sid = sid or f"T-{_sid[0]}"
    return sid, {"session_id": sid, "seq": 1, "type": "SESSION_START", "ts": ts(0), "received_at": ts(0),
                 "config": {"night_start": ts(0), "night_end": "2026-12-11T04:00:00+06:00",
                            "hold_capacity_per_hour": cap, "gap_timeout_ms": 1500,
                            "accounts": [{"account_id": "A-1", "customer_id": "C-1", "balance": 80000},
                                         {"account_id": "A-2", "customer_id": "C-2", "balance": 1000}],
                            "rules": {"version": "T", "default": {"decision": "APPROVE", "reason": "NONE"},
                                      "rules": rules}}}


def transfer(sid, seq, minute, amount, payee="X-9", rail="NPSB", first_seen=None, memo=None, acct="A-1", cust=CUST):
    ev = {"session_id": sid, "seq": seq, "type": "TRANSFER", "ts": ts(minute), "received_at": ts(minute),
          "customer": cust, "account_id": acct, "amount": amount, "rail": rail, "device_id": "D-1",
          "geo": "Dhaka", "counterparty": {"account_id": payee, "bank": "B", "name": "N", "first_seen": first_seen}}
    if memo is not None:
        ev["memo"] = memo
    return ev


def rule(rid, text, prio=10, enabled=True):
    return {"id": rid, "priority": prio, "enabled": enabled, "text": text}


@pytest.fixture
def client():
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t")


async def post(c, ev):
    r = await c.post("/decide", json=ev)
    return r.status_code, r.json()


@pytest.mark.asyncio
async def test_validation(client):
    async with client as c:
        r = await c.post("/decide", content=b"{not json")
        assert (r.status_code, r.json()) == (400, {"error": "MALFORMED_JSON"})
        r = await c.post("/decide", content=b"[1,2]")
        assert r.json() == {"error": "MALFORMED_JSON"}
        sid, s = start([])
        assert (await post(c, s))[0] == 200
        ev = transfer(sid, 2, 1, -5)
        assert await post(c, ev) == (400, {"error": "INVALID_FIELD"})
        ev = transfer(sid, 2, 1, 100); del ev["rail"]
        assert await post(c, ev) == (400, {"error": "MISSING_FIELD"})
        ev = transfer(sid, 2, 1, 100); ev["amount"] = True
        assert await post(c, ev) == (400, {"error": "INVALID_FIELD"})
        ev = transfer(sid, 2, 1, 100); ev["type"] = "TELEPORT"
        assert await post(c, ev) == (400, {"error": "UNKNOWN_TYPE"})
        ev = transfer("NOPE", 2, 1, 100)
        assert await post(c, ev) == (400, {"error": "UNKNOWN_SESSION"})
        ev = transfer(sid, 2, 1, 100, acct="A-404")
        assert await post(c, ev) == (400, {"error": "UNKNOWN_ACCOUNT"})
        ev = transfer(sid, 2, 1, 100, rail="INTERNAL", payee="A-404")
        assert await post(c, ev) == (400, {"error": "UNKNOWN_ACCOUNT"})
        ev = transfer(sid, 2, 1, 100); ev["ts"] = "2026-12-10 22:01:00"
        assert await post(c, ev) == (400, {"error": "INVALID_FIELD"})
        # invalid events did not take seq 2: a valid one still works
        st, b = await post(c, transfer(sid, 2, 1, 100))
        assert st == 200 and b["decision"] == "APPROVE" and b["balance_after"] == 79900


@pytest.mark.asyncio
async def test_gap_timeout_and_stale(client):
    async with client as c:
        sid, s = start([])
        await post(c, s)
        st, b = await post(c, transfer(sid, 3, 2, 100))     # seq 2 is lost
        assert st == 200 and b["balance_after"] == 79900
        assert await post(c, transfer(sid, 2, 1, 100)) == (409, {"error": "STALE_SEQ"})


@pytest.mark.asyncio
async def test_duplicate_and_mismatch(client):
    async with client as c:
        sid, s = start([])
        await post(c, s)
        a = await post(c, transfer(sid, 2, 1, 100))
        assert await post(c, transfer(sid, 2, 1, 100)) == a
        assert await post(c, transfer(sid, 2, 1, 999)) == (409, {"error": "PAYLOAD_MISMATCH"})


@pytest.mark.asyncio
async def test_concurrency_no_overdraft(client):
    async with client as c:
        sid, s = start([])
        await post(c, s)
        evs = [transfer(sid, i, i, 10000) for i in range(2, 32)]
        random.shuffle(evs)
        res = await asyncio.gather(*(post(c, e) for e in evs))
        approved = [b for st, b in res if b["decision"] == "APPROVE"]
        assert len(approved) == 8
        assert SESSIONS[sid].ledger.available("A-1") == 0
        bysq = {e["seq"]: b for e, (st, b) in zip(evs, res)}
        assert all(bysq[i]["decision"] == "APPROVE" for i in range(2, 10))
        assert all(bysq[i]["reason_codes"] == ["INSUFFICIENT_FUNDS"] for i in range(10, 32))


@pytest.mark.asyncio
async def test_freeze_hold_verdict_capacity(client):
    rules = [
        rule("R-BIG", "If the amount is 50000 Taka or more, decline it as an account takeover, freeze the account, and don't check any further rules.", 5),
        rule("R-NEW", "If it's a transfer to a payee this customer has never paid before, hold it for the analysts as a social engineering scam, and keep checking the rest.", 10),
        rule("R-CF", "If the analysts have confirmed this payee as a fraudster, decline it as mule activity, and don't check any further rules.", 1),
    ]
    async with client as c:
        sid, s = start(rules, cap=1)
        await post(c, s)
        st, b = await post(c, transfer(sid, 2, 1, 5000, payee="X-1"))
        assert b["decision"] == "HOLD" and b["balance_after"] == 75000
        assert b["facts"]["counterparty.is_new"] is True and b["facts"]["counterparty.confirmed_fraud"] is False
        st, b = await post(c, transfer(sid, 3, 2, 1000, payee="X-2"))      # capacity 1 used up
        assert b["decision"] == "APPROVE" and b["reason_codes"] == ["HOLD_CAPACITY_EXCEEDED"] and b["matched_rules"] == ["R-NEW"]
        await post(c, {"session_id": sid, "seq": 4, "type": "ANALYST_VERDICT", "ts": ts(3), "received_at": ts(3),
                       "ref_seq": 2, "verdict": "FRAUD"})
        assert SESSIONS[sid].ledger.available("A-1") == 79000 - 0  # 80000 - 1000 approved; 5000 released
        st, b = await post(c, transfer(sid, 5, 4, 100, payee="X-1", first_seen="2026-01-01"))
        assert b["decision"] == "DECLINE" and b["reason_codes"] == ["MULE_ACTIVITY"] and b["actions"] == []
        st, b = await post(c, transfer(sid, 6, 5, 60000, first_seen="2026-01-01"))
        assert b["decision"] == "DECLINE" and b["actions"] == [{"type": "FREEZE", "account_id": "A-1"}]
        st, b = await post(c, transfer(sid, 7, 6, 10, first_seen="2026-01-01"))
        assert b["reason_codes"] == ["ACCOUNT_FROZEN"] and b["matched_rules"] == []
        st, b = await post(c, {"session_id": sid, "seq": 8, "type": "SALARY_CREDIT", "ts": ts(7), "received_at": ts(7),
                               "customer": CUST, "account_id": "A-1", "amount": 500, "source": "ACME"})
        assert b["decision"] == "APPROVE" and b["balance_after"] == 79500


@pytest.mark.asyncio
async def test_missing_fact_semantics(client):
    rules = [rule("R-M", 'If the memo the customer wrote is not equal to "gift", hold it for the analysts as a social engineering scam, and keep checking the rest.')]
    async with client as c:
        sid, s = start(rules)
        await post(c, s)
        st, b = await post(c, transfer(sid, 2, 1, 10, first_seen="2026-01-01"))       # no memo -> neq false
        assert b["decision"] == "APPROVE"
        st, b = await post(c, transfer(sid, 3, 2, 10, first_seen="2026-01-01", memo="loan"))
        assert b["decision"] == "HOLD"
