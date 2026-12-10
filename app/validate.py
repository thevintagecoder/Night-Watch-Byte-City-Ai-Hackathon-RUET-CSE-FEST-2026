"""Step 1: validate one incoming event. Never touches state (except reading
the session's account list for UNKNOWN_ACCOUNT)."""
import re
from datetime import datetime

TS_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+06:00$")

MONEY_IN = {"SALARY_CREDIT", "REMITTANCE_IN"}
MONEY_OUT = {"TRANSFER", "MFS_CASHOUT", "CARD_TXN", "BILL_PAY"}
MONEY = MONEY_IN | MONEY_OUT

SEGMENTS = {"STUDENT", "SALARIED", "BUSINESS", "ELDERLY", "EXPAT_FAMILY", "GENERAL"}
AGE_BANDS = {"18-25", "26-35", "36-45", "46-59", "60+"}
RAILS = {"NPSB", "BEFTN", "RTGS", "INTERNAL"}
ENTRY_MODES = {"ONLINE", "POS"}
VERDICTS = {"FRAUD", "LEGIT"}

# field spec: name -> kind.  kinds: str, int, posint, bool, ts, enum:<set>, obj:<spec>, date_or_null, any
CUSTOMER = {
    "id": "str", "segment": ("enum", SEGMENTS), "age_band": ("enum", AGE_BANDS),
    "account_age_days": "nnint", "last_active_days": "nnint",
    "avg_monthly_out": "nnint", "home_geo": "str",
}
COUNTERPARTY = {"account_id": "str", "bank": "str", "name": "str", "first_seen": "date_or_null"}
BENEFICIARY = {"account_id": "str", "bank": "str", "name": "str"}
MERCHANT = {"id": "str", "category": "str", "country": "str"}
ACCOUNT_ENTRY = {"account_id": "str", "customer_id": "str", "balance": "nnint"}
CONFIG = {
    "night_start": "ts", "night_end": "ts", "hold_capacity_per_hour": "nnint",
    "gap_timeout_ms": "nnint", "accounts": ("list", ACCOUNT_ENTRY), "rules": "obj_any",
}

TYPES = {
    "ANALYST_VERDICT": {"ref_seq": "posint", "verdict": ("enum", VERDICTS)},
    "BENEFICIARY_ADD": {"customer": ("obj", CUSTOMER), "beneficiary": ("obj", BENEFICIARY)},
    "BILL_PAY": {"customer": ("obj", CUSTOMER), "account_id": "str", "amount": "posint", "biller_category": "str"},
    "CARD_TXN": {"customer": ("obj", CUSTOMER), "account_id": "str", "amount": "posint", "card_id": "str",
                 "merchant": ("obj", MERCHANT), "entry_mode": ("enum", ENTRY_MODES)},
    "DEVICE_CHANGE": {"customer": ("obj", CUSTOMER), "old_device_id": "str", "new_device_id": "str"},
    "LOGIN": {"customer": ("obj", CUSTOMER), "device_id": "str", "geo": "str", "success": "bool"},
    "MFS_CASHOUT": {"customer": ("obj", CUSTOMER), "account_id": "str", "amount": "posint", "agent_id": "str",
                    "geo": "str", "memo": "opt_str"},
    "PASSWORD_RESET": {"customer": ("obj", CUSTOMER), "device_id": "str", "method": "str"},
    "REMITTANCE_IN": {"customer": ("obj", CUSTOMER), "account_id": "str", "amount": "posint", "source_country": "str"},
    "RULES_UPDATE": {"rules": "obj_any"},
    "SALARY_CREDIT": {"customer": ("obj", CUSTOMER), "account_id": "str", "amount": "posint", "source": "str"},
    "SESSION_END": {},
    "SESSION_START": {"config": ("obj", CONFIG)},
    "SIM_SWAP": {"customer": ("obj", CUSTOMER)},
    "TRANSFER": {"customer": ("obj", CUSTOMER), "account_id": "str", "amount": "posint", "rail": ("enum", RAILS),
                 "device_id": "str", "geo": "str", "counterparty": ("obj", COUNTERPARTY), "memo": "opt_str"},
}

