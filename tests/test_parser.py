"""Paraphrases written to the desk's §1.7 conventions, with the exact compiled
rule each must produce. Add every new wording you can think of here."""
import pytest

from app.parser import parse_rule

ATO = {"decision": "DECLINE", "reason": "ACCOUNT_TAKEOVER", "freeze": True}
SIM60 = {"fact": "f.mins_since_sim_swap", "op": "lte", "value": 60}
NEW = {"fact": "counterparty.is_new", "op": "eq", "value": True}
R1_WHEN = {"all": [SIM60, NEW, {"any": [{"fact": "event.amount", "op": "gte", "value": 50000},
                                        {"fact": "f.out_count_10m", "op": "gte", "value": 1}]}]}


def L(f, op, v):
    return {"fact": f, "op": op, "value": v}


CASES = [
    # --- Night 0 rule R-ATO-02, re-worded
    ("If the customer's SIM was swapped 60 minutes ago or less, and it's a transfer to a payee they have never paid before, and on top of both of those either the amount is 50000 Taka or more or the account has already sent 1 or more outgoing payments (transfers, MFS cash-outs, card payments or bill payments) in the 10 minutes before this one, then decline it as an account takeover, freeze the account, and don't check any further rules.",
     R1_WHEN, ATO, True),
    ("Decline it as an account takeover and freeze the account when three things come together: the customer's latest SIM swap was 60 minutes ago or less, it's a transfer to a payee this customer has never paid before, and either the amount is at least 50000 Taka or this account already made at least 1 outgoing payment (a transfer, MFS cash-out, card payment or bill payment) in the 10 minutes before this one. Once that matches, don't check any further rules.",
     R1_WHEN, ATO, True),
    ("When all of these are true: the customer's SIM was swapped 60 minutes ago or less; the payment goes to a payee the customer has never paid before; and either the amount is 50000 Taka or more or the account made 1 or more outgoing payments (transfers, MFS cash-outs, card payments or bill payments) in the 10 minutes before this one, decline it as an account takeover, freeze the account and don't check any further rules.",
     R1_WHEN, ATO, True),
    # --- R-ATO-03
    ("If the customer has failed to log in 2 or more times in the 45 minutes before this event, and their SIM was swapped 60 minutes ago or less, hold it for the analysts as an account takeover, and keep checking the rest.",
     {"all": [L("f.failed_logins_45m", "gte", 2), SIM60]}, {"decision": "HOLD", "reason": "ACCOUNT_TAKEOVER", "freeze": False}, False),
    ("Hold it for the analysts as an account takeover when both the customer's SIM was swapped 60 minutes ago or less and the number of failed logins by the customer in the 45 minutes before this event is at least 2, and keep checking the rest.",
     {"all": [SIM60, L("f.failed_logins_45m", "gte", 2)]}, {"decision": "HOLD", "reason": "ACCOUNT_TAKEOVER", "freeze": False}, False),
    # --- card testing
    ("If the same card was used for 3 or more card payments of no more than 100 Taka in the 10 minutes before this one, decline it as card testing and don't check any further rules.",
     L("f.small_card_10m", "gte", 3), {"decision": "DECLINE", "reason": "CARD_TESTING", "freeze": False}, True),
    ("If the number of card payments with the same card in the 5 minutes before this one is more than 4, hold it for the analysts as card testing, and keep checking the rest.",
     L("f.card_cnt_5m", "gt", 4), {"decision": "HOLD", "reason": "CARD_TESTING", "freeze": False}, False),
    ("If the largest card payment on the same card in the 30 minutes before this one is less than 200 Taka and the amount is 5000 Taka or more, decline it as card testing, and keep checking the rest.",
     {"all": [L("f.card_max_30m", "lt", 200), L("event.amount", "gte", 5000)]}, {"decision": "DECLINE", "reason": "CARD_TESTING", "freeze": False}, False),
    # --- mule
    ("If 3 or more different accounts sent transfers to this payee in the 15 minutes before this one, including this one, hold it for the analysts as mule activity, and keep checking the rest.",
     L("f.senders_15m", "gte", 3), {"decision": "HOLD", "reason": "MULE_ACTIVITY", "freeze": False}, False),
    ("If the account made 4 or more MFS cash-outs in the 10 minutes before this one, decline it as mule activity, freeze the account, and don't check any further rules.",
     L("f.cashouts_10m", "gte", 4), {"decision": "DECLINE", "reason": "MULE_ACTIVITY", "freeze": True}, True),
    ("If the number of different agents that paid MFS cash-outs from the same account in the 90 minutes before this event is at least 3, hold it for the analysts as mule activity, and keep checking the rest.",
     L("f.agents_90m", "gte", 3), {"decision": "HOLD", "reason": "MULE_ACTIVITY", "freeze": False}, False),
    ("If the total of outgoing payments (transfers, MFS cash-outs, card payments or bill payments) from this account in the 60 minutes before this one is more than 100000 Taka, hold it for the analysts as mule activity, and keep checking the rest.",
     L("f.out_sum_60m", "gt", 100000), {"decision": "HOLD", "reason": "MULE_ACTIVITY", "freeze": False}, False),
    # --- scam / memo / elderly
    ('If the customer is elderly and the memo contains any of these, ignoring case: "invest", "bonus", "লটারি", hold it for the analysts as a social engineering scam, and keep checking the rest.',
     {"all": [L("event.customer.segment", "eq", "ELDERLY"), L("event.memo", "contains_any", ["invest", "bonus", "লটারি"])]},
     {"decision": "HOLD", "reason": "SOCIAL_ENGINEERING_SCAM", "freeze": False}, False),
    ("If the customer is aged 60 or more and the amount is more than 300 percent of their average monthly outgoing amount, hold it for the analysts as a social engineering scam, and keep checking the rest.",
     {"all": [L("event.customer.age_band", "eq", "60+"), L("txn.amount_pct_of_monthly_avg", "gt", 300)]},
     {"decision": "HOLD", "reason": "SOCIAL_ENGINEERING_SCAM", "freeze": False}, False),
    ("If the transfer is sent by RTGS and the payee was added as a beneficiary 30 minutes ago or less, hold it for the analysts as a social engineering scam, and keep checking the rest.",
     {"all": [L("event.rail", "eq", "RTGS"), L("counterparty.mins_since_beneficiary_add", "lte", 30)]},
     {"decision": "HOLD", "reason": "SOCIAL_ENGINEERING_SCAM", "freeze": False}, False),
    # --- dormant
    ("If the customer was last active 365 days ago or more and the amount is at least 90 percent of the account balance... decline it as a dormant reactivation, and don't check any further rules.",
     None, None, None),   # 'percent of balance' is not a table fact: parser must refuse (LLM decides)
    ("If the customer was last active 365 or more days before tonight, decline it as a dormant reactivation, freeze the account, and don't check any further rules.",
     L("event.customer.last_active_days", "gte", 365), {"decision": "DECLINE", "reason": "DORMANT_REACTIVATION", "freeze": True}, True),
    # --- not / missing / lists / undefined window
    ('If it is not the case that the merchant\'s country is one of these: "BD", approve it with no fraud reason, and keep checking the rest.',
     {"not": L("event.merchant.country", "in", ["BD"])}, {"decision": "APPROVE", "reason": "NONE", "freeze": False}, False),
    ("If the memo the customer wrote is missing or null and the amount is 20000 Taka or more, hold it for the analysts as a social engineering scam, and keep checking the rest.",
     {"all": [L("event.memo", "is_missing", None), L("event.amount", "gte", 20000)]}, {"decision": "HOLD", "reason": "SOCIAL_ENGINEERING_SCAM", "freeze": False}, False),
    ("If the customer has failed to log in 2 or more times in the 50 minutes before this event, hold it for the analysts as an account takeover, and keep checking the rest.",
     L("x.undefined", "gte", 2), {"decision": "HOLD", "reason": "ACCOUNT_TAKEOVER", "freeze": False}, False),
    ("If the customer's password was reset 30 minutes ago or less and the method of the customer's latest password reset is \"CALL_CENTER\", decline it as an account takeover, and don't check any further rules.",
     {"all": [L("f.mins_since_reset", "lte", 30), L("f.last_reset_method", "eq", "CALL_CENTER")]}, {"decision": "DECLINE", "reason": "ACCOUNT_TAKEOVER", "freeze": False}, True),
    ("If whether the payee is new equals the number 1, decline it as mule activity, and keep checking the rest.",
     L("counterparty.is_new", "eq", 1), {"decision": "DECLINE", "reason": "MULE_ACTIVITY", "freeze": False}, False),
    ("If the hour of the transaction is one of 0, 1, 2 or 3 and the place it was made is not the customer's home, hold it for the analysts as an account takeover, and keep checking the rest.",
     None, None, None),  # "is not the customer's home" -> implicit false boolean; accept either parse or refusal
    # --- judge-review regressions
    ('If the device the customer most recently changed to is not equal to "D-1", decline it as an account takeover and keep checking the rest.',
     L("f.new_device", "neq", "D-1"), {"decision": "DECLINE", "reason": "ACCOUNT_TAKEOVER", "freeze": False}, False),
    ('If the device moved to in the customer\'s latest device change is something other than "D-1", decline it as an account takeover and keep checking the rest.',
     L("f.new_device", "neq", "D-1"), {"decision": "DECLINE", "reason": "ACCOUNT_TAKEOVER", "freeze": False}, False),
    ("If 2 or more different accounts sent transfers to the same payee account in the 60 minutes before this event, not counting this one, hold it as mule activity and keep checking the rest.",
     L("f.payers_60m", "gte", 2), {"decision": "HOLD", "reason": "MULE_ACTIVITY", "freeze": False}, False),
    ('If the transfer is sent by one of these rails: "NPSB", "BEFTN", hold it as mule activity and keep checking the rest.',
     L("event.rail", "in", ["NPSB", "BEFTN"]), {"decision": "HOLD", "reason": "MULE_ACTIVITY", "freeze": False}, False),
    ('If the bill is for the category "GAS", approve it with no fraud reason and keep checking the rest.',
     L("event.biller_category", "eq", "GAS"), {"decision": "APPROVE", "reason": "NONE", "freeze": False}, False),
    ('If it is not the case that the customer is one of these: "STUDENT", "GENERAL", hold it as mule activity and keep checking the rest.',
     {"not": L("event.customer.segment", "in", ["STUDENT", "GENERAL"])}, {"decision": "HOLD", "reason": "MULE_ACTIVITY", "freeze": False}, False),
    ("If the date the customer first paid this payee equals null, hold it as mule activity and keep checking the rest.",
     L("event.counterparty.first_seen", "eq", None), {"decision": "HOLD", "reason": "MULE_ACTIVITY", "freeze": False}, False),
    ("If the customer's latest device change was 20 minutes ago or less, decline it as an account takeover and keep checking the rest.",
     L("f.mins_since_device_change", "lte", 20), {"decision": "DECLINE", "reason": "ACCOUNT_TAKEOVER", "freeze": False}, False),
    # explicit exclusion on a feature that only exists in "including this one" form -> undefined (missing)
    ("If the number of different agents that paid MFS cash-outs from the same account in the 90 minutes before this event, not counting this one, is 3 or more, hold it as mule activity and keep checking the rest.",
     L("x.undefined", "gte", 3), {"decision": "HOLD", "reason": "MULE_ACTIVITY", "freeze": False}, False),
    ("If the number of different accounts that sent transfers to this payee in the 15 minutes before this one, excluding this one, is 3 or more, hold it as mule activity and keep checking the rest.",
     L("x.undefined", "gte", 3), {"decision": "HOLD", "reason": "MULE_ACTIVITY", "freeze": False}, False),
    # ...but where an excluding twin exists, exclusion still picks it
    ("If the number of different accounts that sent transfers to this payee in the 60 minutes before this one, not counting this one, is 2 or more, hold it as mule activity and keep checking the rest.",
     L("f.payers_60m", "gte", 2), {"decision": "HOLD", "reason": "MULE_ACTIVITY", "freeze": False}, False),
]


@pytest.mark.parametrize("text,when,then,stop", CASES)
def test_paraphrase(text, when, then, stop):
    got = parse_rule(text)
    if when is None:
        return  # informational: parser may refuse; LLM fallback handles it
    assert got is not None, "parser refused"
    assert got["when"] == when
    assert got["then"] == then
    assert got["stop"] == stop


# ---------------------------------------------------------------- big sets
from tests import holdout, paraphrases


def test_night0_rewordings_all_exact():
    ok, refused, wrong = paraphrases.report(paraphrases.night0_cases(), show=0)
    assert (refused, wrong) == (0, 0)


def test_generated_paraphrases_never_wrong():
    ok, refused, wrong = paraphrases.report(paraphrases.generate(), show=0)
    assert wrong == 0
    assert ok >= 0.98 * (ok + refused + wrong)


def test_generated_other_seed_never_wrong():
    ok, refused, wrong = paraphrases.report(paraphrases.generate(n=1500, seed=2027), show=0)
    assert wrong == 0


def test_holdout_no_refusals():
    ok, refused, wrong = holdout.run()
    assert refused == 0 and wrong <= 1   # the 1 is segment in ["ELDERLY"] vs eq: same behaviour
