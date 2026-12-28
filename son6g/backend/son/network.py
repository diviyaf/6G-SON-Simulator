"""The simulated network: cells, moving users, traffic, handovers, KPIs, goals and scenarios."""
from __future__ import annotations

import copy
import math
from collections import deque
from dataclasses import dataclass, field, replace

import numpy as np

from .radio import HALF_M, LAYERS, TICK_S, GeometryCache, compute_geometry, received_power, sinr_db

SERVICES = ("immersive", "broadband", "machines")
SERVICE_MBPS = np.array([60.0, 16.0, 2.0])
SERVICE_SCALE = np.array([2.1, 2.1, 1.0])
HOTSPOTS = np.array([[140, 175], [-190, 150], [260, -170], [-130, -270], [30, 390]], float)
WALKER, VEHICLE, CROWD = 0, 1, 2
KPI_KEYS = ("coverage_pct", "served_pct", "immersive_pct", "ho_fail_pct", "ping_pong_pct", "energy_kw",
            "throughput_gbps", "peak_load_pct")


@dataclass
class Cell:
    id: str
    name: str
    layer: str
    site: int
    x: float
    y: float
    azimuth: float
    pci: int                      # physical cell identity
    power: float
    tilt: float
    offset: float = 0.0           # cell individual offset, dB
    hysteresis: float = 3.0       # handover margin, dB
    state: str = "active"         # active, asleep or down
    fault: str | None = None
    neighbors_ready: bool = True
    load: float = 0.3
    demand: float = 0.3           # demand over capacity, may exceed 1
    users: int = 0
    poor_signal: float = 0.0
    ho: float = 1.0
    ho_fail: float = 0.0
    ping_pong: float = 0.0
    born: int | None = None

    @property
    def active(self) -> bool:
        return self.state == "active"


@dataclass
class Intent:
    id: str
    kpi: str
    label: str
    op: str                       # ">=" or "<="
    target: float
    tolerance: float
    weight: float
    unit: str

    def margin(self, kpis: dict) -> float:
        """How far past the target we are. Negative means it is missed."""
        return kpis[self.kpi] - self.target if self.op == ">=" else self.target - kpis[self.kpi]


def default_intents() -> list[Intent]:
    return [
        Intent("coverage", "coverage_pct", "Coverage", ">=", 97, 8, 3, "%"),
        Intent("service", "served_pct", "Users served", ">=", 95, 20, 3, "%"),
        Intent("immersive", "immersive_pct", "Immersive served", ">=", 90, 30, 2, "%"),
        Intent("mobility", "ho_fail_pct", "Handover failures", "<=", 3, 9, 2, "%"),
        Intent("energy", "energy_kw", "Power draw", "<=", 14, 8, 1, " kW"),
    ]


@dataclass
class Users:
    """Structure of arrays, one entry per user."""
    service: np.ndarray
    kind: np.ndarray
    x: np.ndarray
    y: np.ndarray
    home_x: np.ndarray
    home_y: np.ndarray
    speed: np.ndarray             # km/h
    heading: np.ndarray
    road: np.ndarray
    forward: np.ndarray
    indoor_loss: np.ndarray
    cell: np.ndarray
    served: np.ndarray            # share of the wanted rate that is delivered, 0 to 1

    def __len__(self) -> int:
        return len(self.x)

    def copy(self) -> "Users":
        return Users(*(getattr(self, f).copy() for f in self.__dataclass_fields__))

    def extend(self, other: "Users") -> "Users":
        return Users(*(np.concatenate([getattr(self, f), getattr(other, f)]) for f in self.__dataclass_fields__))


def _road_y(road: np.ndarray, x: np.ndarray) -> np.ndarray:
    return np.where(road == 0, -90 + 0.25 * x, 260 - 0.5 * x)


