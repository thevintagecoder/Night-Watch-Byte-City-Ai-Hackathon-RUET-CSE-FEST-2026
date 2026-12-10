"""Built-in facts and f.* features (Rule Language §1.5, §1.6, §2).

Features are computed on demand from the night's history, so a feature that
a new ruleset reads still sees everything that happened earlier tonight."""
from datetime import datetime, date

MISSING = object()   # sentinel: fact is missing

OUT4 = ("TRANSFER", "MFS_CASHOUT", "CARD_TXN", "BILL_PAY")
MONEY_OUT = set(OUT4)

# key name -> how to read it from an event
KEYS = {
    "account": lambda e: e.get("account_id"),
    "customer": lambda e: (e.get("customer") or {}).get("id"),
    "card": lambda e: e.get("card_id"),
    "device": lambda e: e.get("device_id"),
    "payee": lambda e: (e.get("counterparty") or {}).get("account_id"),
}

FILTERS = {
    None: lambda e: True,
    "failed": lambda e: e.get("success") is False,
    "succeeded": lambda e: e.get("success") is True,
    "big10000": lambda e: isinstance(e.get("amount"), int) and e["amount"] >= 10000,
    "small100": lambda e: isinstance(e.get("amount"), int) and e["amount"] <= 100,
    "new_payee": lambda e: (e.get("counterparty") or {}).get("first_seen") is None,
}


def F(measure, types, key, window=None, inc=False, flt=None, field=None):
    return dict(measure=measure, types=tuple(types), key=key, window=window, inc=inc, filter=flt, field=field)


FEATURES = {
    "f.agents_90m": F("distinct", ["MFS_CASHOUT"], "account", 90, True, field="agent_id"),
    "f.bills_20m": F("count", ["BILL_PAY"], "account", 20),
    "f.card_30m": F("count", ["CARD_TXN"], "card", 30),
    "f.card_cnt_5m": F("count", ["CARD_TXN"], "card", 5),
    "f.card_count_10m": F("count", ["CARD_TXN"], "card", 10),
    "f.card_max_120m": F("max", ["CARD_TXN"], "card", 120, True),
    "f.card_max_30m": F("max", ["CARD_TXN"], "card", 30),
    "f.card_txn_15m": F("count", ["CARD_TXN"], "card", 15),
    "f.cash_count_60m": F("count", ["MFS_CASHOUT"], "customer", 60),
    "f.cash_max_45m": F("max", ["MFS_CASHOUT"], "account", 45),
    "f.cashouts_10m": F("count", ["MFS_CASHOUT"], "account", 10),
    "f.cp_senders_30m": F("distinct", ["TRANSFER"], "payee", 30, True, field="account_id"),
    "f.cust_amt_60m": F("sum", ["TRANSFER", "LOGIN"], "customer", 60),
    "f.dev_big_60m": F("count", ["TRANSFER", "MFS_CASHOUT"], "device", 60, flt="big10000"),
    "f.dev_fail_30m": F("count", ["LOGIN"], "device", 30, flt="failed"),
    "f.dev_people_60m": F("distinct", ["LOGIN", "TRANSFER"], "device", 60, field="customer.id"),
    "f.devices_60m": F("distinct", ["LOGIN"], "customer", 60, field="device_id"),
    "f.failed_25m": F("count", ["LOGIN"], "customer", 25, flt="failed"),
    "f.failed_logins_20m": F("count", ["LOGIN"], "customer", 20, flt="failed"),
    "f.failed_logins_30m": F("count", ["LOGIN"], "customer", 30, flt="failed"),
    "f.failed_logins_45m": F("count", ["LOGIN"], "customer", 45, flt="failed"),
    "f.failed_logins_60m": F("count", ["LOGIN"], "customer", 60, flt="failed"),
    "f.last_memo": F("last", ["TRANSFER"], "account", field="memo"),
    "f.last_out_memo": F("last", ["TRANSFER", "MFS_CASHOUT"], "account", field="memo"),
    "f.last_reset_method": F("last", ["PASSWORD_RESET"], "customer", field="method"),
    "f.mins_since_device_change": F("since", ["DEVICE_CHANGE"], "customer"),
    "f.mins_since_fail": F("since", ["LOGIN"], "customer", flt="failed"),
    "f.mins_since_login": F("since", ["LOGIN"], "customer", flt="succeeded"),
    "f.mins_since_out": F("since", OUT4, "account"),
    "f.mins_since_reset": F("since", ["PASSWORD_RESET"], "customer"),
    "f.mins_since_sim_swap": F("since", ["SIM_SWAP"], "customer"),
    "f.new_device": F("last", ["DEVICE_CHANGE"], "customer", field="new_device_id"),
    "f.out_cnt_60m": F("count", OUT4, "account", 60),
    "f.out_new_sum_90m": F("sum", ["TRANSFER"], "account", 90, flt="new_payee"),
    "f.out_sum_30m_inc": F("sum", OUT4, "account", 30, True),
    "f.payers_60m": F("distinct", ["TRANSFER"], "payee", 60, field="account_id"),
    "f.senders_15m": F("distinct", ["TRANSFER"], "payee", 15, True, field="account_id"),
    "f.senders_to_cp_60m": F("distinct", ["TRANSFER"], "payee", 60, True, field="account_id"),
    "f.small_card_10m": F("count", ["CARD_TXN"], "card", 10, flt="small100"),
    "f.tr_max_60m": F("max", ["TRANSFER"], "account", 60),
}
for n in (10, 15, 20, 25, 30):
    FEATURES[f"f.out_count_{n}m"] = F("count", OUT4, "account", n)
