"""Paraphrase generator for parser tests (Rule Language §1.7 conventions).

Every generated text comes with the exact compiled rule it must produce.
  python -m tests.paraphrases            -> pass / refused / WRONG report
"""
import random

OUT4 = "outgoing payments (transfers, MFS cash-outs, card payments or bill payments)"
OUT4b = "outgoing payments (a transfer, MFS cash-out, card payment or bill payment)"


def L(f, op, v):
    return {"fact": f, "op": op, "value": v}


# ---------------------------------------------------------------- comparisons
# (op, phrase template). {n} = number, {u} = optional unit word
CMP = {
    "gte": ["{n}{u} or more", "at least {n}{u}"],
    "lte": ["{n}{u} or less", "no more than {n}{u}"],
    "gt": ["more than {n}{u}"],
    "lt": ["less than {n}{u}"],
}

# ---------------------------------------------------------------- numeric subjects
# fact -> (unit, [noun phrases]); leaf said as "<subject> is <cmp>"
NUMERIC = {
    "event.amount": (" Taka", ["the amount", "the amount of this payment", "the payment amount"]),
    "account.balance": (" Taka", ["the balance the customer could still spend from the account just before this event",
                                  "the available balance of the account just before this payment"]),
    "txn.hour": ("", ["the hour a clock in Dhaka showed when it happened", "the hour of the day in Dhaka when this payment was made"]),
    "txn.amount_pct_of_monthly_avg": ("", ["the amount as a percent of the customer's average monthly outgoing amount",
                                           "the amount, in percent of the customer's average monthly outgoing amount,"]),
    "event.customer.account_age_days": ("", ["the number of days since the customer's account was opened",
                                             "the account's age in days"]),
    "event.customer.last_active_days": ("", ["the number of days since the customer was last active before tonight",
                                             "the days since the customer's last activity before tonight"]),
    "event.customer.avg_monthly_out": (" Taka", ["the customer's average monthly outgoing amount"]),
    "counterparty.first_seen_days": ("", ["the number of days since the customer first paid this payee",
                                          "how many days ago the customer first paid this payee"]),
    "counterparty.mins_since_beneficiary_add": ("", ["the number of minutes since the customer last added this payee as a beneficiary",
                                                     "the minutes that have passed since this payee was added as a beneficiary by the customer"]),
    # ---- features
    "f.out_count_10m": ("", [f"the number of {OUT4} from the same account in the 10 minutes before this one",
                             f"how many {OUT4} this account made in the 10 minutes before this one"]),
    "f.out_count_15m": ("", [f"the number of {OUT4} from the same account in the 15 minutes before this one"]),
    "f.out_count_20m": ("", [f"the number of {OUT4} from the same account in the 20 minutes before this one"]),
    "f.out_count_25m": ("", [f"the number of {OUT4} from the same account in the 25 minutes before this one"]),
    "f.out_count_30m": ("", [f"the number of {OUT4} from the same account in the 30 minutes before this one"]),
    "f.out_cnt_60m": ("", [f"the number of {OUT4} from the same account in the 60 minutes before this one"]),
    "f.out_sum_15m": (" Taka", [f"the total amount of {OUT4} from the same account in the 15 minutes before this one"]),
    "f.out_sum_30m": (" Taka", [f"the total amount of {OUT4} from the same account in the 30 minutes before this one"]),
    "f.out_sum_60m": (" Taka", [f"the total amount of {OUT4} from this account in the 60 minutes before this one",
                                f"the sum of the amounts of {OUT4} from the same account in the 60 minutes before this one"]),
    "f.out_sum_90m": (" Taka", [f"the total amount of {OUT4} from the same account in the 90 minutes before this one"]),
    "f.out_sum_30m_inc": (" Taka", [f"the total amount of {OUT4} from the same account in the 30 minutes before this one, including this one"]),
    "f.out_new_sum_90m": (" Taka", ["the total amount of transfers from the same account to payees the customer had never paid before, in the 90 minutes before this one"]),
    "f.tr_max_60m": (" Taka", ["the largest transfer from the same account in the 60 minutes before this one"]),
    "f.cashouts_10m": ("", ["the number of MFS cash-outs from the same account in the 10 minutes before this one"]),
    "f.cash_count_60m": ("", ["the number of MFS cash-outs by the same customer in the 60 minutes before this one"]),
    "f.cash_max_45m": (" Taka", ["the largest MFS cash-out from the same account in the 45 minutes before this one"]),
    "f.agents_90m": ("", ["the number of different agents that paid MFS cash-outs from the same account in the 90 minutes before this event, including this one"]),
    "f.bills_20m": ("", ["the number of bill payments from the same account in the 20 minutes before this one"]),
    "f.card_30m": ("", ["the number of card payments with the same card in the 30 minutes before this one"]),
    "f.card_cnt_5m": ("", ["the number of card payments with the same card in the 5 minutes before this one"]),
    "f.card_count_10m": ("", ["the number of card payments with the same card in the 10 minutes before this one"]),
    "f.card_txn_15m": ("", ["the number of card payments with the same card in the 15 minutes before this one"]),
    "f.card_max_30m": (" Taka", ["the largest card payment with the same card in the 30 minutes before this one"]),
    "f.card_max_120m": (" Taka", ["the largest card payment with the same card in the 120 minutes before this one, including this one"]),
    "f.small_card_10m": ("", ["the number of card payments of no more than 100 Taka with the same card in the 10 minutes before this one"]),
    "f.senders_15m": ("", ["the number of different accounts that sent transfers to this payee in the 15 minutes before this one, including this one"]),
    "f.cp_senders_30m": ("", ["the number of different accounts that sent transfers to the same payee in the 30 minutes before this one, including this one"]),
    "f.senders_to_cp_60m": ("", ["the number of different accounts that sent transfers to this payee in the 60 minutes before this one, including this one"]),
    "f.payers_60m": ("", ["the number of different accounts that sent transfers to this payee in the 60 minutes before this one"]),
    "f.cust_amt_60m": (" Taka", ["the total amount of transfers or logins by the same customer in the 60 minutes before this one"]),
    "f.dev_big_60m": ("", ["the number of transfers or MFS cash-outs of at least 10000 Taka from the same device in the 60 minutes before this one"]),
    "f.dev_fail_30m": ("", ["the number of failed logins on the same device in the 30 minutes before this one"]),
    "f.dev_people_60m": ("", ["the number of different customers who logged in or sent transfers from the same device in the 60 minutes before this one"]),
    "f.devices_60m": ("", ["the number of different devices the customer logged in from in the 60 minutes before this one"]),
    "f.failed_25m": ("", ["the number of failed logins by the customer in the 25 minutes before this one"]),
    "f.failed_logins_20m": ("", ["the number of failed logins by the customer in the 20 minutes before this one"]),
    "f.failed_logins_30m": ("", ["the number of times the customer failed to log in in the 30 minutes before this one"]),
    "f.failed_logins_45m": ("", ["the number of failed logins by the customer in the 45 minutes before this event",
                                 "how many times the customer failed to log in in the 45 minutes before this event"]),
    "f.failed_logins_60m": ("", ["the number of failed logins by the customer in the 60 minutes before this one"]),
    "f.mins_since_sim_swap": ("", ["the number of minutes since the customer's latest SIM swap",
                                   "the minutes that have passed since the customer's SIM was last swapped"]),
    "f.mins_since_device_change": ("", ["the number of minutes since the customer's latest device change"]),
    "f.mins_since_reset": ("", ["the number of minutes since the customer's latest password reset"]),
    "f.mins_since_login": ("", ["the number of minutes since the customer's latest successful login"]),
    "f.mins_since_fail": ("", ["the number of minutes since the customer's latest failed login"]),
    "f.mins_since_out": ("", [f"the number of minutes since the latest of the {OUT4} from the same account"]),
}