def make_users(rng: np.random.Generator, n: int, at: tuple[float, float] | None = None) -> Users:
    service = np.searchsorted([0.18, 0.75], rng.random(n), side="right")
    angle, radius = rng.random(n) * 2 * math.pi, np.sqrt(rng.random(n))
    if at:
        kind = np.full(n, CROWD)
        x, y = at[0] + 85 * radius * np.cos(angle), at[1] + 85 * radius * np.sin(angle)
    else:
        kind = np.where(rng.random(n) < 0.3, VEHICLE, WALKER)
        spot = HOTSPOTS[rng.integers(0, len(HOTSPOTS), n)] + rng.uniform(-90, 90, (n, 2))
        wide = np.stack([700 * radius * np.cos(angle), 700 * radius * np.sin(angle)], 1)
        xy = np.where(rng.random((n, 1)) < 0.45, spot, wide)
        x, y = xy[:, 0].copy(), xy[:, 1].copy()
    car = kind == VEHICLE
    road = np.where(rng.random(n) < 0.5, 0, 1)
    x = np.where(car, rng.uniform(-680, 680, n), x)
    y = np.where(car, _road_y(road, x), y)
    return Users(service, kind, x, y, x.copy(), y.copy(), np.where(car, rng.uniform(30, 70, n), 3.0),
                 rng.random(n) * 2 * math.pi, road, np.where(rng.random(n) < 0.5, 1.0, -1.0),
                 np.where(car, 9.0, np.where(rng.random(n) < 0.55, 24.0, 0.0)), np.full(n, -1), np.ones(n))


_geometry = GeometryCache()


