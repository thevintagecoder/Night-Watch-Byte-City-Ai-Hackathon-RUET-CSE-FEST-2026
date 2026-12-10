"""Deterministic English -> compiled rule parser (Rule Language §1.7).

parse_rule(text) returns {"when", "then", "stop"} or None when unsure.
"None" means the rule is dropped by the compiler (logged); the ruleset is still ACKed."""
import re

from .features import FEATURES, KNOWN_FACTS

UNDEFINED = "x.undefined"   # a fact the keyword table does not define -> always missing

# ---------------------------------------------------------------- helpers
REASONS = [
    (r"account takeover", "ACCOUNT_TAKEOVER"),
    (r"mule activity", "MULE_ACTIVITY"),
    (r"social engineering scam", "SOCIAL_ENGINEERING_SCAM"),
    (r"card testing", "CARD_TESTING"),
    (r"dormant reactivation", "DORMANT_REACTIVATION"),
    (r"no fraud reason", "NONE"),
]


def normalize(text):
    t = text.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", t).strip()


EXCL = (r"not counting (?:this|the current) (?:one|event)|(?:this|the current) (?:one|event) (?:does not|doesn't|is not|isn't) (?:count|counted|included)"
        r"|excluding (?:this|the current) (?:one|event)|without counting (?:this|the current) (?:one|event)|leaving (?:this|the current) (?:one|event) out")


class Masked:
    """Hide quoted strings and parenthesised text so we can split safely."""

    def __init__(self, text):
        self.quotes, self.parens = [], []

        def q(m):
            self.quotes.append(m.group(1))
            return f" qq{len(self.quotes) - 1}qq "

        def p(m):
            self.parens.append(m.group(1))
            return f" pp{len(self.parens) - 1}pp "

        t = re.sub(r'"([^"]*)"', q, text)
        t = re.sub(r"\(([^()]*)\)", p, t)
        t = t.lower()
        # protect "or more / or less / or null" so they don't look like OR-joins
        t = re.sub(r"\bor more\b", "or_more", t)
        t = re.sub(r"\bor less\b", "or_less", t)
        t = re.sub(r"\bmissing or null\b", "missing_or_null", t)
        t = re.sub(r"\bnull or missing\b", "missing_or_null", t)
        t = re.sub(r"\s+", " ", t).strip()
        t = re.sub(r"(empty list of (?:values|conditions))\s*,\s*(which is (?:never|always) true)", r"\1 \2", t)
        t = re.sub(r"(contains? any of (?:these|the following)),\s*(ignoring case)", r"\1 \2", t)
        t = re.sub(r",\s*(including this one|this one included|including the current one|" + EXCL + r")", r" \1", t)
        self.lists = []
        V = r"(?:qq\d+qq|-?\d+|true|false|null)"

        def lst(m):
            self.lists.append(m.group(2))
            return f"{m.group(1)} ll{len(self.lists) - 1}ll"
        t = re.sub(r"(\b(?:one|none) of(?: these| the following)?(?: [a-z][a-z ]{0,20}?)?:|\b(?:one|none) of(?: these| the following)?:?|contains? any of (?:these|the following),? (?:ignoring case)?:?)\s*(" + V + r"(?:\s*(?:,\s*(?:and|or)\s+|,\s*|\s+(?:and|or)\s+)" + V + r")*)", lst, t)
        self.text = t

    def expand_parens(self, s):
        return re.sub(r"pp(\d+)pp", lambda m: "(" + self.parens[int(m.group(1))].lower() + ")", s)


# ---------------------------------------------------------------- outcome
def parse_outcome(t):
    m = re.search(r"\b(approve|hold|decline)\b", t)
    if not m:
        return None
    decision = m.group(1).upper()
    reason = None
    for pat, code in REASONS:
        if re.search(pat, t):
            if reason is not None:
                return None
            reason = code
    if reason is None:
        return None
    freeze = bool(re.search(r"\bfreez(e|es|ing)\b", t))
    stop_true = re.search(r"(don't|do not|doesn't|does not|no need to|never|not) (check|evaluate|look at) any (further|more|other|later) rules?", t)
    stop_false = re.search(r"keep (on )?checking the rest", t)
    if bool(stop_true) == bool(stop_false):
        return None
    return {"decision": decision, "reason": reason, "freeze": freeze and decision == "DECLINE"}, bool(stop_true)


