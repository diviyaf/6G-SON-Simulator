"""Issue detection and the six self-organizing functions.

A function is a planner. It searches options in the twin and returns actions. It never changes the network."""
from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field

from .actions import ACTIONS, Action, check_all, num
from .network import Cell, Network
from .twin import forecast, simulate


@dataclass
class Issue:
    severity: str
    type: str
    cells: list[str]
    headline: str
    likely_cause: str
    son_function: str

    @property
    def id(self) -> str:
        return f"{self.type}:{'+'.join(self.cells[:2])}"

    def as_dict(self) -> dict:
        return {"id": self.id, **self.__dict__}


@dataclass
class PlanContext:
    guarded: bool = False
    pending_cells: set[str] = field(default_factory=set)   # already in a request that a person is looking at


@dataclass
class Plan:
    actions: list[Action]
    sim: dict | None = None


@dataclass(frozen=True)
class SonFunction:
    does: str
    priority: int
    plan: Callable[[Network, str | None, PlanContext], Plan | None]
    always_worth_doing: bool = False
    min_gain: float = 0.8
    takes_cell: bool = False


SEVERITY = {"critical": 0, "major": 1, "minor": 2}


def find_issues(n: Network) -> list[Issue]:
    out: list[Issue] = []
    add = lambda *a: out.append(Issue(*a))
    for c in n.cells:
        if c.state == "down":
            add("critical", "cell_down", [c.id], f"{c.name} is off air",
                "Software hang: a restart should clear it" if c.fault == "software" else
                "Radio hardware fault: needs a site visit, so compensate with neighbours", "self_healing")
    for a, b in n.pci_conflicts():
        add("major", "identity_conflict", [a, b], f"{a} and {b} share a cell identity",
            "Both cells use the same PCI within earshot, so handovers go to the wrong one", "self_configuration")
    for c in filter(lambda c: c.active, n.cells):
        if not c.neighbors_ready:
            add("major", "missing_neighbors", [c.id], f"{c.name} is on air but takes no traffic", "It has no neighbour relations yet", "self_configuration")
        if c.demand > 0.98:
            add("major", "overload", [c.id], f"{c.name} is asked for {c.demand:.0%} of its capacity", "More demand than this cell can carry", "load_balancing")
        if (c.poor_signal > 0.22 and c.users >= 8) or (c.tilt > 12 and c.poor_signal > 0.1):
            steep = c.tilt > 10
            add("major" if steep else "minor", "weak_coverage", [c.id], f"{c.poor_signal:.0%} of users on {c.name} have a poor signal",
                f"Tilt is {num(c.tilt)} deg, so the beam lands too close to the site" if steep else "Users at the cell edge or behind walls", "coverage_optimization")
        fail, bounce = c.ho_fail / max(3, c.ho), c.ping_pong / max(3, c.ho)
        if c.hysteresis >= 5 and fail > 0.06:
            add("major", "late_handover", [c.id], f"{fail:.0%} of handovers out of {c.name} fail", f"Hysteresis is {num(c.hysteresis)} dB: fast users leave too late", "mobility_robustness")
        if c.hysteresis < 1.5 and bounce > 0.15:
            add("minor", "ping_pong", [c.id], f"Users bounce between {c.name} and its neighbours", f"Hysteresis is only {num(c.hysteresis)} dB", "mobility_robustness")
    idle = [c for c in n.cells if can_sleep(n, c, PlanContext())]
    energy = next(i for i in n.intents if i.id == "energy")
    if idle and n.kpis["energy_kw"] > 0.6 * energy.target:
        add("minor", "idle_capacity", [c.id for c in idle], f"{len(idle)} {'cells are' if len(idle) > 1 else 'cell is'} nearly idle",
            "Demand is low enough for neighbours to carry these users", "energy_saving")
    return sorted(out, key=lambda i: SEVERITY[i.severity])


# ---- helpers ----
def can_sleep(n: Network, c: Cell, ctx: PlanContext) -> bool:
    settled = c.born is None or n.tick - c.born >= 60
    return c.active and c.neighbors_ready and c.load < 0.16 and settled and c.id not in ctx.pending_cells


def move(kind: str, c: Cell, value: float) -> list[Action]:
    """An action toward a value, held within limits and step size. Empty if nothing would change."""
    spec, now = ACTIONS[kind], getattr(c, ACTIONS[kind].field)
    value = min(spec.high, max(spec.low, min(now + spec.step, max(now - spec.step, value))))
    return [] if abs(value - now) < 0.05 else [Action(kind, c.id, round(value, 1))]


def nearest(n: Network, c: Cell, k: int, keep: Callable[[Cell], bool]) -> list[Cell]:
    return sorted((x for x in n.cells if x.id != c.id and keep(x)), key=lambda x: math.hypot(x.x - c.x, x.y - c.y))[:k]


def best_of(n: Network, options: list[list[Action]]) -> Plan | None:
    before, best = forecast(n), None
    for actions in options:
        if not actions or check_all(n, actions):
            continue
        sim = simulate(n, actions, before=before)
        if not sim["harm"] and (best is None or sim["objective_delta"] > best.sim["objective_delta"]):
            best = Plan(actions, sim)
    return best


