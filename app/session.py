"""Per-night state plus steps 2-3: dedup and the reorder buffer.

Everything runs on one asyncio event loop (one worker process), so plain
dicts are safe; the per-session lock serialises the in-order processing
chain, which may await (rule compilation)."""
import asyncio
import json

from .ledger import Ledger

STALE = (409, {"error": "STALE_SEQ"})
MISMATCH = (409, {"error": "PAYLOAD_MISMATCH"})


def canonical(ev):
    return json.dumps({k: v for k, v in ev.items() if k != "received_at"},
                      sort_keys=True, ensure_ascii=False, separators=(",", ":"))


class Session:
    def __init__(self, start_event):
        cfg = start_event["config"]
        self.id = start_event["session_id"]
        self.config = cfg
        self.gap_s = cfg["gap_timeout_ms"] / 1000.0
        self.ledger = Ledger(cfg["accounts"], cfg["hold_capacity_per_hour"])
        self.ruleset = None          # compiled ruleset dict, or None (no rules)
        self.default = None          # {"decision","reason"} of the live ruleset
        self.history = []            # every valid processed event, in seq order
        self.events_by_seq = {}
        self.confirmed_fraud = set()  # payee account ids
        self.responses = {}          # seq -> (status, body)
        self.payloads = {}           # seq -> canonical payload
        self.given_up = set()
        self.pending = {}            # seq -> [canon, event, future]
        self.next_expected = 1
        self.lock = asyncio.Lock()
        self._gap_task = None
        self._gap_for = None

    # ------------------------------------------------------------------
    async def submit(self, ev, process):
        seq = ev["seq"]
        canon = canonical(ev)
        if seq in self.responses:
            return self.responses[seq] if self.payloads[seq] == canon else MISMATCH
        if seq in self.pending:
            entry = self.pending[seq]
            if entry[0] != canon:
                return MISMATCH
            return await asyncio.shield(entry[2])
        if seq in self.given_up or seq < self.next_expected:
            return STALE
        fut = asyncio.get_running_loop().create_future()
        self.pending[seq] = [canon, ev, fut]
        await self._drain(process)
        return await asyncio.shield(fut)

    async def _drain(self, process):
        async with self.lock:
            while self.next_expected in self.pending:
                seq = self.next_expected
                canon, ev, fut = self.pending[seq]
                try:
                    resp = await process(self, ev)
                except Exception as e:  # never let one event kill the night
                    import traceback; traceback.print_exc()
                    resp = (200, {"decision": "ACK", "reason_codes": ["NONE"], "matched_rules": [], "actions": []})
                self.responses[seq] = resp
                self.payloads[seq] = canon
                del self.pending[seq]
                self.next_expected = seq + 1
                if not fut.done():
                    fut.set_result(resp)
            self._arm_gap_timer(process)

    def _arm_gap_timer(self, process):
        if not self.pending:
            if self._gap_task:
                self._gap_task.cancel()
            self._gap_task, self._gap_for = None, None
            return
        if self._gap_task and self._gap_for == self.next_expected and not self._gap_task.done():
            return  # already waiting for this missing seq
        if self._gap_task and not self._gap_task.done():
            self._gap_task.cancel()
        self._gap_for = self.next_expected
        self._gap_task = asyncio.create_task(self._gap_wait(self.next_expected, process))

    async def _gap_wait(self, missing, process):
        try:
            await asyncio.sleep(self.gap_s)
        except asyncio.CancelledError:
            return
        async with self.lock:
            if self.next_expected != missing or not self.pending or missing in self.pending:
                return
            # give up every missing seq below the first parked one
            first = min(self.pending)
            for s in range(self.next_expected, first):
                self.given_up.add(s)
            self.next_expected = first
            self._gap_task = None
        await self._drain(process)