OUTCOME_STRIP = [
    r",?\s*(and\s+)?(then\s+)?(approve|hold|decline)\s+(it|this|the payment|the event)?(\s+for (the )?analysts?( to (review|look at it|check))?)?",
    r",?\s*(as an?|as)\s+(account takeover|mule activity|social engineering scam|card testing|dormant reactivation)",
    r",?\s*with no fraud reason",
    r",?\s*(and\s+)?(also\s+)?freeze the account",
    r",?\s*(and\s+)?(then\s+)?(once (that|this|it) matches,?\s*)?(don't|do not|no need to|doesn't|does not) (check|evaluate|look at) any (further|more|other|later) rules?",
    r",?\s*(and\s+)?(then\s+)?keep (on )?checking the rest",
    r"once (that|this|it) (matches|happens|is true),?",
    r"in that case,?",
]
EDGE = r"(if|when|whenever|where|then|and|so|,|\.|;|:|\s)+"


def condition_text(t):
    for pat in OUTCOME_STRIP:
        t = re.sub(pat, " ", t)
    t = re.sub(r"\s+", " ", t)
    t = re.sub(r"\s+([,.;:])", r"\1", t)
    # drop leading/trailing glue
    t = re.sub(r"^" + EDGE, "", t)
    t = re.sub(r"(\s|,|\.|;|\band\b|\bthen\b)+$", "", t)
    return t.strip()


# ---------------------------------------------------------------- values
WORD_ENUMS = {
    "event.rail": {"npsb": "NPSB", "beftn": "BEFTN", "rtgs": "RTGS", "internal": "INTERNAL"},
    "event.customer.segment": {
        "students?": "STUDENT", "salaried": "SALARIED", "business(es)?": "BUSINESS", "elderly": "ELDERLY",
        "expat famil(y|ies)": "EXPAT_FAMILY", "expat-famil(y|ies)": "EXPAT_FAMILY", "general": "GENERAL"},
    "event.entry_mode": {"online": "ONLINE", "point of sale": "POS", "pos": "POS", "in person": "POS", "in-person": "POS"},
    "event.type": {
        "transfers?": "TRANSFER", "mfs cash-?outs?": "MFS_CASHOUT", "card payments?": "CARD_TXN",
        "bill payments?": "BILL_PAY", "salary credits?": "SALARY_CREDIT", "incoming remittances?": "REMITTANCE_IN"},
}
AGE = {r"18 ?(-|to) ?25": "18-25", r"26 ?(-|to) ?35": "26-35", r"36 ?(-|to) ?45": "36-45",
       r"46 ?(-|to) ?59": "46-59", r"60 or_more|60\+|60 and (over|above|older)|60 or older": "60+"}


def parse_value(s, mk):
    s = s.strip().strip(",.;: ")
    s = re.sub(r"\s+(taka|minutes?|days?|times?|percent|hours?)$", "", s)
    m = re.fullmatch(r"(the string )?qq(\d+)qq", s)
    if m:
        return True, mk.quotes[int(m.group(2))]
    m = re.fullmatch(r"(the number )?(-?\d+)", s)
    if m:
        return True, int(m.group(2))
    if s in ("true", "false"):
        return True, s == "true"
    if s == "null":
        return True, None
    return False, None


def parse_list(s, mk):
    s = re.sub(r"ll(\d+)ll", lambda m: mk.lists[int(m.group(1))], s)
    s = s.strip().strip(".:; ")
    s = re.sub(r"^(these|the following|this)\s*:?\s*", "", s)
    if re.search(r"empty list", s):
        return []
    if not s:
        return None
    parts = re.split(r",\s*(?:and|or)\s+|,\s*|\s+(?:and|or)\s+", s)
    out = []
    for p in parts:
        p = p.strip()
        if not p:
            continue
        ok, v = parse_value(p, mk)
        if not ok:
            return None
        out.append(v)
    return out


