"""Evaluate compiled rules (Rule Language §1.1-1.4)."""
import unicodedata

from .features import MISSING

SEVERITY = {"APPROVE": 0, "HOLD": 1, "DECLINE": 2}


def _num(v):
    return isinstance(v, int) and not isinstance(v, bool)


def _same_type(a, b):
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool)
    if _num(a) or _num(b):
        return _num(a) and _num(b)
    return type(a) is type(b)


def _eq(a, b):
    return _same_type(a, b) and a == b


def _norm(s):
    return unicodedata.normalize("NFC", s).lower()


def leaf(fact_v, op, value):
    if op == "is_missing":
        return fact_v is MISSING or fact_v is None
    if fact_v is MISSING or fact_v is None:
        return False
    if op == "eq":
        return _eq(fact_v, value)
    if op == "neq":
        return _same_type(fact_v, value) and fact_v != value
    if op in ("gt", "gte", "lt", "lte"):
        if not (_num(fact_v) and _num(value)):
            return False
        return {"gt": fact_v > value, "gte": fact_v >= value,
                "lt": fact_v < value, "lte": fact_v <= value}[op]
    if op in ("in", "not_in"):
        if not isinstance(value, list):
            return False
        hit = any(_eq(fact_v, x) for x in value)
        return hit if op == "in" else not hit
    if op == "contains_any":
        if not isinstance(fact_v, str) or not isinstance(value, list):
            return False
        f = _norm(fact_v)
        return any(isinstance(x, str) and _norm(x) in f for x in value)
    return False


def evaluate(cond, get):
    if "all" in cond:
        return all(evaluate(c, get) for c in cond["all"])
    if "any" in cond:
        return any(evaluate(c, get) for c in cond["any"])
    if "not" in cond:
        return not evaluate(cond["not"], get)
    return leaf(get(cond["fact"]), cond["op"], cond.get("value"))


def facts_read(cond, out):
    if "all" in cond or "any" in cond:
        for c in cond.get("all", cond.get("any", [])):
            facts_read(c, out)
    elif "not" in cond:
        facts_read(cond["not"], out)
    else:
        if cond["fact"] not in out:
            out.append(cond["fact"])
    return out


def ordered_rules(ruleset):
    rules = [r for r in ruleset["rules"] if r.get("enabled")]
    return sorted(rules, key=lambda r: (r["priority"], r["id"]))


def run_rules(ruleset, default, get):
    """Return (decision, reason_codes, matched_rules, freeze)."""
    matched = []
    if ruleset:
        for r in ordered_rules(ruleset):
            c = r["compiled"]
            if evaluate(c["when"], get):
                matched.append((r["id"], c["then"]))
                if c["stop"]:
                    break
    return combine(matched, default)


def combine(matched, default):
    """ASSUMPTION (not stated in the PDFs we have): with several matches the
    most severe decision wins (DECLINE > HOLD > APPROVE); reason_codes are the
    distinct reasons of the matched rules that gave that decision, in
    evaluation order. Change only this function if the guidelines differ."""
    if not matched:
        d = default or {"decision": "APPROVE", "reason": "NONE"}
        return d["decision"], [d["reason"]], [], False
    decision = max((t["decision"] for _, t in matched), key=SEVERITY.get)
    reasons = []
    for _, t in matched:
        if t["decision"] == decision and t["reason"] not in reasons:
            reasons.append(t["reason"])
    if len(reasons) > 1 and "NONE" in reasons:
        reasons.remove("NONE")
    freeze = any(t["decision"] == "DECLINE" and t.get("freeze") for _, t in matched)
    return decision, reasons or ["NONE"], [rid for rid, _ in matched], freeze
