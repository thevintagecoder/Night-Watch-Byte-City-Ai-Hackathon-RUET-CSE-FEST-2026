"""Step 4-6: dispatch one in-order event and produce its response."""
from .compiler import compile_ruleset
from .features import MISSING, fact_value, KNOWN_FACTS
from .rules import facts_read, run_rules

MONEY_IN = {"SALARY_CREDIT", "REMITTANCE_IN"}
MONEY_OUT = {"TRANSFER", "MFS_CASHOUT", "CARD_TXN", "BILL_PAY"}


def ack():
    return 200, {"decision": "ACK", "reason_codes": ["NONE"], "matched_rules": [], "actions": []}


def money_resp(decision, reasons, matched, actions, balance, facts, explanation):
    return 200, {"decision": decision, "reason_codes": reasons, "matched_rules": matched,
                 "actions": actions, "balance_after": balance, "facts": facts,
                 "explanation": explanation}


def graded_fact_names(session):
    names = []
    rs = session.ruleset
    if not rs:
        return names
    for r in rs["rules"]:
        for f in facts_read(r["compiled"]["when"], []):
            if f.startswith("event.") or f not in KNOWN_FACTS:
                continue
            if f not in names:
                names.append(f)
    return names


async def process(session, ev):
    try:
        return await _process(session, ev)
    finally:
        session.history.append(ev)
        session.events_by_seq[ev["seq"]] = ev


async def _process(session, ev):
    typ = ev["type"]
    if typ == "SESSION_START":
        await _install_rules(session, ev["config"]["rules"])
        return ack()
    if typ == "RULES_UPDATE":
        await _install_rules(session, ev["rules"])
        return ack()
    if typ == "ANALYST_VERDICT":
        _verdict(session, ev)
        return ack()
    if typ in MONEY_IN:
        session.ledger.credit(ev["account_id"], ev["amount"])
        bal = session.ledger.available(ev["account_id"])
        return money_resp("APPROVE", ["NONE"], [], [], bal, {},
                          f"APPROVE: money in ({typ}) is always credited; no rules run.")
    if typ in MONEY_OUT:
        return _money_out(session, ev)
    return ack()


async def _install_rules(session, rs):
    compiled = await compile_ruleset(rs)
    session.ruleset = compiled
    session.default = rs.get("default")


def _verdict(session, ev):
    ref = ev["ref_seq"]
    stored = session.responses.get(ref)
    if stored and stored[0] == 200 and stored[1].get("decision") == "HOLD":
        session.ledger.resolve(ref, ev["verdict"])
    target = session.events_by_seq.get(ref)
    if ev["verdict"] == "FRAUD" and target is not None and target["type"] == "TRANSFER":
        session.confirmed_fraud.add(target["counterparty"]["account_id"])


def _money_out(session, ev):
    led = session.ledger
    acct, amount = ev["account_id"], ev["amount"]
    if acct in led.frozen:
        return money_resp("DECLINE", ["ACCOUNT_FROZEN"], [], [], led.available(acct), {},
                          f"DECLINE: account {acct} is frozen.")
    before = led.available(acct)
    if before < amount:
        return money_resp("DECLINE", ["INSUFFICIENT_FUNDS"], [], [], before, {},
                          f"DECLINE: available balance {before} is lower than amount {amount}.")

    cache = {}
    get = lambda name: fact_value(name, ev, session, before, cache)
    decision, reasons, matched, freeze = run_rules(session.ruleset, session.default, get)
    facts = {}
    for name in graded_fact_names(session):
        v = get(name)
        facts[name] = None if v is MISSING else v

    hour_key = ev["ts"][:13]
    if decision == "HOLD" and led.capacity_full(hour_key):
        decision, reasons = "APPROVE", ["HOLD_CAPACITY_EXCEEDED"]

    actions = []
    if decision == "DECLINE" and freeze:
        actions = [{"type": "FREEZE", "account_id": acct}]
        led.frozen.add(acct)

    internal_to = None
    if ev["type"] == "TRANSFER" and ev["rail"] == "INTERNAL":
        internal_to = ev["counterparty"]["account_id"]
    if decision == "APPROVE":
        led.debit(acct, amount)
        if internal_to:
            led.credit(internal_to, amount)
    elif decision == "HOLD":
        led.reserve(ev["seq"], acct, amount, internal_to, hour_key)

    who = f"by {', '.join(matched)}" if matched else "by default (no rule matched)"
    fact_txt = ", ".join(f"{k}={'null' if v is None else str(v).lower() if isinstance(v, bool) else v}" for k, v in facts.items())
    expl = f"{decision} {who} ({', '.join(reasons)})" + (f"; facts: {fact_txt}." if fact_txt else ".")
    if actions:
        expl += f" Account {acct} frozen."
    return money_resp(decision, reasons, matched, actions, led.available(acct), facts, expl)