# ---------------------------------------------------------------- facts
def kinds_of(s):
    if re.search(r"outgoing payments?", s) or all(re.search(p, s) for p in (r"transfer", r"cash-?out", r"card", r"bill")):
        return {"TRANSFER", "MFS_CASHOUT", "CARD_TXN", "BILL_PAY"}
    k = set()
    if re.search(r"cash-?outs?|cashouts?", s):
        k.add("MFS_CASHOUT")
    if re.search(r"card (payments?|transactions?|charges?|purchases?|uses?)|payments? (with|on|using) (the|this|that|their) card|times the card|charges? on", s):
        k.add("CARD_TXN")
    if re.search(r"\btransfers?\b|\bsent money\b", s):
        k.add("TRANSFER")
    if re.search(r"bill payments?|\bbills?\b", s):
        k.add("BILL_PAY")
    if re.search(r"log ?ins?\b|logged in|log in|sign(ed)? ?ins?", s):
        k.add("LOGIN")
    if re.search(r"\bsim\b", s):
        k.add("SIM_SWAP")
    if re.search(r"device changes?|changed (their |the )?device|moved .*(new|another) (device|phone)|switched (to a new )?device", s):
        k.add("DEVICE_CHANGE")
    if re.search(r"password (was |were |got )?resets?|reset (of )?(their |the )?password|password reset", s):
        k.add("PASSWORD_RESET")
    return k


def feature_signature(s):
    sig = {}
    # filters first (and remove their numbers so they don't look like comparisons)
    flt = None
    if "smallamt" in s:
        flt = "small100"
    elif "bigamt" in s:
        flt = "big10000"
    elif re.search(r"\b(of|worth|for|each|amounting to|with an amount of)\s+(at least\s+)?10000\s*(taka\s*)?(or_more)?", s):
        flt = "big10000"
        s = re.sub(r"\b(of|worth|for|each|amounting to|with an amount of)\s+(at least\s+)?10000\s*(taka\s*)?(or_more)?", " ", s)
    elif re.search(r"\b(of|worth|for|each|amounting to|with an amount of)\s+(no more than\s+|at most\s+)?100\s*(taka\s*)?(or_less)?", s):
        flt = "small100"
        s = re.sub(r"\b(of|worth|for|each|amounting to|with an amount of)\s+(no more than\s+|at most\s+)?100\s*(taka\s*)?(or_less)?", " ", s)
    elif re.search(r"\bfail", s):
        flt = "failed"
    elif re.search(r"\bsuccess|\bsucceed|successful", s) and re.search(r"log", s):
        flt = "succeeded"
    sig["filter"] = flt
    sig["kinds"] = kinds_of(s)
    # measure
    if re.search(r"\b(different|distinct|unique)\b", s):
        m = "distinct"
    elif re.search(r"\b(largest|biggest|highest|maximum|max|single largest)\b", s):
        m = "max"
    elif re.search(r"\b(total|sum|combined|altogether|added together|add up|adds up|in total)\b", s):
        m = "sum"
    elif re.search(r"\b(memo|note|method|new device)\b", s) and re.search(r"\b(latest|last|most recent|previous)\b", s) \
            and not re.search(r"minutes", s):
        m = "last"
    elif re.search(r"\bago\b|minutes since|minutes (that )?(have |has )?(passed|gone by|elapsed)|since (the|their|its|that) (latest|last|most recent)|how long", s):
        m = "since"
    elif re.search(r"number of|how many|\btimes\b|\bcount\b|\b(made|sent|had|has|have|did)\b.*\d+|\d+ or_more|at least \d+|more than \d+", s):
        m = "count"
    else:
        m = None
    sig["measure"] = m
    w = re.search(r"(?:in|within|during|over|for)?\s*the (?:last |past |previous )?(\d+) minutes?(?: before| prior| leading up| up to|$)", s)
    if not w:
        w = re.search(r"\b(?:last|past|previous) (\d+) minutes?", s)
    if m is None and w and sig["kinds"]:
        m = "count"          # "3 or more card payments ... in the 10 minutes before"
        sig["measure"] = m
    sig["window"] = int(w.group(1)) if w and m not in ("since", "last") else None
    sig["excl"] = bool(re.search(EXCL, s))
    sig["inc"] = not sig["excl"] and bool(re.search(r"including (this|the current)|(this|the current) (one|event|payment|transfer|cash-?out|transaction)( also)? (counts|included|counted)|counting this|as well as this|this one included|plus this one|with this one", s))
    # distinct field
    field = None
    if m == "distinct":
        if re.search(r"different (mfs )?agents?", s):
            field = "agent_id"
        elif re.search(r"different (customers?|people|persons?|users?)", s):
            field = "customer.id"
        elif re.search(r"different devices?|different phones?", s):
            field = "device_id"
        elif re.search(r"different (sending |source )?(accounts?|senders?|payers?)", s):
            field = "account_id"
        s = re.sub(r"different [a-z ]+?(accounts?|senders?|payers?|agents?|customers?|people|devices?|phones?)", " ", s)
    elif m == "last":
        field = "memo" if re.search(r"memo|note", s) else "method" if "method" in s else "new_device_id" if "new device" in s else None
    sig["field"] = field
    # key
    key = None
    if re.search(r"(same|this|that|the) card\b|card's", s) and "CARD_TXN" in sig["kinds"] and sig["kinds"] == {"CARD_TXN"}:
        key = "card"
    elif re.search(r"(same|this|that|the) (device|phone)\b", s):
        key = "device"
    elif re.search(r"(same|this|that|the) (payee|recipient|beneficiary|receiving account)|to (this|that|the same) (payee|account|recipient)|this payee", s):
        key = "payee"
    elif re.search(r"(same|this|that|the) account|account has|account's|from (this|the) account|this account", s):
        key = "account"
    elif re.search(r"\b(customer|they|their|them|user)\b", s):
        key = "customer"
    sig["key"] = key
    return sig


