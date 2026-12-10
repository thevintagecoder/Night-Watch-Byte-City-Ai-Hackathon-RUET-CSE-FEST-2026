"""The money notebook of one night."""


class Ledger:
    def __init__(self, accounts, hold_capacity_per_hour):
        # available balance = opening + credits - approved debits - open holds
        self.balances = {a["account_id"]: a["balance"] for a in accounts}
        self.frozen = set()
        self.holds = {}            # seq -> dict(account, amount, internal_to, open)
        self.capacity = hold_capacity_per_hour
        self.holds_per_hour = {}   # "YYYY-MM-DDTHH" (Dhaka) -> count

    def available(self, acct):
        return self.balances[acct]

    def credit(self, acct, amount):
        self.balances[acct] += amount

    def debit(self, acct, amount):
        self.balances[acct] -= amount

    def reserve(self, seq, acct, amount, internal_to, hour_key):
        self.balances[acct] -= amount
        self.holds[seq] = {"account": acct, "amount": amount, "internal_to": internal_to, "open": True}
        self.holds_per_hour[hour_key] = self.holds_per_hour.get(hour_key, 0) + 1

    def capacity_full(self, hour_key):
        return self.holds_per_hour.get(hour_key, 0) >= self.capacity

    def resolve(self, ref_seq, verdict):
        """Analyst verdict on an open hold. Returns True if money moved."""
        h = self.holds.get(ref_seq)
        if not h or not h["open"]:
            return False
        h["open"] = False
        if verdict == "FRAUD":
            self.balances[h["account"]] += h["amount"]      # released
        else:                                                # LEGIT: captured
            if h["internal_to"]:
                self.balances[h["internal_to"]] += h["amount"]
        return True