class Network:
    """State plus physics. It knows nothing about agents: change control lives in control.py."""

    def __init__(self, seed: int = 7):
        self.seed = seed
        self.tick = 0
        self.is_twin = False
        self.move_rng = np.random.default_rng([seed, 1])
        self.radio_rng = np.random.default_rng([seed, 2])
        self.path_key: int = hash((seed, "path"))   # identifies the users' movement so far, for the geometry cache
        self.demand_scale = self.demand_goal = 1.0
        self.intents = default_intents()
        self.scenario = "steady"
        self.cells = self._build_cells()
        self.users = make_users(self.move_rng, 340)
        self.kpis: dict[str, float] = {}
        self.history: deque = deque(maxlen=240)
        for _ in range(12):       # settle the loads
            self.step()
        self.tick = 0
        self.history.clear()

    @staticmethod
    def _build_cells() -> list[Cell]:
        cells = []
        for s, name in enumerate(["Central", "East", "Northeast", "Northwest", "West", "Southwest", "Southeast"]):
            a = (s - 1) * math.pi / 3
            x, y = (500 * math.cos(a), 500 * math.sin(a)) if s else (0.0, 0.0)
            for k in range(3):
                cells.append(Cell(f"M{s + 1}{'ABC'[k]}", f"{name} {'ABC'[k]}", "macro", s, round(x), round(y),
                                  30 + 120 * k, 100 + 3 * s + k, power=49, tilt=7))
        for i, ((x, y), name) in enumerate(zip(HOTSPOTS, ["Station", "Market", "Arena", "Campus", "Harbour"])):
            cells.append(Cell(f"S{i + 1}", name, "small", 10 + i, float(x), float(y), 0, 200 + i, power=37, tilt=0))
        return cells

    def cell(self, cell_id: str) -> Cell | None:
        return next((c for c in self.cells if c.id == cell_id), None)

    def clone(self, twin: bool = False) -> "Network":
        n = copy.copy(self)
        n.cells = [replace(c) for c in self.cells]
        n.users = self.users.copy()
        n.intents = [replace(i) for i in self.intents]
        n.move_rng, n.radio_rng = copy.deepcopy(self.move_rng), copy.deepcopy(self.radio_rng)
        n.kpis = dict(self.kpis)
        n.history = deque(self.history, maxlen=240)
        if twin:
            n.is_twin = True
            n.history = deque(maxlen=240)
            n.radio_rng = np.random.default_rng([self.seed, 3, self.tick])   # its luck differs from the live network's
        return n

    # ---- one tick ----
    def _move_users(self) -> None:
        u, car = self.users, self.users.kind == VEHICLE
        turn = (self.move_rng.random(len(u)) - 0.5) * 1.5
        x = u.x + u.forward * u.speed / 3.6 * TICK_S * 0.9
        u.forward = np.where(car & (np.abs(x) > 690), -u.forward, u.forward)
        x = np.clip(x, -690, 690)
        u.heading = u.heading + turn
        wx, wy = u.x + 7 * np.cos(u.heading), u.y + 7 * np.sin(u.heading)
        far = np.hypot(wx - u.home_x, wy - u.home_y) > np.where(u.kind == CROWD, 30, 70)
        u.heading = np.where(far, np.arctan2(u.home_y - wy, u.home_x - wx), u.heading)
        u.x, u.y = np.where(car, x, wx), np.where(car, _road_y(u.road, x), wy)
        self.path_key = hash((self.path_key, len(u), len(self.cells)))

    def pci_conflicts(self) -> list[tuple[str, str]]:
        """Pairs of active cells within earshot of each other that share a physical cell identity."""
        c = self.cells
        return [(a.id, b.id) for i, a in enumerate(c) for b in c[i + 1:]
                if a.pci == b.pci and a.active and b.active and math.hypot(a.x - b.x, a.y - b.y) < 900]

    def step(self) -> dict[str, float]:
        self.tick += 1
        self.demand_scale += float(np.clip(self.demand_goal - self.demand_scale, -0.12, 0.12))
        self._move_users()
        cells, u, n, m = self.cells, self.users, len(self.users), len(self.cells)
        rows = np.arange(n)
        g = _geometry.get(self.path_key, lambda: compute_geometry(cells, u.x, u.y, u.indoor_loss))
        rx = received_power(cells, g, self.is_twin)
        on = np.array([c.active for c in cells])
        ready = np.array([c.neighbors_ready for c in cells])
        offset = np.array([c.offset for c in cells])
        hyst = np.array([c.hysteresis for c in cells])

        # Cell choice. A cell without neighbour relations keeps its users but is handed no new ones.
        allowed = on & (ready | (u.cell[:, None] == np.arange(m)))
        metric = np.where(allowed, rx + offset, -np.inf)
        best = metric.argmax(1)
        reach = np.isfinite(metric[rows, best])
        lost = (u.cell < 0) | ~on[u.cell]
        serving = np.where(lost, best, u.cell)
        noise, luck = self.radio_rng.standard_normal(n) * 0.8, self.radio_rng.random((n, 3))
        handover = reach & ~lost & (best != serving) & (
            metric[rows, best] > rx[rows, serving] + offset[serving] + hyst[serving] + noise)

        # Statistical handover model: a high margin is late at speed, a low margin bounces.
        clash = np.zeros(m, bool)
        for pair in self.pci_conflicts():
            for j, c in enumerate(cells):
                clash[j] |= c.id in pair
        h = hyst[serving]
        late = np.clip((h - 3) * 0.05, 0, 0.4) * np.where(u.speed > 20, 1.4, 0.35)
        fail = luck[:, 0] < 0.012 + late + 0.32 * (clash[serving] | clash[best])
        bounce = luck[:, 1] < 0.5 * np.exp(-h / 1.6)
        fails = fail.astype(float) + (bounce & (luck[:, 2] < 0.12))
        count = lambda w: np.bincount(serving, weights=w * handover, minlength=m)
        ho, ho_fail, ping = count(np.ones(n)), count(fails), count(bounce.astype(float))
        serving = np.where(handover, best, serving)

        # Rates and loads
        sinr = sinr_db(cells, rx, serving)
        ok = reach & (sinr >= -1)
        streams = np.array([LAYERS[c.layer].streams for c in cells])
        mhz = np.array([LAYERS[c.layer].mhz for c in cells])
        efficiency = np.minimum(7.4, 0.72 * np.log2(1 + 10 ** (sinr / 10))) * streams[serving]
        want = SERVICE_MBPS[u.service] * SERVICE_SCALE[u.service] * self.demand_scale
        need = np.where(ok, np.minimum(0.5, want / np.maximum(1e-9, efficiency * mhz[serving] * 0.8)), 0.02) * reach
        demand = np.bincount(serving, weights=need, minlength=m)
        users = np.bincount(serving, weights=reach.astype(float), minlength=m)
        poor = np.bincount(serving, weights=(reach & ~ok).astype(float), minlength=m)
        u.served = np.where(ok, np.minimum(1, 1 / np.maximum(1e-6, demand[serving])), 0.0)
        u.cell = np.where(reach, serving, -1)

        energy = 0.0
        for j, c in enumerate(cells):
            c.demand = float(demand[j]) if on[j] else 0.0
            c.load = 0.5 * c.load + 0.5 * min(1.0, c.demand) if on[j] else 0.0
            c.users, c.poor_signal = int(users[j]), float(poor[j] / users[j]) if users[j] else 0.0
            c.ho, c.ho_fail, c.ping_pong = 0.85 * c.ho + ho[j], 0.85 * c.ho_fail + ho_fail[j], 0.85 * c.ping_pong + ping[j]
            energy += self._cell_power(c)
        good, imm = u.served >= 0.9, u.service == 0
        total_ho = max(8.0, sum(c.ho for c in cells))
        self.kpis = dict(zip(KPI_KEYS, map(float, (
            100 * ok.mean(), 100 * good.mean(), 100 * good[imm].mean() if imm.any() else 100.0,
            100 * sum(c.ho_fail for c in cells) / total_ho, 100 * sum(c.ping_pong for c in cells) / total_ho, energy,
            (u.served * want).sum() / 1000, 100 * max(min(1.5, c.demand) for c in cells)))))
        self.history.append({"t": self.tick, **self.kpis, "health": self.score(self.kpis)["health"]})
        return self.kpis

    @staticmethod
    def _cell_power(c: Cell) -> float:
        macro = c.layer == "macro"
        if c.state == "down":
            return 0.0
        if c.state == "asleep":
            return 0.06 if macro else 0.02
        idle, dynamic, nominal = (0.42, 0.75, 49) if macro else (0.16, 0.30, 37)
        return idle + dynamic * c.load * 10 ** ((c.power - nominal) / 10)

    # ---- goals ----
    def score(self, kpis: dict) -> dict:
        """health is 0 to 100 against the goals. objective also rewards going past them, and guides planning."""
        health = objective = weight = 0.0
        breaches = []
        for i in self.intents:
            over = i.margin(kpis)
            a = max(-1.0, 1 + min(0.0, over) / i.tolerance)
            health += i.weight * max(0.0, a)
            objective += i.weight * (a + 0.12 * min(1.0, max(0.0, over / i.tolerance)))
            weight += i.weight
            if over < 0 and i.weight > 0:
                breaches.append(i.id)
        return {"health": 100 * health / weight, "objective": 100 * objective / weight, "breaches": breaches}

    def recent(self, k: int = 3) -> dict[str, float]:
        """A short average, so that decisions do not chase noise."""
        h = list(self.history)[-k:]
        return {key: sum(x[key] for x in h) / len(h) for key in KPI_KEYS} if h else dict(self.kpis)

    # ---- drawing ----
    def signal_map(self, size: int = 64) -> np.ndarray:
        """SINR on a square grid, row by row from the north-west corner."""
        axis = ((np.arange(size) + 0.5) / size * 2 - 1) * HALF_M
        gx, gy = np.meshgrid(axis, -axis)
        x, y = gx.ravel(), gy.ravel()
        g = _maps.get((size, len(self.cells)), lambda: compute_geometry(self.cells, x, y, 0.0))
        on = np.array([c.active for c in self.cells])
        if not on.any():
            return np.full(size * size, -20.0)
        rx = received_power(self.cells, g)
        best = np.where(on, rx + np.array([c.offset for c in self.cells]), -np.inf).argmax(1)
        return sinr_db(self.cells, rx, best)