def match_feature(sig):
    m, kinds = sig["measure"], sig["kinds"]
    if not m or not kinds:
        return None
    cands = [n for n, f in FEATURES.items() if f["measure"] == m and set(f["types"]) == kinds]
    if not cands:
        return None
    if m not in ("since", "last"):
        if sig["window"] is None:
            return None
        wc = [n for n in cands if FEATURES[n]["window"] == sig["window"]]
        if not wc:
            # window the table doesn't have -> the fact is undefined (missing)
            return UNDEFINED
        cands = wc
    if len(cands) > 1:
        fc = [n for n in cands if FEATURES[n]["filter"] == sig["filter"]]
        cands = fc or cands
    if len(cands) > 1 and sig["field"]:
        fc = [n for n in cands if FEATURES[n]["field"] == sig["field"]]
        cands = fc or cands
    if len(cands) > 1 and sig["key"]:
        kc = [n for n in cands if FEATURES[n]["key"] == sig["key"]]
        cands = kc or cands
    if len(cands) > 1:
        ic = [n for n in cands if FEATURES[n]["inc"] == sig["inc"]]
        cands = ic or cands
    if len(cands) != 1:
        return None
    n = cands[0]
    f = FEATURES[n]
    # sanity: a stated filter must fit
    if sig["filter"] and f["filter"] != sig["filter"] and not (sig["filter"] == "failed" and f["filter"] is None):
        return None
    # the text explicitly leaves the current event out, but the only feature that fits
    # counts it: no keyword of the table fits -> the fact is undefined (missing), §1.6 item 5
    if sig.get("excl") and f["inc"]:
        return UNDEFINED
    return n