# verb-form leaves for counts/since: template with {cmp}
VERB = [
    ("f.out_count_10m", "gte", 1, [f"the account has already sent {{cmp}} {OUT4} in the 10 minutes before this one",
                                  f"this account already made {{cmp}} {OUT4b} in the 10 minutes before this one"]),
    ("f.failed_logins_45m", "gte", 2, ["the customer has failed to log in {cmp} times in the 45 minutes before this event",
                                       "the customer failed to log in {cmp} times in the 45 minutes before this event"]),
    ("f.cashouts_10m", "gte", 3, ["the account made {cmp} MFS cash-outs in the 10 minutes before this one"]),
    ("f.small_card_10m", "gte", 3, ["the same card was used for {cmp} card payments of no more than 100 Taka in the 10 minutes before this one"]),
]
SINCE_VERB = [
    ("f.mins_since_sim_swap", ["the customer's SIM was swapped {cmp}", "the customer's latest SIM swap was {cmp}",
                               "their SIM was swapped {cmp}"]),
    ("f.mins_since_device_change", ["the customer changed device {cmp}", "the customer's latest device change was {cmp}"]),
    ("f.mins_since_reset", ["the customer's password was reset {cmp}"]),
    ("f.mins_since_login", ["the customer's latest successful login was {cmp}"]),
]
SINCE_CMP = {"lte": ["{n} minutes ago or less", "no more than {n} minutes ago"], "lt": ["less than {n} minutes ago"],
             "gte": ["{n} minutes ago or more", "at least {n} minutes ago"], "gt": ["more than {n} minutes ago"]}