# ---- planners ----
def plan_healing(n: Network, cell_id: str | None, ctx: PlanContext) -> Plan | None:
    c = (n.cell(cell_id) if cell_id else None) or next((c for c in n.cells if c.state == "down"), None)
    if not c or c.state != "down":
        return None
    if c.fault == "software":
        return Plan([Action("restart_cell", c.id)])
    reach = 170 if c.layer == "macro" else 0           # aim at the middle of the hole, not at the dead site
    hx, hy = c.x + reach * math.cos(math.radians(c.azimuth)), c.y + reach * math.sin(math.radians(c.azimuth))

    def distance(x: Cell) -> float:
        off = abs((math.degrees(math.atan2(hy - x.y, hx - x.x)) - x.azimuth + 540) % 360 - 180)
        return math.hypot(x.x - hx, x.y - hy) + 2.2 * off
    helpers = sorted((x for x in n.cells if x.active and x.layer == "macro"), key=distance)
    wake = [Action("wake_cell", x.id) for x in n.cells if x.state == "asleep" and math.hypot(x.x - hx, x.y - hy) < 420][:2]
    options = [wake] + [
        wake + [a for x in helpers[:k] for a in move("set_tilt", x, x.tilt + tilt) + (move("set_power", x, x.power + power) if power else [])]
        for k in (1, 2, 3, 4) for tilt, power in ((-2, 0), (-2, 3), (-3.5, 3), (0, 3), (2, 3))]
    return best_of(n, options)


def plan_configuration(n: Network, cell_id: str | None, ctx: PlanContext) -> Plan | None:
    used, actions, renamed = {c.pci for c in n.cells}, [], set()
    for _, b in n.pci_conflicts():
        if b not in renamed:
            pci = next(p for p in range(300, 1008) if p not in used)
            used.add(pci)
            renamed.add(b)
            actions.append(Action("set_pci", b, pci))
    actions += [Action("discover_neighbors", c.id) for c in n.cells if c.active and not c.neighbors_ready]
    return Plan(actions) if actions else None


def plan_balancing(n: Network, cell_id: str | None, ctx: PlanContext) -> Plan | None:
    c = (n.cell(cell_id) if cell_id else None) or max(n.cells, key=lambda c: c.demand)
    if not c.active:
        return None
    room = nearest(n, c, 6, lambda x: x.active and x.demand < 0.8)
    small = nearest(n, c, 2, lambda x: x.active and x.layer == "small" and x.demand < 0.7)
    wake = [Action("wake_cell", x.id) for x in nearest(n, c, 3, lambda x: x.state == "asleep")]
    options = [(move("set_offset", c, c.offset - d) if d else []) + [a for x in room[:k] for a in move("set_offset", x, x.offset + max(2, d / 2))]
               for k in (0, 1, 2, 4) for d in (0, 2, 4, 6) if k or d]
    options += [[a for x in small for a in move("set_offset", x, x.offset + d) + move("set_power", x, x.power + 3)] for d in (3, 6)]
    if wake:
        options += [wake[:1], wake, wake + move("set_offset", c, c.offset - 3)]
    return best_of(n, options)


def plan_mobility(n: Network, cell_id: str | None, ctx: PlanContext) -> Plan | None:
    bad = [c for c in n.cells if c.active and (c.hysteresis >= 5 or c.hysteresis < 1.5)][:5]
    return Plan([Action("set_hysteresis", c.id, 3) for c in bad]) if bad else None


def plan_coverage(n: Network, cell_id: str | None, ctx: PlanContext) -> Plan | None:
    c = (n.cell(cell_id) if cell_id else None) or max((c for c in n.cells if c.active), key=lambda c: c.poor_signal * c.users, default=None)
    if not c or not c.active or c.layer != "macro":
        return None
    tilts = [t for d in (-5, -3, -1.5, 1.5, 3) if (t := move("set_tilt", c, c.tilt + d))]
    return best_of(n, tilts + [t + move("set_power", c, c.power + 2) for t in tilts])


def plan_energy(n: Network, cell_id: str | None, ctx: PlanContext) -> Plan | None:
    idle = sorted((c for c in n.cells if can_sleep(n, c, ctx)), key=lambda c: c.load * c.users)
    if ctx.guarded:            # macro cells need a person, so use the ones that do not first
        idle = [c for c in idle if c.layer == "small"] or idle
    sleep = lambda cells: [Action("sleep_cell", c.id) for c in cells]
    return best_of(n, [sleep([c]) for c in idle[:5]] + [sleep(idle[:k]) for k in (2, 3) if len(idle) >= k])


SON: dict[str, SonFunction] = {
    "self_healing": SonFunction("Restart a hung cell, or cover for a dead one by re-aiming and boosting its neighbours.", 5, plan_healing, min_gain=0.05, takes_cell=True),
    "self_configuration": SonFunction("Bring a new or mis-planned cell into service: conflict-free identity and neighbour relations.", 4, plan_configuration, always_worth_doing=True),
    "load_balancing": SonFunction("Move users from a crowded cell to neighbours with room, waking capacity if needed.", 3, plan_balancing, takes_cell=True),
    "mobility_robustness": SonFunction("Tune handover margins where handovers fail or bounce.", 3, plan_mobility, always_worth_doing=True),
    "coverage_optimization": SonFunction("Re-aim a cell whose users have a poor signal.", 3, plan_coverage, takes_cell=True),
    "energy_saving": SonFunction("Sleep nearly idle cells when neighbours can carry their users.", 1, plan_energy, min_gain=0.15),
}