def simple_fact(s):
    """Facts of the current event / built-ins (no history)."""
    if re.search(r"percent|per ?cent|%", s) and re.search(r"monthly", s):
        return "txn.amount_pct_of_monthly_avg"
    if re.search(r"average monthly|monthly average|usual monthly", s):
        return "event.customer.avg_monthly_out"
    if re.search(r"confirmed", s) and re.search(r"fraud", s):
        return "counterparty.confirmed_fraud"
    if re.search(r"first paid|first sent|first payment to", s) and re.search(r"days", s):
        return "counterparty.first_seen_days"
    if re.search(r"first paid|first sent|first payment to", s) and re.search(r"\bdate\b", s):
        return "event.counterparty.first_seen"
    if re.search(r"never (paid|sent)|new payee|payee is new|is a new payee|paid before|first time|not paid before|hasn't paid|has not paid", s) \
            and not re.search(r"\b(total|sum|number of|largest|how many|\d+ minutes)\b", s):
        return "counterparty.is_new"
    if re.search(r"beneficiar|(added|saved) (this|that|the) (payee|account)", s) and re.search(r"minutes", s):
        return "counterparty.mins_since_beneficiary_add"
    if re.search(r"\bbalance\b", s):
        return "account.balance"
    if re.search(r"\bhour\b", s):
        return "txn.hour"
    if re.search(r"\bhome\b", s):
        if re.search(r"qq\d+qq", s):
            return "event.customer.home_geo"
        return "txn.geo_is_home"
    if re.search(r"account (was |has been |is )?(opened|open)|account age|account's age|age of the account|days old", s):
        return "event.customer.account_age_days"
    if re.search(r"last active|inactive|last activity|since .* last (active|used)|(hasn't|has not|haven't|have not|wasn't|was not) been active", s):
        return "event.customer.last_active_days"
    if re.search(r"\bmemo\b|\bnote\b", s):
        return "event.memo"
    if re.search(r"merchant", s):
        if re.search(r"country", s):
            return "event.merchant.country"
        if re.search(r"sells|category|kind|type", s):
            return "event.merchant.category"
        return "event.merchant.id"
    if re.search(r"remittance|sent from abroad|source country|country .* from|from abroad", s):
        return "event.source_country"
    if re.search(r"entry mode|\bonline\b|point of sale|in person|in-person|\bpos\b", s):
        return "event.entry_mode"
    if re.search(r"\bbill", s) and re.search(r"category|kind|type|for", s):
        return "event.biller_category"
    if re.search(r"salary", s) and re.search(r"paid|source|employer|from", s):
        return "event.source"
    if re.search(r"\brail\b|sent (by|over|via|through|on)|\b(npsb|beftn|rtgs)\b", s):
        return "event.rail"
    if re.search(r"segment|\b(students?|salaried|elderly|expat famil|business customers?|general customers?)\b", s):
        return "event.customer.segment"
    if re.search(r"\baged?\b|age band", s):
        return "event.customer.age_band"
    if re.search(r"\bagent\b", s):
        return "event.agent_id"
    if re.search(r"payee's bank|payee bank|receiving bank|bank of the payee|payee is at|payee banks", s):
        return "event.counterparty.bank"
    if re.search(r"payee's name|name of the payee|payee is named|payee name", s):
        return "event.counterparty.name"
    if re.search(r"payee's account|payee account", s):
        return "event.counterparty.account_id"
    if re.search(r"\bcard\b", s):
        return "event.card_id"
    if re.search(r"\bdevice\b|\bphone\b", s):
        return "event.device_id"
    if re.search(r"customer('s)? id|customer identifier", s):
        return "event.customer.id"
    if re.search(r"\bamount\b", s):
        return "event.amount"
    if re.search(r"\b(city|district|place|location|geo|made from|made in|where)\b", s):
        return "event.geo"
    if re.search(r"(it'?s|it is|this is|the event is|event type|kind of event) (an? )?", s):
        return "event.type"
    return None


ENUM_SETS = {
    "event.rail": {"NPSB", "BEFTN", "RTGS", "INTERNAL"},
    "event.customer.segment": {"STUDENT", "SALARIED", "BUSINESS", "ELDERLY", "EXPAT_FAMILY", "GENERAL"},
    "event.customer.age_band": {"18-25", "26-35", "36-45", "46-59", "60+"},
    "event.entry_mode": {"ONLINE", "POS"},
}


def enum_fact_of(vals):
    """A list of published enum values names its own field (only when no phrase did)."""
    if not vals or not all(isinstance(v, str) for v in vals):
        return None
    hits = [f for f, vs in ENUM_SETS.items() if set(vals) <= vs]
    return hits[0] if len(hits) == 1 else None


def enum_value(fact, s):
    if fact == "event.customer.age_band":
        for pat, v in AGE.items():
            if re.search(pat, s):
                return v
        return None
    for pat, v in WORD_ENUMS.get(fact, {}).items():
        if re.search(r"\b" + pat + r"\b", s):
            return v
    return None


