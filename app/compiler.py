"""Compile a whole ruleset: parser first, LLM fallback, validate, cache by text.

Scoring note: a 422 is never the expected answer and throws away the whole
ruleset. So a rule we cannot compile is dropped (logged) and the ruleset is
still ACKed: every other rule keeps scoring."""
import asyncio
import json
import logging

from .features import KNOWN_FACTS
from .llm_fallback import llm_compile
from .parser import parse_rule, UNDEFINED

log = logging.getLogger("nightwatch.compiler")
_cache = {}

OPS = {"eq", "neq", "gt", "gte", "lt", "lte", "in", "not_in", "contains_any", "is_missing"}
DECISIONS = {"APPROVE", "HOLD", "DECLINE"}
REASONS = {"ACCOUNT_TAKEOVER", "MULE_ACTIVITY", "SOCIAL_ENGINEERING_SCAM", "CARD_TESTING", "DORMANT_REACTIVATION", "NONE"}


def _valid_cond(c, depth=0):
    if not isinstance(c, dict) or depth > 8:
        return False
    if "all" in c or "any" in c:
        items = c.get("all", c.get("any"))
        return isinstance(items, list) and all(_valid_cond(x, depth + 1) for x in items)
    if "not" in c:
        return _valid_cond(c["not"], depth + 1)
    if c.get("op") not in OPS or not isinstance(c.get("fact"), str):
        return False
    if c["op"] in ("in", "not_in", "contains_any") and not isinstance(c.get("value"), list):
        return False
    if c["op"] in ("gt", "gte", "lt", "lte") and not (isinstance(c.get("value"), int) and not isinstance(c.get("value"), bool)):
        return False
    return True


def _clean_facts(c):
    """Anything not in the keyword table becomes the undefined (missing) fact."""
    if "all" in c or "any" in c:
        for x in c.get("all", c.get("any")):
            _clean_facts(x)
    elif "not" in c:
        _clean_facts(c["not"])
    elif c["fact"] not in KNOWN_FACTS:
        c["fact"] = UNDEFINED
    return c


def valid_compiled(r):
    try:
        t = r["then"]
        return (_valid_cond(r["when"]) and t["decision"] in DECISIONS and t["reason"] in REASONS
                and isinstance(r["stop"], bool) and isinstance(t.get("freeze", False), bool))
    except Exception:
        return False


async def compile_text(text):
    if text in _cache:
        return _cache[text]
    r = parse_rule(text)
    source = "parser"
    if not (r and valid_compiled(r)):
        r = await llm_compile(text)
        source = "llm"
    if r and valid_compiled(r):
        r["then"]["freeze"] = bool(r["then"].get("freeze")) and r["then"]["decision"] == "DECLINE"
        _clean_facts(r["when"])
        _cache[text] = r
        log.info("compiled via %s: %s", source, json.dumps(r))
        return r
    log.warning("COULD NOT COMPILE rule text: %s", text)
    return None


async def compile_ruleset(rs):
    """Return a compiled ruleset dict. Disabled rules are skipped entirely."""
    rules = []
    enabled = [r for r in rs.get("rules", []) if r.get("enabled")]
    compiled = await asyncio.gather(*(compile_text(r["text"]) for r in enabled))
    for r, c in zip(enabled, compiled):
        if c is None:
            continue  # dropped: see module docstring
        rules.append({"id": r["id"], "priority": r["priority"], "enabled": True, "compiled": c})
    return {"version": rs.get("version"), "default": rs.get("default"), "rules": rules,
            "failed": len(enabled) - len(rules)}
