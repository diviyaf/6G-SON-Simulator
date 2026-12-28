"""Change control: the only route from an agent to the network.

limits -> lease -> digital twin -> person (if risky) -> apply -> verify, and undo if it hurt."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

from . import actions as act
from .actions import Action, num
from .functions import SON, PlanContext
from .network import Cell, Network
from .radio import TICK_S
from .twin import simulate, undo_gain

MODES = ("advise", "guarded", "full")
VERIFY_TICKS, LEASE_TICKS, APPROVAL_TICKS = 5, 12, 60


@dataclass
class Change:
    id: str
    agent: str
    purpose: str
    reason: str
    actions: list[Action]
    summary: list[str]
    risk: str
    risk_reason: str
    created: int
    sim: dict | None = None
    status: str = "proposed"
    key: str | None = None
    why: str | None = None
    applied: int | None = None
    commit_no: int = 0            # order in which changes reached the network
    before: dict[str, Cell] = field(default_factory=dict)
    measured: dict | None = None
    measured_delta: float | None = None
    goal: dict | None = None

    def view(self, tick: int) -> dict:
        d = {k: getattr(self, k) for k in ("status", "agent", "purpose", "summary", "risk", "risk_reason", "reason")}
        d = {"change": self.id, **d}
        if self.sim:
            d["forecast"] = {k: self.sim[k] for k in ("objective_delta", "delta", "harm")}
        if self.status == "verifying":
            d["verify_in_s"] = max(0, self.applied + VERIFY_TICKS - tick) * TICK_S
        if self.measured:
            d["measured"] = {"objective_delta": self.measured_delta, "kpis": self.measured}
        if self.why:
            d["why"] = self.why
        return d


@dataclass
class Lease:
    agent: str
    change: str
    until: int
    priority: int


class Controller:
    def __init__(self, net: Network, mode: str = "guarded"):
        self.net = net
        self.mode = mode
        self.changes: deque[Change] = deque(maxlen=200)
        self.leases: dict[str, Lease] = {}
        self.log: deque[dict] = deque(maxlen=300)
        self._next = 1
        self._log_id = 0
        self._commits = 0

    # ---- shared ----
    def note(self, who: str, what: str, kind: str, change: str | None = None) -> None:
        self._log_id += 1
        self.log.append({"id": self._log_id, "t": self.net.tick, "who": who, "what": what, "kind": kind, "change": change})

    def get(self, change_id: str) -> Change | None:
        return next((c for c in self.changes if c.id == change_id), None)

    def plan_context(self) -> PlanContext:
        return PlanContext(self.mode == "guarded", {a.cell for c in self.changes if c.status == "awaiting_approval" for a in c.actions})

    def _new(self, **kw) -> Change:
        ch = Change(id=f"CHG-{self._next:04d}", created=self.net.tick, **kw)
        self._next += 1
        self.changes.append(ch)
        return ch

    @staticmethod
    def _short(ch: Change) -> str:
        more = len(ch.summary) - 1
        return ch.summary[0] + (f" and {more} more" if more else "")

    # ---- for agents ----
    def propose(self, actions: list[Action], agent: str, purpose: str = "manual", reason: str = "", key: str | None = None) -> dict:
        n = self.net
        if not actions:
            return {"status": "invalid", "errors": ['"actions" must be a non-empty list, such as [{"type":"set_tilt","cell":"M1A","value":5}].']}
        if key and (old := next((c for c in self.changes if c.key == key and c.agent == agent), None)):
            return {**old.view(n.tick), "note": "Same idempotency_key as an earlier request, so nothing was sent twice."}
        if errors := act.check_all(n, actions):
            return {"status": "invalid", "errors": errors}
        priority = SON[purpose].priority if purpose in SON else 2
        for a in actions:
            lease = self.leases.get(a.key)
            if lease and lease.until > n.tick and lease.agent != agent and lease.priority >= priority:
                self.note(agent, f"Held back on {a.cell}: {lease.agent} is working on it", "blocked", lease.change)
                return {"status": "blocked_by_lease", "held_by": lease.agent, "change": lease.change, "retry_after_s": (lease.until - n.tick) * TICK_S,
                        "hint": "Another agent with equal or higher priority changed this setting recently. Wait, or choose other cells."}
        sim = simulate(n, actions)
        level, why = act.risk(n, actions)
        ch = self._new(agent=agent, purpose=purpose, reason=reason[:300], actions=actions, summary=[act.describe(n, a) for a in actions],
                       risk=level, risk_reason=why, sim=sim, key=key)
        if sim["harm"] or sim["objective_delta"] < -0.4:
            ch.status = "rejected_by_twin"
            self.note(agent, f"Twin stopped: {self._short(ch)}", "blocked", ch.id)
            return {**ch.view(n.tick), "hint": "The twin forecasts a worse network. Try a smaller step, other cells, or plan_with_son."}
        if self.mode == "advise" or (self.mode == "guarded" and level == "high"):
            return self._ask(ch, "A person must approve this. Carry on with other work and check it later with get_change.")
        self._commit(ch)
        return ch.view(n.tick)

    def request_goal(self, agent: str, reason: str, goal: dict) -> dict:
        """Always waits for a person: agents must not move the goals they are judged by."""
        if error := self.check_goal(goal):
            return {"error": error}
        i = next(i for i in self.net.intents if i.id == goal["intent"])
        parts = []
        if goal.get("target") is not None:
            parts.append(f"{i.label} target {num(i.target)} to {num(goal['target'])}{i.unit}")
        if goal.get("weight") is not None:
            parts.append(f"{i.label} weight {num(i.weight)} to {num(goal['weight'])}")
        ch = self._new(agent=agent, purpose="goal", reason=reason[:300], actions=[], summary=parts, risk="high",
                       risk_reason="moves a goal the agents are judged by", goal=goal)
        return self._ask(ch, "A person must approve this.")

    def _ask(self, ch: Change, hint: str) -> dict:
        ch.status = "awaiting_approval"
        self.note(ch.agent, f"Asks a person: {self._short(ch)}", "ask", ch.id)
        return {**ch.view(self.net.tick), "hint": hint}

    def rollback(self, change_id: str, who: str, reason: str) -> dict:
        ch = self.get(change_id)
        if not ch:
            return {"error": f'Unknown change "{change_id}".'}
        if ch.status not in ("verifying", "verified"):
            return {"error": f"{ch.id} is {ch.status}, so there is nothing to undo."}
        keys = {a.key for a in ch.actions}
        for o in self.changes:
            if o.commit_no > ch.commit_no and o.status in ("verifying", "verified") and keys & {a.key for a in o.actions}:
                return {"error": f"{o.id} changed the same setting afterwards. Roll that back first."}
        self._undo(ch, who, reason[:160] or "requested")
        return ch.view(self.net.tick)

    # ---- for people ----
    def approve(self, change_id: str, who: str = "You") -> bool:
        ch = self.get(change_id)
        if not ch or ch.status != "awaiting_approval":
            return False
        self.note(who, f"Approved {ch.id}", "person", ch.id)
        if ch.goal:
            self.set_goal(ch.goal, who)
            ch.status = "applied"
        else:
            self._commit(ch)
        return True

    def decline(self, change_id: str, who: str = "You") -> bool:
        ch = self.get(change_id)
        if not ch or ch.status != "awaiting_approval":
            return False
        ch.status = "declined"
        self.note(who, f"Declined {ch.id}", "person", ch.id)
        return True

    def check_goal(self, goal: dict) -> str | None:
        i = next((i for i in self.net.intents if i.id == goal.get("intent")), None)
        target, weight = goal.get("target"), goal.get("weight")
        if not i:
            return f"Unknown intent. Use one of: {', '.join(i.id for i in self.net.intents)}."
        if target is None and weight is None:
            return "Give a target, a weight, or both."
        low, high = {"energy": (1, 40), "mobility": (0.5, 20)}.get(i.id, (50, 100))
        if target is not None and not low <= target <= high:
            return f"Target for {i.id} must be {low} to {high}."
        if weight is not None and not 0 <= weight <= 5:
            return "Weight must be 0 to 5."
        if weight is not None and weight + sum(x.weight for x in self.net.intents if x is not i) <= 0:
            return "At least one intent needs a weight above 0."
        return None

    def set_goal(self, goal: dict, who: str = "You") -> str | None:
        if error := self.check_goal(goal):
            return error
        i = next(i for i in self.net.intents if i.id == goal["intent"])
        if goal.get("target") is not None:
            i.target = goal["target"]
        if goal.get("weight") is not None:
            i.weight = goal["weight"]
        self.note(who, f"Goal: {i.label} {'at least' if i.op == '>=' else 'at most'} {num(i.target)}{i.unit}, weight {num(i.weight)}", "person")
        return None

    # ---- closed loop ----
    def _commit(self, ch: Change) -> None:
        n = self.net
        if errors := act.check_all(n, ch.actions):       # the network may have moved on while a person decided
            ch.status, ch.why = "expired", errors[0]
            self.note("Guardrail", f"{ch.id} no longer fits the network: {errors[0]}", "blocked", ch.id)
            return
        if n.tick - ch.created > 1:
            ch.sim = simulate(n, ch.actions)
        ch.before = act.snapshot(n, ch.actions)
        for a in ch.actions:
            act.apply(n, a)
        self._commits += 1
        ch.applied, ch.commit_no, ch.status = n.tick, self._commits, "verifying"
        priority = SON[ch.purpose].priority if ch.purpose in SON else 2
        for a in ch.actions:
            self.leases[a.key] = Lease(ch.agent, ch.id, n.tick + LEASE_TICKS, priority)
        self.note(ch.agent, self._short(ch), "apply", ch.id)

    def _undo(self, ch: Change, who: str, why: str) -> None:
        act.restore(self.net, ch.actions, ch.before)
        ch.status, ch.why = "rolled_back", why
        self.note(who, f"Rolled back {ch.id}: {why}", "undo", ch.id)

    def verify(self) -> None:
        """Compare what happened with what the twin expected without the change. A drop alone is not proof,
        since traffic moves too, so the twin must also agree that undoing helps."""
        n = self.net
        for ch in self.changes:
            if ch.status == "awaiting_approval" and n.tick - ch.created > APPROVAL_TICKS:
                ch.status, ch.why = "expired", "No answer in 10 minutes of network time"
            if ch.status != "verifying" or n.tick < ch.applied + VERIFY_TICKS:
                continue
            now = n.recent(3)
            ch.measured = {k: num(v) for k, v in now.items()}
            ch.measured_delta = round(n.score(now)["objective"] - n.score(ch.sim["without_change"])["objective"], 2)
            overlapped = any(o.commit_no > ch.commit_no and ch.applied < o.applied <= ch.applied + VERIFY_TICKS for o in self.changes)
            repair = ch.purpose in ("self_configuration", "mobility_robustness")
            if ch.measured_delta < -4 and not overlapped and not repair and undo_gain(n, ch.actions, ch.before) > 0.5:
                self._undo(ch, "Guardrail", "network got worse, and undoing helps")
            else:
                ch.status = "verified"