# ---------------------------------------------------------------- leaves
CMP = [
    (r"\bno more than (?:the number )?(-?\d+)", "lte"), (r"\bat most (?:the number )?(-?\d+)", "lte"),
    (r"\bat least (?:the number )?(-?\d+)", "gte"),
    (r"\bmore than (?:the number )?(-?\d+)", "gt"), (r"\bless than (?:the number )?(-?\d+)", "lt"), (r"\bfewer than (?:the number )?(-?\d+)", "lt"),
    (r"(-?\d+)(?:\s+[a-z\-']+){0,3}?\s+or_more", "gte"),
    (r"(-?\d+)(?:\s+[a-z\-']+){0,3}?\s+or_less", "lte"),
]


PERMISSIVE = [False]


def finish(fact, op, value):
    if fact is None:
        if PERMISSIVE[0]:
            return {"fact": UNDEFINED, "op": op, "value": value}
        return None
    if fact != UNDEFINED and fact not in KNOWN_FACTS:
        return None
    return {"fact": fact, "op": op, "value": value}


NEW_DEVICE = re.compile(r"(?:device|phone)\b.*\b(?:changed|moved|switched|swapped) (?:over )?to\b|\bnew (?:device|phone)\b|(?:device|phone) (?:they|the customer) (?:\w+ )?(?:changed|moved|switched) to")


def identify_fact(s, mk):
    exp = mk.expand_parens(s)
    if NEW_DEVICE.search(exp) and re.search(r"\b(latest|last|most recent(ly)?|recently|previous)\b", exp) \
            and not re.search(r"\bminutes?\b|\bago\b", exp):
        return "f.new_device"
    sig = feature_signature(exp)
    if sig["measure"] and sig["kinds"] and (sig["window"] or sig["measure"] in ("since", "last")):
        f = match_feature(sig)
        if f:
            return f
        if sig["measure"] in ("since",) and sig["kinds"]:
            return None
    if sig["measure"] in ("count", "sum", "max", "distinct") and sig["window"] and sig["kinds"]:
        return match_feature(sig)
    return simple_fact(exp)


def parse_leaf(s, mk):
    s = s.strip().strip(",.;: ")
    if "," in s or ";" in s:
        # a comma inside one condition is fine ("the amount, in percent of ..., is 60"),
        # but if any comma part is a complete condition on its own, this is a list, not a leaf
        parts = [x for x in re.split(r"[,;]", s) if x.strip()]
        if any(_leaf(x, mk) for x in parts):
            return None
        s = re.sub(r"\s*[,;]\s*", " ", s)
    return _leaf(s, mk)


