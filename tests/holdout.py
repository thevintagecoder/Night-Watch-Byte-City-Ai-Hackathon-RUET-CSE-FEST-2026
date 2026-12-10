"""Holdout phrasings: written AFTER the parser was tuned on tests/paraphrases.py,
using wordings that generator never produces. Measures generalisation.
    python -m tests.holdout
"""
from tests.paraphrases import L, OUT4

H = lambda d, r, f=False: {"decision": d, "reason": r, "freeze": f}

CASES = [
    (f"Hold it for the analysts as mule activity whenever the account has made more than 5 {OUT4} in the 15 minutes before this one, and keep checking the rest.",
     L("f.out_count_15m", "gt", 5), H("HOLD", "MULE_ACTIVITY"), False),
    ("If 2 or more failed logins happened on the same device in the 30 minutes before this one, decline it as an account takeover and don't check any further rules.",
     L("f.dev_fail_30m", "gte", 2), H("DECLINE", "ACCOUNT_TAKEOVER"), True),
    ("Decline it as card testing, freeze the account and don't check any further rules if the card has been used for at least 6 card payments in the 30 minutes before this one.",
     L("f.card_30m", "gte", 6), H("DECLINE", "CARD_TESTING", True), True),
    ("If the payment is going to a payee whom the customer first paid 2 days ago or less, hold it for the analysts as a social engineering scam, and keep checking the rest.",
     L("counterparty.first_seen_days", "lte", 2), H("HOLD", "SOCIAL_ENGINEERING_SCAM"), False),
    ("If the customer's account was opened 30 days ago or less and the amount is more than 40000 Taka, hold it for the analysts as mule activity, and keep checking the rest.",
     {"all": [L("event.customer.account_age_days", "lte", 30), L("event.amount", "gt", 40000)]}, H("HOLD", "MULE_ACTIVITY"), False),
    ("When the customer hasn't been active for 400 days or more before tonight, decline it as a dormant reactivation, freeze the account, and don't check any further rules.",
     L("event.customer.last_active_days", "gte", 400), H("DECLINE", "DORMANT_REACTIVATION", True), True),
    ("If the customer logged in from 3 or more different devices in the 60 minutes before this one, hold it for the analysts as an account takeover, and keep checking the rest.",
     L("f.devices_60m", "gte", 3), H("HOLD", "ACCOUNT_TAKEOVER"), False),
    ("If 4 or more different customers used the same device to log in or send transfers in the 60 minutes before this one, decline it as mule activity, and don't check any further rules.",
     L("f.dev_people_60m", "gte", 4), H("DECLINE", "MULE_ACTIVITY"), True),
    ("If the largest single transfer from this account in the 60 minutes before this one was 100000 Taka or more, hold it for the analysts as mule activity, and keep checking the rest.",
     L("f.tr_max_60m", "gte", 100000), H("HOLD", "MULE_ACTIVITY"), False),
    ("If the payment happens at an hour of 1 or more and less than 5 on a Dhaka clock, hold it for the analysts as an account takeover, and keep checking the rest.",
     None, None, None),  # "an hour of 1 or more and less than 5": two leaves sharing one subject; refusal acceptable
    ("If the customer is one of the elderly customers and the transfer goes to a payee they have never paid before, hold it for the analysts as a social engineering scam, and keep checking the rest.",
     {"all": [L("event.customer.segment", "eq", "ELDERLY"), L("counterparty.is_new", "eq", True)]}, H("HOLD", "SOCIAL_ENGINEERING_SCAM"), False),
    ('If the merchant is in a country that is none of these: "BD", and the card was used online, decline it as card testing, and keep checking the rest.',
     {"all": [L("event.merchant.country", "not_in", ["BD"]), L("event.entry_mode", "eq", "ONLINE")]}, H("DECLINE", "CARD_TESTING"), False),
    ("If the customer's latest password reset was done 15 minutes ago or less, hold it for the analysts as an account takeover, and keep checking the rest.",
     L("f.mins_since_reset", "lte", 15), H("HOLD", "ACCOUNT_TAKEOVER"), False),
    ("If the customer's latest failed login was 5 minutes ago or less, hold it for the analysts as an account takeover, and keep checking the rest.",
     L("f.mins_since_fail", "lte", 5), H("HOLD", "ACCOUNT_TAKEOVER"), False),
    ("If less than 2 minutes have passed since the latest outgoing payment (a transfer, MFS cash-out, card payment or bill payment) from the same account, hold it for the analysts as mule activity, and keep checking the rest.",
     L("f.mins_since_out", "lt", 2), H("HOLD", "MULE_ACTIVITY"), False),
    ("If the customer made 3 or more MFS cash-outs in the 60 minutes before this one, decline it as mule activity, and keep checking the rest.",
     L("f.cash_count_60m", "gte", 3), H("DECLINE", "MULE_ACTIVITY"), False),
    ("If the biggest MFS cash-out from the same account in the 45 minutes before this one was at least 20000 Taka, hold it for the analysts as mule activity, and keep checking the rest.",
     L("f.cash_max_45m", "gte", 20000), H("HOLD", "MULE_ACTIVITY"), False),
    ("If the account paid 3 or more bills in the 20 minutes before this one, hold it for the analysts as an account takeover, and keep checking the rest.",
     L("f.bills_20m", "gte", 3), H("HOLD", "ACCOUNT_TAKEOVER"), False),
    ("If the payee was saved as a beneficiary by the customer 10 minutes ago or less, hold it for the analysts as a social engineering scam, and keep checking the rest.",
     L("counterparty.mins_since_beneficiary_add", "lte", 10), H("HOLD", "SOCIAL_ENGINEERING_SCAM"), False),
    ("If it is not the case that either the customer is salaried or the customer is a business customer, approve it with no fraud reason, and keep checking the rest.",
     {"not": {"any": [L("event.customer.segment", "eq", "SALARIED"), L("event.customer.segment", "eq", "BUSINESS")]}}, H("APPROVE", "NONE"), False),
    ('If the latest memo the customer wrote on a transfer from the same account contains any of these, ignoring case: "urgent", "police", hold it for the analysts as a social engineering scam, and keep checking the rest.',
     L("f.last_memo", "contains_any", ["urgent", "police"]), H("HOLD", "SOCIAL_ENGINEERING_SCAM"), False),
    ("If the analysts have already confirmed the payee as a fraudster, decline it as mule activity, freeze the account, and don't check any further rules.",
     L("counterparty.confirmed_fraud", "eq", True), H("DECLINE", "MULE_ACTIVITY", True), True),
    ("If the amount is more than the number 1000000, decline it with no fraud reason, and keep checking the rest.",
     L("event.amount", "gt", 1000000), H("DECLINE", "NONE"), False),
    ("If the risk score of the customer is 80 or more, decline it as an account takeover, and don't check any further rules.",
     L("x.undefined", "gte", 80), H("DECLINE", "ACCOUNT_TAKEOVER"), True),
    (f"If the total value of {OUT4} from the same account in the 90 minutes before this one is at least 200000 Taka, hold it for the analysts as mule activity, and keep checking the rest.",
     L("f.out_sum_90m", "gte", 200000), H("HOLD", "MULE_ACTIVITY"), False),
    ("If the transfer is sent over the INTERNAL rail and the amount is 100000 Taka or more, hold it for the analysts as mule activity, and keep checking the rest.",
     {"all": [L("event.rail", "eq", "INTERNAL"), L("event.amount", "gte", 100000)]}, H("HOLD", "MULE_ACTIVITY"), False),
    ("If the customer's age band is 18-25 and they are a student, hold it for the analysts as mule activity, and keep checking the rest.",
     {"all": [L("event.customer.age_band", "eq", "18-25"), L("event.customer.segment", "eq", "STUDENT")]}, H("HOLD", "MULE_ACTIVITY"), False),
]


def run():
    from app.parser import parse_rule
    ok = refused = wrong = 0
    scored = [c for c in CASES if c[1] is not None]
    for text, when, then, stop in scored:
        got = parse_rule(text)
        exp = {"when": when, "then": then, "stop": stop}
        if got == exp:
            ok += 1
        elif got is None:
            refused += 1
            print(f"[REFUSED] {text}")
        else:
            wrong += 1
            print(f"[WRONG]   {text}\n   exp {exp}\n   got {got}")
    print(f"\nholdout: {len(scored)} cases: {ok} exact, {refused} refused, {wrong} WRONG")
    return ok, refused, wrong


if __name__ == "__main__":
    run()