# ---------------------------------------------------------------- non-numeric leaves (text, expected)
OTHER = [
    ("it's a transfer to a payee they have never paid before", L("counterparty.is_new", "eq", True)),
    ("it's a transfer to a payee this customer has never paid before", L("counterparty.is_new", "eq", True)),
    ("whether the payee is new is true", L("counterparty.is_new", "eq", True)),
    ("whether the payee is new is false", L("counterparty.is_new", "eq", False)),
    ("whether the payee is new equals the number 1", L("counterparty.is_new", "eq", 1)),
    ("the bank's analysts have confirmed this payee as a fraudster", L("counterparty.confirmed_fraud", "eq", True)),
    ("whether the analysts have confirmed the payee as a fraudster is true", L("counterparty.confirmed_fraud", "eq", True)),
    ("whether the place it was made is the customer's home city is false", L("txn.geo_is_home", "eq", False)),
    ("whether the payment was made in the customer's home city is true", L("txn.geo_is_home", "eq", True)),
    ("it is sent by RTGS", L("event.rail", "eq", "RTGS")),
    ("the transfer is sent over NPSB", L("event.rail", "eq", "NPSB")),
    ('the rail is "BEFTN"', L("event.rail", "eq", "BEFTN")),
    ("the customer is elderly", L("event.customer.segment", "eq", "ELDERLY")),
    ("the customer is a student", L("event.customer.segment", "eq", "STUDENT")),
    ('the customer\'s segment is "EXPAT_FAMILY"', L("event.customer.segment", "eq", "EXPAT_FAMILY")),
    ("the customer is aged 60 or more", L("event.customer.age_band", "eq", "60+")),
    ('the customer\'s age band is "18-25"', L("event.customer.age_band", "eq", "18-25")),
    ('the memo the customer wrote contains any of these, ignoring case: "invest"', L("event.memo", "contains_any", ["invest"])),
    ('the memo contains any of these, ignoring case: "lottery", "prize"', L("event.memo", "contains_any", ["lottery", "prize"])),
    ('the memo contains any of these, ignoring case: "পুরস্কার", "Bonus", "invest"', L("event.memo", "contains_any", ["পুরস্কার", "Bonus", "invest"])),
    ("the memo the customer wrote is missing or null", L("event.memo", "is_missing", None)),
    ('the memo is not equal to "gift"', L("event.memo", "neq", "gift")),
    ('the memo of the latest earlier transfer from the same account contains any of these, ignoring case: "loan"', L("f.last_memo", "contains_any", ["loan"])),
    ('the memo of the latest earlier transfer or MFS cash-out from the same account is "cash"', L("f.last_out_memo", "eq", "cash")),
    ('the method of the customer\'s latest password reset is "CALL_CENTER"', L("f.last_reset_method", "eq", "CALL_CENTER")),
    ('the new device of the customer\'s latest device change is "D-77"', L("f.new_device", "eq", "D-77")),
    ('the merchant\'s country is none of these: "BD"', L("event.merchant.country", "not_in", ["BD"])),
    ('the merchant\'s country is one of these: "BD", "IN"', L("event.merchant.country", "in", ["BD", "IN"])),
    ('the merchant\'s category is one of these: "JEWELRY", "ELECTRONICS", "GIFT_CARDS"', L("event.merchant.category", "in", ["JEWELRY", "ELECTRONICS", "GIFT_CARDS"])),
    ('the merchant sells "CRYPTO"', L("event.merchant.category", "eq", "CRYPTO")),
    ("the card was used online", L("event.entry_mode", "eq", "ONLINE")),
    ('the entry mode is "POS"', L("event.entry_mode", "eq", "POS")),
    ('the bill\'s category is "ELECTRICITY"', L("event.biller_category", "eq", "ELECTRICITY")),
    ('the payee\'s bank is something other than "Eastern Bank"', L("event.counterparty.bank", "neq", "Eastern Bank")),
    ('the payee\'s name contains any of these, ignoring case: "traders"', L("event.counterparty.name", "contains_any", ["traders"])),
    ('the city where it was made is "Dhaka"', L("event.geo", "eq", "Dhaka")),
    ('the customer\'s home city is "Rajshahi"', L("event.customer.home_geo", "eq", "Rajshahi")),
    ('the MFS agent who paid the cash out is "AG-9"', L("event.agent_id", "eq", "AG-9")),
    ("the amount is the string \"7000\"", L("event.amount", "eq", "7000")),
    ("the hour of the transaction is one of 0, 1, 2 or 3", L("txn.hour", "in", [0, 1, 2, 3])),
    ("the hour of the transaction is one of an empty list of values, which is never true", L("txn.hour", "in", [])),
    # undefined -> missing
    ("the number of failed logins by the customer in the 50 minutes before this event is 2 or more", L("x.undefined", "gte", 2)),
    (f"the number of {OUT4} from the same account in the 40 minutes before this one is 3 or more", L("x.undefined", "gte", 3)),
]