_maps = GeometryCache(4)


# ---- scenarios ----
def _outage(n: Network) -> None:
    c = n.cell("M1A")
    c.state, c.fault, c.load = "down", "hardware", 0.0


def _crowd(n: Network) -> None:
    n.users = n.users.extend(make_users(n.move_rng, 70, (330, -40)))


def _night(n: Network) -> None:
    n.demand_goal = 0.1
    next(i for i in n.intents if i.id == "energy").target = 7


def _new_site(n: Network) -> None:
    n.cells.append(Cell("S6", "Riverside", "small", 16, -330, 60, 0, n.cell("M5A").pci, power=37, tilt=0,
                        neighbors_ready=False, load=0.0, born=n.tick))


def _bad_config(n: Network) -> None:
    for cell_id in ("M1B", "M2C", "M4C", "M5A", "M1C", "M3C"):
        n.cell(cell_id).hysteresis = 8.5
    n.cell("M7A").tilt = 15


SCENARIOS = {
    "steady": ("Steady day", "Normal busy-hour traffic, nothing broken.", lambda n: None),
    "outage": ("Radio failure", "Hardware fault takes one central sector off air.", _outage),
    "crowd": ("Arena event", "70 extra people arrive around the arena.", _crowd),
    "night": ("Night", "Demand falls to a tenth and the power target drops to 7 kW.", _night),
    "newsite": ("New cell", "A cell is switched on with a clashing identity and no neighbours.", _new_site),
    "badconfig": ("Bad config push", "Six cells get wrong handover margins, and one is tilted into the ground.", _bad_config),
}


def inject(n: Network, scenario: str) -> str:
    _, text, run = SCENARIOS[scenario]
    run(n)
    n.scenario = scenario
    n.path_key = hash((n.path_key, hash(scenario)))
    return text