ENVELOPE = {"session_id": "str", "seq": "posint", "type": "str", "ts": "ts", "received_at": "ts"}


class Invalid(Exception):
    def __init__(self, status, code):
        self.status, self.code = status, code


def is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def valid_ts(v):
    if not isinstance(v, str) or not TS_RE.match(v):
        return False
    try:
        datetime.fromisoformat(v)
        return True
    except ValueError:
        return False


def _missing_pass(obj, spec):
    """First pass: report MISSING_FIELD anywhere (absent or null)."""
    for name, kind in spec.items():
        optional = kind in ("opt_str", "date_or_null")
        if name not in obj:
            if kind == "opt_str":
                continue
            raise Invalid(400, "MISSING_FIELD")
        v = obj[name]
        if v is None:
            if optional:
                continue
            raise Invalid(400, "MISSING_FIELD")
        if isinstance(kind, tuple) and kind[0] == "obj" and isinstance(v, dict):
            _missing_pass(v, kind[1])
        if isinstance(kind, tuple) and kind[0] == "list" and isinstance(v, list):
            for item in v:
                if isinstance(item, dict):
                    _missing_pass(item, kind[1])


def _check(v, kind):
    if kind == "str":
        return isinstance(v, str)
    if kind == "opt_str":
        return v is None or isinstance(v, str)
    if kind == "posint":
        return is_int(v) and v > 0
    if kind == "nnint":
        return is_int(v) and v >= 0
    if kind == "bool":
        return isinstance(v, bool)
    if kind == "ts":
        return valid_ts(v)
    if kind == "obj_any":
        return isinstance(v, dict)
    if kind == "date_or_null":
        if v is None:
            return True
        if not isinstance(v, str) or not re.match(r"^\d{4}-\d{2}-\d{2}$", v):
            return False
        try:
            datetime.strptime(v, "%Y-%m-%d")
            return True
        except ValueError:
            return False
    if isinstance(kind, tuple):
        if kind[0] == "enum":
            return isinstance(v, str) and v in kind[1]
        if kind[0] == "obj":
            return isinstance(v, dict) and _type_pass(v, kind[1])
        if kind[0] == "list":
            return isinstance(v, list) and all(isinstance(i, dict) and _type_pass(i, kind[1]) for i in v)
    return True


def _type_pass(obj, spec):
    for name, kind in spec.items():
        if name in obj and not _check(obj[name], kind):
            return False
    return True


def validate(ev, sessions):
    """Raise Invalid or return None. `sessions` maps session_id -> Session."""
    if not isinstance(ev, dict):
        raise Invalid(400, "MALFORMED_JSON")
    # envelope presence
    for f in ENVELOPE:
        if ev.get(f) is None:
            raise Invalid(400, "MISSING_FIELD")
    if not isinstance(ev["type"], str):
        raise Invalid(400, "INVALID_FIELD")
    if ev["type"] not in TYPES:
        raise Invalid(400, "UNKNOWN_TYPE")
    spec = TYPES[ev["type"]]
    _missing_pass(ev, spec)
    for f, kind in ENVELOPE.items():
        if not _check(ev[f], kind):
            raise Invalid(400, "INVALID_FIELD")
    if not _type_pass(ev, spec):
        raise Invalid(400, "INVALID_FIELD")
    if ev["type"] != "SESSION_START":
        sess = sessions.get(ev["session_id"])
        if sess is None:
            raise Invalid(400, "UNKNOWN_SESSION")
        if ev["type"] in MONEY:
            if ev["account_id"] not in sess.ledger.balances:
                raise Invalid(400, "UNKNOWN_ACCOUNT")
            if ev["type"] == "TRANSFER" and ev["rail"] == "INTERNAL":
                if ev["counterparty"]["account_id"] not in sess.ledger.balances:
                    raise Invalid(400, "UNKNOWN_ACCOUNT")