def _leaf(s, mk):
    s = s.strip().strip(",.;: ")
    s = re.sub(r"^(on top of (both of )?(that|those|these|this)|also|in addition|additionally|and|plus|as well as)\s*,?\s*", "", s)
    if not s:
        return None
    s = re.sub(r"\b(of|worth|for|each|amounting to|with an amount of)\s+(no more than\s+|at most\s+)?100\s*(taka\s*)?(or_less\b)?", " smallamt ", s)
    s = re.sub(r"\b(of|worth|for|each|amounting to|with an amount of)\s+(at least\s+)?10000\s*(taka\s*)?(or_more\b)?", " bigamt ", s)
    # is_missing
    m = re.search(r"\b(is|are|was) missing_or_null\b", s)
    if m:
        return finish(identify_fact(s[:m.start()], mk), "is_missing", None)
    # contains_any
    m = re.search(r"\bcontains? any of (?:these|the following|an empty list[^,]*)?,?\s*(?:ignoring case)?\s*:?\s*(.*)$", s)
    if m:
        vals = [] if "empty list" in s[m.start():] else parse_list(m.group(1), mk)
        if vals is None:
            return None
        return finish(identify_fact(s[:m.start()], mk), "contains_any", vals)
    # in / not_in
    # "is one of these: ...", "is sent by one of these rails: ...", "is none of the following:"
    m = re.search(r"\b(?:is|are|was)((?: [a-z']+){0,3}?) (one|none) of(?: these| the following)?((?: [a-z][a-z-]*){1,3}(?=\s*:))?\s*:?\s*(.*)$", s)
    if m:
        op = "in" if m.group(2) == "one" else "not_in"
        rest = m.group(4)
        fact = identify_fact(s[:m.start()] + " " + m.group(1) + " " + (m.group(3) or ""), mk)
        if fact is None:
            fact = identify_fact(s[:m.start()], mk)
        if "empty list" in rest:
            return finish(fact, op, [])
        vals = parse_list(rest, mk)
        if vals is None:
            # list of plain enum words
            words = [w.strip() for w in re.split(r",\s*(?:and|or)\s+|,\s*|\s+(?:and|or)\s+", rest) if w.strip()]
            fact = fact or simple_fact(" ".join(words))
            vals = [enum_value(fact, w) for w in words]
            if any(v is None for v in vals):
                return None
        if fact is None:
            fact = enum_fact_of(vals)
        return finish(fact, op, vals)
    # neq
    m = re.search(r"\b(?:is|was) (?:not equal to|something other than|anything other than|different from)\s+(.*)$", s)
    if m:
        fact = identify_fact(s[:m.start()], mk)
        ok, v = parse_value(m.group(1), mk)
        if not ok:
            v = enum_value(fact, m.group(1))
            if v is None:
                return None
        return finish(fact, "neq", v)
    # numeric comparisons
    if not re.search(r"\baged\b|\bage band\b", s):
        for pat, op in CMP:
            m = re.search(pat, s)
            if m:
                val = int(m.group(1))
                rest = (s[:m.start()] + " " + s[m.end():]).strip()
                # keep the matched span (minus the number) for kind/measure cues
                span_words = re.sub(r"-?\d+|or_more|or_less|at least|no more than|more than|less than|at most|fewer than", " ", m.group(0))
                fact = identify_fact(rest + " " + span_words + (" " + "count" if re.search(r"\btimes\b", m.group(0)) else ""), mk)
                return finish(fact, op, val)
    # explicit equality: "... is X" / "equals X" / "is equal to X"
    m = re.search(r"\b(?:is equal to|equals|is|was|are|sells)((?: (?:for|in|from|of|under) (?:the |a )?(?:category|kind|type|class)(?: of)?)?)\s+((?:the (?:number|string) )?(?:qq\d+qq|-?\d+|true|false|null))\s*$", s)
    if m:
        ok, v = parse_value(m.group(2), mk)
        if ok:
            fact = identify_fact(s[:m.start()] + m.group(1), mk) if m.group(1) else identify_fact(s[:m.start()], mk)
            if fact == "txn.geo_is_home" and isinstance(v, str):
                fact = "event.customer.home_geo"
            if re.search(r"\bsells\b", m.group(0)):
                fact = "event.merchant.category"
            return finish(fact, "eq", v)
    # enum words in plain language
    exp = mk.expand_parens(s)
    fact = simple_fact(exp)
    if fact in WORD_ENUMS or fact == "event.customer.age_band":
        v = enum_value(fact, exp)
        if v is not None:
            return finish(fact, "eq", v)
    # implicit booleans
    if fact in ("counterparty.is_new", "counterparty.confirmed_fraud", "txn.geo_is_home"):
        neg = bool(re.search(r"\b(not|isn't|wasn't|has paid before|have paid before|paid before)\b", exp)) and not re.search(r"never", exp)
        if fact == "counterparty.is_new":
            neg = bool(re.search(r"\b(has|have|had) (already )?paid (this payee |them |this account )?before\b", exp)) and not re.search(r"never|not", exp)
        return finish(fact, "eq", not neg)
    return None


# ---------------------------------------------------------------- structure
def split_top(s, sep_regex):
    return [p for p in re.split(sep_regex, s)]


def parse_items(items, mk, kind):
    out = []
    for it in items:
        c = parse_cond(it, mk)
        if c is None:
            return None
        out.append(c)
    return {kind: out}


def list_items(rest):
    rest = rest.strip()
    parts = re.split(r",\s*(?:and|or)\s+|;\s*(?:and|or)?\s*|,\s+", rest)
    return [p for p in (x.strip() for x in parts) if p]


def split_parse(rest, mk, allow_whole=True):
    """Split a list into items so that EVERY item parses; prefer more items.
    A comma inside one condition then can't silently create two conditions
    unless both halves are themselves complete conditions."""
    strong = _split_dp(re.split(r"(,\s*(?:and|or)\s+|;\s*(?:and|or)?\s*)", rest.strip()), mk, allow_whole)
    if strong and len(strong) > 1:
        return strong
    weak = _split_dp(re.split(r"(,\s*(?:and|or)\s+|;\s*(?:and|or)?\s*|,\s+)", rest.strip()), mk, allow_whole)
    return weak or strong