# ---------------------------------------------------------------- outcomes
DECIDE = {"APPROVE": ["approve it"], "HOLD": ["hold it for the analysts", "hold it"], "DECLINE": ["decline it"]}
REASON = {"ACCOUNT_TAKEOVER": "as an account takeover", "MULE_ACTIVITY": "as mule activity",
          "SOCIAL_ENGINEERING_SCAM": "as a social engineering scam", "CARD_TESTING": "as card testing",
          "DORMANT_REACTIVATION": "as a dormant reactivation", "NONE": "with no fraud reason"}
STOP_T = ["don't check any further rules"]
STOP_F = ["keep checking the rest"]


def make_leaves(rng):
    out = []
    for fact, (unit, subjects) in NUMERIC.items():
        for subj in subjects:
            for op, phrases in CMP.items():
                for ph in phrases:
                    n = rng.choice([1, 2, 3, 5, 10, 60, 100, 300, 5000, 20000, 50000]) if fact != "txn.hour" else rng.choice([1, 5, 22])
                    u = unit if rng.random() < 0.6 else ""
                    out.append((f"{subj} is {ph.format(n=n, u=u)}", L(fact, op, n)))
    for fact, op0, n, temps in VERB:
        for t in temps:
            for op in ("gte", "gt"):
                for ph in CMP[op]:
                    out.append((t.format(cmp=ph.format(n=n, u="")), L(fact, op, n)))
    for fact, temps in SINCE_VERB:
        for t in temps:
            for op, phs in SINCE_CMP.items():
                for ph in phs:
                    out.append((t.format(cmp=ph.format(n=60)), L(fact, op, 60)))
    out += OTHER
    return out


def outcome_words(decision, reason, freeze, stop, rng):
    d = rng.choice(DECIDE[decision])
    r = REASON[reason]
    parts = [f"{d} {r}"]
    if freeze:
        parts.append("freeze the account")
    s = rng.choice(STOP_T if stop else STOP_F)
    return parts, s


