"""What can be changed on a cell, within which limits, and how risky it is."""
from __future__ import annotations

from dataclasses import dataclass, replace

from .network import Cell, Network


@dataclass(frozen=True)
class ActionSpec:
    does: str
    field: str | None = None
    low: float = 0
    high: float = 0
    step: float | None = None
    unit: str = ""
    word: str = ""

    @property
    def setting(self) -> str:
        return self.field or "state"


ACTIONS: dict[str, ActionSpec] = {
    "set_tilt": ActionSpec("Electrical down-tilt. Lower reaches further, higher concentrates near the site.", "tilt", 0, 15, 5, "deg", "tilt"),
    "set_power": ActionSpec("Transmit power.", "power", 34, 52, 3, "dBm", "power"),
    "set_offset": ActionSpec("Cell individual offset. Positive attracts users, negative pushes them to neighbours.", "offset", -9, 9, 6, "dB", "offset"),
    "set_hysteresis": ActionSpec("Handover margin. High is late at speed, low bounces between cells.", "hysteresis", 0.5, 9, 9, "dB", "hysteresis"),
    "set_pci": ActionSpec("Change the physical cell identity.", "pci", 0, 1007, None, "", "cell identity"),
    "sleep_cell": ActionSpec("Put the radio in deep sleep to save power."),
    "wake_cell": ActionSpec("Wake a sleeping cell."),
    "restart_cell": ActionSpec("Restart the cell software. Clears software faults, not hardware faults."),
    "discover_neighbors": ActionSpec("Run automatic neighbour discovery so that users can be handed to this cell."),
}


@dataclass(frozen=True)
class Action:
    type: str
    cell: str
    value: float | None = None

    @property
    def key(self) -> str:
        return f"{self.cell}/{'neighbors' if self.type == 'discover_neighbors' else ACTIONS[self.type].setting}"

    def as_dict(self) -> dict:
        d = {"type": self.type, "cell": self.cell}
        return d if self.value is None else {**d, "value": self.value}


def num(v: float) -> float | int:
    v = round(float(v), 1)
    return int(v) if v == int(v) else v


def check(n: Network, a: Action) -> str | None:
    """A reason the action is not allowed, written so that an agent can fix the call. None if it is fine."""
    spec = ACTIONS.get(a.type)
    if not spec:
        return f'Unknown action type "{a.type}". Use one of: {", ".join(ACTIONS)}.'
    c = n.cell(a.cell)
    if not c:
        return f'Unknown cell "{a.cell}". Call list_cells for valid ids.'
    if spec.field:
        unit = f" {spec.unit}" if spec.unit else ""
        if a.value is None:
            return f'{a.type} on {a.cell} needs a numeric "value"{" in" + unit if unit else ""}.'
        if a.type == "set_tilt" and c.layer == "small":
            return f"{a.cell} is a small cell with no tilt control."
        if a.type == "set_pci" and a.value != int(a.value):
            return f"set_pci on {a.cell} needs a whole number."
        if not spec.low <= a.value <= spec.high:       # also refuses NaN
            return f"{a.type} on {a.cell}: {a.value} is outside {num(spec.low)} to {num(spec.high)}{unit}."
        now = getattr(c, spec.field)
        if spec.step and abs(a.value - now) > spec.step + 1e-9:
            return f"{a.type} on {a.cell}: one change may move at most {num(spec.step)}{unit} (now {num(now)}). Go in stages."
    if a.type == "sleep_cell" and c.state != "active":
        return f"{a.cell} is {c.state}, so it cannot be put to sleep."
    if a.type == "wake_cell" and c.state != "asleep":
        return f"{a.cell} is {c.state}, not asleep."
    return None


def check_all(n: Network, actions: list[Action]) -> list[str]:
    errors = [e for a in actions if (e := check(n, a))]
    keys = [a.key for a in actions if a.type in ACTIONS]
    if len(set(keys)) < len(keys):
        errors.append("Two actions change the same setting on the same cell. Keep one of them.")
    return errors


def apply(n: Network, a: Action) -> None:
    c, spec = n.cell(a.cell), ACTIONS[a.type]
    if spec.field:
        setattr(c, spec.field, int(a.value) if spec.field == "pci" else float(a.value))
    elif a.type == "sleep_cell":
        c.state, c.load = "asleep", 0.0
    elif a.type == "wake_cell":
        c.state = "active"
    elif a.type == "discover_neighbors":
        c.neighbors_ready = True
    elif a.type == "restart_cell" and c.fault == "software":
        c.fault, c.state = None, "active"


def snapshot(n: Network, actions: list[Action]) -> dict[str, Cell]:
    return {a.cell: replace(n.cell(a.cell)) for a in actions}


def restore(n: Network, actions: list[Action], before: dict[str, Cell]) -> None:
    """Put back only the settings these actions touched, so another agent's work on the same cell survives."""
    for a in actions:
        c, old, spec = n.cell(a.cell), before[a.cell], ACTIONS[a.type]
        if spec.field:
            setattr(c, spec.field, getattr(old, spec.field))
        elif a.type == "discover_neighbors":
            c.neighbors_ready = old.neighbors_ready
        elif a.type in ("sleep_cell", "wake_cell") and c.state != "down":
            c.state = old.state


def describe(n: Network, a: Action) -> str:
    spec, c = ACTIONS[a.type], n.cell(a.cell)
    if spec.field:
        return f"{a.cell} {spec.word} {num(getattr(c, spec.field))} to {num(a.value)}{' ' + spec.unit if spec.unit else ''}"
    return {"sleep_cell": f"Sleep {a.cell}", "wake_cell": f"Wake {a.cell}", "restart_cell": f"Restart {a.cell}",
            "discover_neighbors": f"Discover neighbours for {a.cell}"}[a.type]


def risk(n: Network, actions: list[Action]) -> tuple[str, str]:
    cells = {a.cell for a in actions}
    if any(a.type == "restart_cell" and n.cell(a.cell).active for a in actions):
        return "high", "restarts a working cell"
    if any(a.type == "sleep_cell" and n.cell(a.cell).layer == "macro" for a in actions):
        return "high", "switches off a macro cell"
    if len(cells) > 5:
        return "high", f"touches {len(cells)} cells"
    if len(cells) > 2 or any(a.type in ("set_pci", "sleep_cell", "restart_cell") for a in actions):
        return "medium", "limited, reversible change"
    return "low", "small, reversible change"