def _split_dp(toks, mk, allow_whole):
    pieces, seps = toks[0::2], toks[1::2]
    n = len(pieces)
    best = {0: []}
    for i in range(1, n + 1):
        for j in range(i - 1, -1, -1):
            if j not in best or (not allow_whole and j == 0 and i == n):
                continue
            text = pieces[j]
            for k in range(j, i - 1):
                text += seps[k] + pieces[k + 1]
            c = parse_cond(text, mk)
            if c is not None:
                cand = best[j] + [c]
                if i not in best or len(cand) > len(best[i]):
                    best[i] = cand
    return best.get(n)


def parse_cond(s, mk):
    s = s.strip().strip(",.;: ")
    s = re.sub(r"^(on top of (both of )?(that|those|these|this)|also|in addition|additionally|and|plus)\s*,?\s*", "", s).strip()
    if not s:
        return None
    if re.match(r"^(all|any( one)?) of an empty list", s):
        return {"all": []} if s.startswith("all") else {"any": []}
    m = re.match(r"^(?:all of these(?: conditions)?(?: are (?:met|true))?|all (?:the )?(?:\w+ )?(?:things|conditions) (?:below |are )?(?:met|true)?|(?:two|three|four|five|six|\d+) things(?: come together| are (?:all )?true| hold| happen(?: together)?| at once)?|each of these)\s*:\s*(.*)$", s)
    if m:
        items = split_parse(m.group(1), mk)
        return {"all": items} if items else None
    m = re.match(r"^(?:any one of these|any of these|at least one of these|one of these(?: things)?|any one of (?:the )?(?:following|\w+ things))(?: is true| holds| happens)?\s*:\s*(.*)$", s)
    if m:
        items = split_parse(m.group(1), mk)
        return {"any": items} if items else None
    m = re.match(r"^it(?: is|'s) not the case that\s+(.*)$", s)
    if m:
        inner = parse_cond(m.group(1), mk)
        return {"not": inner} if inner else None
    if s.startswith("both "):
        rest = s[5:]
        for mm in re.finditer(r",?\s+and\s+", rest):
            a, b = rest[:mm.start()], rest[mm.end():]
            ca, cb = parse_cond(a, mk), parse_cond(b, mk)
            if ca and cb:
                return {"all": [ca, cb]}
    if s.startswith("either "):
        rest = s[7:]
        for mm in re.finditer(r",?\s+or\s+", rest):
            a, b = rest[:mm.start()], rest[mm.end():]
            ca, cb = parse_cond(a, mk), parse_cond(b, mk)
            if ca and cb:
                return {"any": [ca, cb]}
    # top-level comma list, joined by "and" or "or"
    if re.search(r"[,;]\s*(and|or)\s+", s):
        joiner = re.findall(r"[,;]\s*(and|or)\s+", s)
        kind = "any" if all(j == "or" for j in joiner) else "all"
        items = split_parse(s, mk, allow_whole=False)
        if items and len(items) > 1:
            return {kind: items}
    # binary "A and B" / "A or B" (only if both halves parse), else one leaf
    for sep, kind in ((r"\s+and\s+", "all"), (r"\s+or\s+", "any")):
        for mm in re.finditer(sep, s):
            a, b = s[:mm.start()], s[mm.end():]
            ca, cb = parse_cond(a, mk), parse_cond(b, mk)
            if ca and cb:
                return {kind: [ca, cb]}
    return parse_leaf(s, mk)


def parse_rule(text):
    try:
        mk = Masked(normalize(text))
        out = parse_outcome(mk.text)
        if not out:
            return None
        then, stop = out
        ctext = condition_text(mk.text)
        cond = parse_cond(ctext, mk)
        if not cond:
            # last resort: a subject the keyword table doesn't define is a missing fact (§1.6 item 5)
            PERMISSIVE[0] = True
            try:
                cond = parse_cond(ctext, mk)
            finally:
                PERMISSIVE[0] = False
        if not cond:
            return None
        return {"when": cond, "then": then, "stop": stop}
    except Exception:
        return None