def compose(leaves, rng):
    """Pick a grouping style over 1-3 leaves; return (text, expected_when)."""
    k = rng.choice([1, 1, 2, 2, 2, 3, 3])
    picks = rng.sample(leaves, k)
    texts = [p[0] for p in picks]
    exps = [p[1] for p in picks]
    if k == 1:
        style = rng.choice(["plain", "plain", "not"])
        if style == "not":
            return f"it is not the case that {texts[0]}", {"not": exps[0]}
        return texts[0], exps[0]
    if k == 2:
        style = rng.choice(["and", "comma_and", "both", "either", "all_of", "any_of", "not_both"])
        if style == "and":
            return f"{texts[0]} and {texts[1]}", {"all": exps}
        if style == "comma_and":
            return f"{texts[0]}, and {texts[1]}", {"all": exps}
        if style == "both":
            return f"both {texts[0]} and {texts[1]}", {"all": exps}
        if style == "either":
            return f"either {texts[0]} or {texts[1]}", {"any": exps}
        if style == "all_of":
            return f"all of these: {texts[0]}; {texts[1]}", {"all": exps}
        if style == "any_of":
            return f"any one of these: {texts[0]}; or {texts[1]}", {"any": exps}
        return f"it is not the case that both {texts[0]} and {texts[1]}", {"not": {"all": exps}}
    style = rng.choice(["three", "all_of", "a_and_either", "a_ontop_either", "any_of"])
    if style == "three":
        return f"three things come together: {texts[0]}, {texts[1]}, and {texts[2]}", {"all": exps}
    if style == "all_of":
        return f"all of these are true: {texts[0]}; {texts[1]}; and {texts[2]}", {"all": exps}
    if style == "any_of":
        return f"any one of these: {texts[0]}; {texts[1]}; or {texts[2]}", {"any": exps}
    if style == "a_and_either":
        return f"{texts[0]}, and either {texts[1]} or {texts[2]}", {"all": [exps[0], {"any": exps[1:]}]}
    return (f"{texts[0]}, and on top of that either {texts[1]} or {texts[2]}",
            {"all": [exps[0], {"any": exps[1:]}]})


def sentence(cond, decision, reason, freeze, stop, rng):
    parts, s = outcome_words(decision, reason, freeze, stop, rng)
    form = rng.choice(["if_last", "if_then", "first_when", "first_if_two", "when_last"])
    outc = ", ".join(parts)
    if form == "if_last":
        return f"If {cond}, {outc}, and {s}."
    if form == "if_then":
        return f"If {cond}, then {outc}, and {s}."
    if form == "when_last":
        return f"When {cond}, {outc}, and {s}."
    if form == "first_when":
        out = " and ".join(parts)
        return f"{out[0].upper() + out[1:]} when {cond}. Once that matches, {s}." if stop else \
               f"{out[0].upper() + out[1:]} when {cond}, and {s}."
    out = " and ".join(parts)
    return f"{out[0].upper() + out[1:]} if {cond}. Then {s}."


def generate(n=1500, seed=445):
    rng = random.Random(seed)
    leaves = make_leaves(rng)
    cases = []
    # every leaf at least once on its own
    for t, e in leaves:
        cases.append((sentence(t, "HOLD", "MULE_ACTIVITY", False, False, rng),
                      {"when": e, "then": {"decision": "HOLD", "reason": "MULE_ACTIVITY", "freeze": False}, "stop": False}))
    while len(cases) < n:
        cond, when = compose(leaves, rng)
        dec = rng.choice(["APPROVE", "HOLD", "DECLINE"])
        reason = rng.choice(list(REASON))
        freeze = dec == "DECLINE" and rng.random() < 0.5
        stop = rng.random() < 0.5
        cases.append((sentence(cond, dec, reason, freeze, stop, rng),
                      {"when": when, "then": {"decision": dec, "reason": reason, "freeze": freeze}, "stop": stop}))
    return cases


