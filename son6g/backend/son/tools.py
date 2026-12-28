"""The agent interface. One definition feeds the REST API, the MCP endpoint and the Claude operator."""
from __future__ import annotations

from collections.abc import Callable
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .actions import ACTIONS, Action, check_all, describe, num
from .control import Controller
from .functions import SON, find_issues, nearest
from .network import Cell
from .radio import LAYERS, TICK_S
from .twin import simulate

IntentId = Literal["coverage", "service", "immersive", "mobility", "energy"]
FunctionId = Literal["self_healing", "self_configuration", "load_balancing", "mobility_robustness", "coverage_optimization", "energy_saving"]
ActionType = Literal["set_tilt", "set_power", "set_offset", "set_hysteresis", "set_pci", "sleep_cell", "wake_cell", "restart_cell", "discover_neighbors"]


class Args(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class NoArgs(Args):
    pass


class ActionArg(Args):
    type: ActionType
    cell: str = Field(description="Cell id, such as M1A or S3")
    value: float | None = Field(None, description="New absolute value. Only for set_* actions.")


class ListCells(Args):
    filter: Literal["all", "busy", "idle", "not_active"] = "all"


class InspectCell(Args):
    cell: str


class PlanArgs(Args):
    function: FunctionId
    cell: str | None = Field(None, description="Optional focus cell")


ActionList = Annotated[list[ActionArg], Field(min_length=1, max_length=30)]


class SimulateArgs(Args):
    actions: ActionList


class ProposeArgs(Args):
    actions: ActionList
    reason: str = Field(description="One sentence for the audit log")
    purpose: FunctionId | None = None
    idempotency_key: str | None = Field(None, description="Same key, same change: safe to retry")


class ChangeArgs(Args):
    change: str


class RollbackArgs(Args):
    change: str
    reason: str


class GoalArgs(Args):
    intent: IntentId
    target: float | None = None
    weight: float | None = Field(None, description="0 to 5")
    reason: str


class Tool(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)
    name: str
    group: str
    description: str
    args: type[Args]
    run: Callable
    read_only: bool = True
    example: dict = {}

    def schema_dict(self) -> dict:
        return self.args.model_json_schema()


def to_actions(items: list[ActionArg]) -> list[Action]:
    return [Action(a.type, a.cell, a.value) for a in items]


def cell_row(c: Cell) -> dict:
    return {"id": c.id, "name": c.name, "layer": c.layer, "state": c.state, "load_pct": round(100 * c.demand), "users": c.users, "tilt": num(c.tilt),
            "power": num(c.power), "offset": num(c.offset), "hysteresis": num(c.hysteresis), "pci": c.pci, "neighbors_ready": c.neighbors_ready}


def get_network_brief(ctl: Controller, a: NoArgs, agent: str) -> dict:
    n, k = ctl.net, ctl.net.recent()
    s, issues = n.score(k), find_issues(n)
    states = [c.state for c in n.cells]
    top = issues[0] if issues else None
    step = "Nothing needs doing."
    if top:
        step = f'Call plan_with_son with function "{top.son_function}"' + (f' and cell "{top.cells[0]}"' if SON[top.son_function].takes_cell else "") + "."
    return {
        "time_s": n.tick * TICK_S, "health": num(s["health"]), "autonomy_mode": ctl.mode,
        "intents": [{"id": i.id, "goal": f"{i.kpi} {i.op} {num(i.target)}", "now": num(k[i.kpi]), "met": i.margin(k) >= 0, "weight": num(i.weight)} for i in n.intents],
        "cells": {"total": len(states), **{x: states.count(x) for x in ("active", "asleep", "down")}},
        "top_issues": [{"id": i.id, "severity": i.severity, "headline": i.headline, "son_function": i.son_function} for i in issues[:4]],
        "issues_total": len(issues),
        "changes_in_progress": [{"change": c.id, "status": c.status, "agent": c.agent} for c in ctl.changes if c.status in ("verifying", "awaiting_approval")],
        "next_step": step,
    }


def list_issues(ctl: Controller, a: NoArgs, agent: str) -> dict:
    return {"issues": [i.as_dict() for i in find_issues(ctl.net)]}


def list_cells(ctl: Controller, a: ListCells, agent: str) -> dict:
    keep = {"all": lambda c: True, "busy": lambda c: c.demand > 0.7, "idle": lambda c: c.active and c.load < 0.15, "not_active": lambda c: not c.active}[a.filter]
    return {"cells": [cell_row(c) for c in ctl.net.cells if keep(c)]}


def inspect_cell(ctl: Controller, a: InspectCell, agent: str) -> dict:
    n, c = ctl.net, ctl.net.cell(a.cell)
    if not c:
        return {"error": f'Unknown cell "{a.cell}". Call list_cells for valid ids.'}
    settings = {t: {"now": num(getattr(c, s.field)), "min": num(s.low), "max": num(s.high), "max_step": s.step and num(s.step), "unit": s.unit}
                for t, s in ACTIONS.items() if s.field and not (t == "set_tilt" and c.layer == "small")}
    leases = [{"setting": k.split("/")[1], "agent": l.agent, "for_s": (l.until - n.tick) * TICK_S}
              for k, l in ctl.leases.items() if k.startswith(c.id + "/") and l.until > n.tick]
    return {**cell_row(c), "fault": c.fault, "position_m": [c.x, c.y], "band_ghz": LAYERS[c.layer].ghz, "settings": settings,
            "poor_signal_pct": num(100 * c.poor_signal), "handover_fail_pct": num(100 * c.ho_fail / max(3, c.ho)),
            "neighbors": [{"id": x.id, "state": x.state, "load_pct": round(100 * x.demand)} for x in nearest(n, c, 5, lambda x: True)],
            "issues": [i.headline for i in find_issues(n) if c.id in i.cells], "leases": leases}


def plan_with_son(ctl: Controller, a: PlanArgs, agent: str) -> dict:
    n, f = ctl.net, SON[a.function]
    if a.cell and not n.cell(a.cell):
        return {"error": f'Unknown cell "{a.cell}". Call list_cells for valid ids.'}
    p = f.plan(n, a.cell, ctl.plan_context())
    if not p:
        return {"plan": None, "note": "No option improves the network right now."}
    sim = p.sim or simulate(n, p.actions)
    worth = f.always_worth_doing or sim["objective_delta"] > f.min_gain or any(x.type == "restart_cell" for x in p.actions)
    return {"function": a.function, "actions": [x.as_dict() for x in p.actions], "summary": [describe(n, x) for x in p.actions],
            "forecast": {k: sim[k] for k in ("objective_delta", "delta", "harm")}, "worth_doing": worth,
            "next_step": f'Send these actions to propose_change with purpose "{a.function}".' if worth else "The gain is too small to be worth a change."}


def simulate_change(ctl: Controller, a: SimulateArgs, agent: str) -> dict:
    actions = to_actions(a.actions)
    errors = check_all(ctl.net, actions)
    return {"status": "invalid", "errors": errors} if errors else simulate(ctl.net, actions)


def propose_change(ctl: Controller, a: ProposeArgs, agent: str) -> dict:
    return ctl.propose(to_actions(a.actions), agent, a.purpose or "manual", a.reason, a.idempotency_key)


def get_change(ctl: Controller, a: ChangeArgs, agent: str) -> dict:
    ch = ctl.get(a.change)
    return ch.view(ctl.net.tick) if ch else {"error": f'Unknown change "{a.change}".'}


def rollback_change(ctl: Controller, a: RollbackArgs, agent: str) -> dict:
    return ctl.rollback(a.change, agent, a.reason)


def request_goal_change(ctl: Controller, a: GoalArgs, agent: str) -> dict:
    return ctl.request_goal(agent, a.reason, a.model_dump(exclude={"reason"}))


_ = Tool
TOOLS: dict[str, Tool] = {t.name: t for t in [
    _(name="get_network_brief", group="See", args=NoArgs, run=get_network_brief,
      description="Start here. One compact picture: health, each intent against its target, top issues, changes in progress and what to do next."),
    _(name="list_issues", group="See", args=NoArgs, run=list_issues,
      description="Every open issue, worst first, with the cells involved, the likely cause and the SON function that handles it."),
    _(name="list_cells", group="See", args=ListCells, run=list_cells, example={"filter": "busy"},
      description="Cells with state, load and settings. Filter to keep the answer short."),
    _(name="inspect_cell", group="See", args=InspectCell, run=inspect_cell, example={"cell": "M1B"},
      description="One cell in detail: settings with their allowed ranges, measurements, nearest neighbours, open issues and who holds a lease on it."),
    _(name="plan_with_son", group="Plan", args=PlanArgs, run=plan_with_son, example={"function": "load_balancing"},
      description="Ask a self-organizing function for a plan. It searches options in the digital twin and returns ready-to-send actions with a forecast. Nothing is changed."),
    _(name="simulate_change", group="Plan", args=SimulateArgs, run=simulate_change, example={"actions": [{"type": "set_tilt", "cell": "M2B", "value": 4}]},
      description="Try any actions in the digital twin. Returns the forecast with and without the change. Nothing is changed."),
    _(name="propose_change", group="Act", args=ProposeArgs, run=propose_change, read_only=False,
      example={"actions": [{"type": "set_offset", "cell": "M3B", "value": 2}], "purpose": "load_balancing", "reason": "Attract users from a busy neighbour"},
      description="The only way to change the network. Checks limits, leases and the twin forecast, then applies it, asks a person, or refuses with a reason. Applied changes are measured, and undone if they made things worse."),
    _(name="get_change", group="Check", args=ChangeArgs, run=get_change, example={"change": "CHG-0001"},
      description="Status of a change: forecast, measured result, and why it was refused or rolled back."),
    _(name="rollback_change", group="Check", args=RollbackArgs, run=rollback_change, read_only=False, example={"change": "CHG-0001", "reason": "Trying the undo"},
      description="Undo an applied change and restore the earlier settings."),
    _(name="request_goal_change", group="Steer", args=GoalArgs, run=request_goal_change, read_only=False,
      example={"intent": "energy", "target": 12, "reason": "Lower power overnight."},
      description="Ask for a different target or weight for an intent. Always waits for a person, in every autonomy mode, because agents must not move the goals they are judged by."),
]}


def call_tool(ctl: Controller, name: str, args: dict | None, agent: str) -> dict:
    tool = TOOLS.get(name)
    if not tool:
        return {"error": f'Unknown tool "{name}". Available: {", ".join(TOOLS)}.'}
    try:
        parsed = tool.args.model_validate(args or {})
    except ValidationError as e:
        return {"status": "invalid", "errors": [f"{'.'.join(map(str, x['loc'])) or 'input'}: {x['msg']}" for x in e.errors()[:5]]}
    return tool.run(ctl, parsed, agent)


def is_error(result: dict) -> bool:
    return "error" in result or result.get("status") == "invalid"
