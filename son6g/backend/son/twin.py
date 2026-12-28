"""Digital twin: replay the same near future with and without a change.

The twin's radio map is wrong by a few dB and its random draws differ from the live network, on purpose.
A forecast is useful, not perfect."""
from __future__ import annotations

from .actions import Action, apply, num, restore
from .network import Network
from .radio import TICK_S

HARM_LIMITS = {"coverage": 1, "service": 2, "immersive": 4, "mobility": 2, "energy": float("inf")}
HORIZON = 5


def _run(t: Network, horizon: int) -> dict:
    for _ in range(horizon):
        t.step()
    return t.recent(3)


def forecast(n: Network, horizon: int = HORIZON) -> dict:
    return _run(n.clone(twin=True), horizon)


def simulate(n: Network, actions: list[Action], horizon: int = HORIZON, before: dict | None = None) -> dict:
    before = before or forecast(n, horizon)
    t = n.clone(twin=True)
    for a in actions:
        apply(t, a)
    after = _run(t, horizon)
    harm = []
    for i in n.intents:
        if i.margin(after) < 0 and i.margin(after) - i.margin(before) < -HARM_LIMITS[i.id]:
            harm.append(f"{i.label} would move from {num(before[i.kpi])} to {num(after[i.kpi])}{i.unit}, past its target of {num(i.target)}")
    return {
        "horizon_s": horizon * TICK_S,
        "without_change": {k: num(v) for k, v in before.items()},
        "with_change": {k: num(v) for k, v in after.items()},
        "delta": {k: num(after[k] - before[k]) for k in after},
        "objective_delta": round(n.score(after)["objective"] - n.score(before)["objective"], 2),
        "harm": harm,
    }


def undo_gain(n: Network, actions: list[Action], before: dict) -> float:
    """Would undoing help from here? Positive means yes."""
    t = n.clone(twin=True)
    restore(t, actions, before)
    return n.score(_run(t, HORIZON))["objective"] - n.score(forecast(n))["objective"]