def night0_cases(rng=None):
    """Hand-composed rewordings of the two Night 0 rules, ~200 each."""
    rng = rng or random.Random(3)
    sim = [t for f, ts in SINCE_VERB if f == "f.mins_since_sim_swap" for t in ts]
    sim_l = [t.format(cmp=p.format(n=60)) for t in sim for p in SINCE_CMP["lte"]] + \
            [s + " is " + p.format(n=60, u="") for s in NUMERIC["f.mins_since_sim_swap"][1] for p in CMP["lte"]]
    new_l = [t for t, e in OTHER if e["fact"] == "counterparty.is_new" and e["value"] is True]
    amt_l = [s + " is " + p.format(n=50000, u=u) for s in NUMERIC["event.amount"][1] for p in CMP["gte"] for u in ("", " Taka")]
    out_l = [t.format(cmp=p.format(n=1, u="")) for f, _, _, ts in VERB if f == "f.out_count_10m" for t in ts for p in CMP["gte"]] + \
            [s + " is " + p.format(n=1, u="") for s in NUMERIC["f.out_count_10m"][1] for p in CMP["gte"]]
    fail_l = [t.format(cmp=p.format(n=2, u="")) for f, _, _, ts in VERB if f == "f.failed_logins_45m" for t in ts for p in CMP["gte"]] + \
             [s + " is " + p.format(n=2, u="") for s in NUMERIC["f.failed_logins_45m"][1] for p in CMP["gte"]]
    SIM, NEW = L("f.mins_since_sim_swap", "lte", 60), L("counterparty.is_new", "eq", True)
    R1 = {"all": [SIM, NEW, {"any": [L("event.amount", "gte", 50000), L("f.out_count_10m", "gte", 1)]}]}
    R2 = {"all": [L("f.failed_logins_45m", "gte", 2), SIM]}
    cases = []
    for _ in range(200):
        a, b, c, d = rng.choice(sim_l), rng.choice(new_l), rng.choice(amt_l), rng.choice(out_l)
        glue = rng.choice([
            f"{a}, and {b}, and on top of both of those either {c} or {d}",
            f"three things come together: {a}, {b}, and either {c} or {d}",
            f"all of these: {a}; {b}; and either {c} or {d}",
            f"{a}, and {b}, and either {c} or {d}",
        ])
        then = {"decision": "DECLINE", "reason": "ACCOUNT_TAKEOVER", "freeze": True}
        cases.append((sentence(glue, "DECLINE", "ACCOUNT_TAKEOVER", True, True, rng), {"when": R1, "then": then, "stop": True}))
    for _ in range(200):
        a, b = rng.choice(fail_l), rng.choice(sim_l)
        glue = rng.choice([f"{a}, and {b}", f"{a} and {b}", f"both {a} and {b}", f"all of these: {a}; {b}"])
        then = {"decision": "HOLD", "reason": "ACCOUNT_TAKEOVER", "freeze": False}
        cases.append((sentence(glue, "HOLD", "ACCOUNT_TAKEOVER", False, False, rng), {"when": R2, "then": then, "stop": False}))
    return cases


def report(cases, show=15):
    from app.parser import parse_rule
    ok = refused = wrong = 0
    bad = []
    for text, exp in cases:
        got = parse_rule(text)
        if got is None:
            refused += 1
            bad.append(("REFUSED", text, exp, got))
        elif got == exp:
            ok += 1
        else:
            wrong += 1
            bad.append(("WRONG", text, exp, got))
    n = len(cases)
    print(f"{n} cases: {ok} exact ({ok * 100 // n}%), {refused} refused, {wrong} WRONG")
    bad.sort(key=lambda b: b[0] != "WRONG")
    for kind, text, exp, got in bad[:show]:
        print(f"\n[{kind}] {text}\n  expected: {exp['when']}\n  got:      {got and got['when']}")
    return ok, refused, wrong


if __name__ == "__main__":
    import sys
    show = int(sys.argv[1]) if len(sys.argv) > 1 else 15
    print("== Night 0 rewordings ==")
    report(night0_cases(), show)
    print("\n== General paraphrases ==")
    report(generate(), show)