for n in (15, 30, 60, 90):
    FEATURES[f"f.out_sum_{n}m"] = F("sum", OUT4, "account", n)

BUILTINS = {
    "account.balance", "txn.hour", "txn.geo_is_home", "txn.amount_pct_of_monthly_avg",
    "counterparty.is_new", "counterparty.first_seen_days", "counterparty.confirmed_fraud",
    "counterparty.mins_since_beneficiary_add",
}

EVENT_FIELDS = {
    "event.type", "event.amount", "event.account_id", "event.customer.id", "event.customer.segment",
    "event.customer.age_band", "event.customer.account_age_days", "event.customer.last_active_days",
    "event.customer.avg_monthly_out", "event.customer.home_geo", "event.geo", "event.device_id",
    "event.rail", "event.memo", "event.counterparty.account_id", "event.counterparty.bank",
    "event.counterparty.name", "event.counterparty.first_seen", "event.agent_id", "event.card_id",
    "event.merchant.id", "event.merchant.category", "event.merchant.country", "event.entry_mode",
    "event.biller_category", "event.source", "event.source_country", "event.success",
    "event.old_device_id", "event.new_device_id", "event.method", "event.beneficiary.account_id",
    "event.beneficiary.bank", "event.beneficiary.name", "event.ref_seq", "event.verdict",
}

KNOWN_FACTS = set(FEATURES) | BUILTINS | EVENT_FIELDS


def ts_of(e):
    return datetime.fromisoformat(e["ts"])


def get_path(obj, path):
    cur = obj
    for p in path.split("."):
        if not isinstance(cur, dict) or p not in cur:
            return MISSING
        cur = cur[p]
    return MISSING if cur is None else cur


def _typed(v):
    return (type(v).__name__, v if not isinstance(v, (dict, list)) else repr(v))


def compute_feature(name, ev, history):
    spec = FEATURES[name]
    key = KEYS[spec["key"]](ev)
    if key is None:
        return MISSING
    t = ts_of(ev)
    flt = FILTERS[spec["filter"]]

    def qualifies(e):
        return e["type"] in spec["types"] and KEYS[spec["key"]](e) == key and flt(e)

    candidates = [e for e in history if qualifies(e)]
    m = spec["measure"]

    if m in ("since", "last"):
        if not candidates:
            return MISSING
        latest = candidates[-1]           # history is in seq (= time) order
        if m == "since":
            return int((t - ts_of(latest)).total_seconds() // 60)
        v = get_path(latest, spec["field"])
        return MISSING if v is MISSING else v

    w = spec["window"]
    in_win = [e for e in candidates if 0 <= (t - ts_of(e)).total_seconds() <= w * 60]
    if spec["inc"] and qualifies(ev):
        in_win.append(ev)

    if m == "count":
        return len(in_win)
    if m == "sum":
        return sum(e["amount"] for e in in_win if isinstance(e.get("amount"), int) and not isinstance(e.get("amount"), bool))
    if m == "max":
        amts = [e["amount"] for e in in_win if isinstance(e.get("amount"), int) and not isinstance(e.get("amount"), bool)]
        return max(amts) if amts else MISSING
    if m == "distinct":
        vals = set()
        for e in in_win:
            v = get_path(e, spec["field"])
            if v is not MISSING:
                vals.add(_typed(v))
        return len(vals)
    raise ValueError(m)


def compute_builtin(name, ev, session, balance_before):
    typ = ev["type"]
    out = typ in MONEY_OUT
    cust = ev.get("customer") or {}
    if name == "account.balance":
        return balance_before if out else MISSING
    if name == "txn.hour":
        return ts_of(ev).hour if out else MISSING
    if name == "txn.geo_is_home":
        if not out or ev.get("geo") is None:
            return MISSING
        return ev["geo"] == cust.get("home_geo")
    if name == "txn.amount_pct_of_monthly_avg":
        if not out:
            return MISSING
        return (ev["amount"] * 100) // max(1, cust.get("avg_monthly_out") or 0)
    if typ != "TRANSFER":
        return MISSING
    cp = ev["counterparty"]
    if name == "counterparty.is_new":
        return cp.get("first_seen") is None
    if name == "counterparty.first_seen_days":
        fs = cp.get("first_seen")
        if fs is None:
            return MISSING
        return (ts_of(ev).date() - date.fromisoformat(fs)).days
    if name == "counterparty.confirmed_fraud":
        return cp["account_id"] in session.confirmed_fraud
    if name == "counterparty.mins_since_beneficiary_add":
        t = ts_of(ev)
        for e in reversed(session.history):
            if (e["type"] == "BENEFICIARY_ADD" and e["customer"]["id"] == cust.get("id")
                    and e["beneficiary"]["account_id"] == cp["account_id"]):
                return int((t - ts_of(e)).total_seconds() // 60)
        return MISSING
    return MISSING


def fact_value(name, ev, session, balance_before, cache):
    if name in cache:
        return cache[name]
    if name.startswith("event."):
        v = get_path(ev, name[6:]) if name in EVENT_FIELDS else MISSING
    elif name in FEATURES:
        v = compute_feature(name, ev, session.history)
    elif name in BUILTINS:
        v = compute_builtin(name, ev, session, balance_before)
    else:
        v = MISSING   # not in the keyword table -> missing, never computed
    cache[name] = v
    return v
