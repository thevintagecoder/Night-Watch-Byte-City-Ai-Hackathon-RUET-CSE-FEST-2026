"""LLM fallback: only used for a rule text the deterministic parser can't read.

Needs credentials (ANTHROPIC_API_KEY on the server). Without them, or on any
error/timeout, it returns None and the rule counts as not compiled."""
import json
import os

from .features import FEATURES, BUILTINS, EVENT_FIELDS

MODEL = os.environ.get("NIGHTWATCH_MODEL", "claude-opus-5-5")
TIMEOUT_S = float(os.environ.get("NIGHTWATCH_LLM_TIMEOUT", "6"))

_client = None


def _get_client():
    global _client
    if _client is None:
        from anthropic import AsyncAnthropic
        _client = AsyncAnthropic(timeout=TIMEOUT_S, max_retries=0)
    return _client


def _feature_lines():
    out = []
    for n, f in sorted(FEATURES.items()):
        desc = f"{f['measure']} of {'/'.join(f['types'])} with same {f['key']}"
        if f["filter"]:
            desc += f", filter {f['filter']}"
        if f["field"]:
            desc += f", field {f['field']}"
        if f["window"]:
            desc += f", window {f['window']} min before this event"
        desc += ", current event counts" if f["inc"] else ""
        out.append(f"{n}: {desc}")
    return "\n".join(out)


SYSTEM = f"""You compile one bank fraud rule, spoken in English, into an exact JSON rule.
Output JSON: {{"when": condition, "then": {{"decision": "APPROVE"|"HOLD"|"DECLINE", "reason": "ACCOUNT_TAKEOVER"|"MULE_ACTIVITY"|"SOCIAL_ENGINEERING_SCAM"|"CARD_TESTING"|"DORMANT_REACTIVATION"|"NONE", "freeze": bool}}, "stop": bool}}
condition = {{"fact": keyword, "op": op, "value": v}} | {{"all": [..]}} | {{"any": [..]}} | {{"not": condition}}
ops: eq, neq, gt, gte, lt, lte, in, not_in, contains_any, is_missing.
Conventions: "X or more"/"at least X" = gte; "X or less"/"no more than X" = lte; "more than X" = gt; "less than X" = lt;
"is not equal to"/"is something other than" = neq; "it is not the case that" = not; "is missing or null" = is_missing;
"contains any of these, ignoring case" = contains_any; "is one of"/"is none of" = in/not_in.
Quoted text values are copied exactly. "the number 1" is the integer 1, "the string \\"7000\\"" is a string. Booleans true/false.
"freeze the account" -> freeze true, otherwise false. "don't check any further rules" -> stop true; "keep checking the rest" -> stop false.
Use ONLY these keywords for facts. If the rule mentions something not defined here (e.g. a window that does not exist),
use the fact "x.undefined". Never add conditions that were not said.
Event fields: {", ".join(sorted(EVENT_FIELDS))}
Built-in facts: {", ".join(sorted(BUILTINS))}
Features:
{_feature_lines()}
Example: "If the customer has failed to log in 2 or more times in the 45 minutes before this event, and their SIM was swapped 60 minutes ago or less, hold it for the analysts as an account takeover, and keep checking the rest." ->
{{"when": {{"all": [{{"fact": "f.failed_logins_45m", "op": "gte", "value": 2}}, {{"fact": "f.mins_since_sim_swap", "op": "lte", "value": 60}}]}}, "then": {{"decision": "HOLD", "reason": "ACCOUNT_TAKEOVER", "freeze": false}}, "stop": false}}
Return the compiled rule as a JSON string in the field "rule_json"."""

SCHEMA = {
    "type": "object",
    "properties": {"rule_json": {"type": "string"}},
    "required": ["rule_json"],
    "additionalProperties": False,
}


async def llm_compile(text):
    if not (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")):
        return None
    try:
        resp = await _get_client().beta.messages.create(
            model=MODEL,
            max_tokens=4000,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            system=SYSTEM,
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
            messages=[{"role": "user", "content": text}],
        )
        if resp.stop_reason == "refusal":
            return None
        txt = next(b.text for b in resp.content if b.type == "text")
        return json.loads(json.loads(txt)["rule_json"])
    except Exception as e:
        print("llm_compile failed:", type(e).__name__, e)
        return None
