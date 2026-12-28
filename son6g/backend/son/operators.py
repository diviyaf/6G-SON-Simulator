"""Built-in scripted agents. They hold no special rights: each works through call_tool like any outside agent."""
from __future__ import annotations

from dataclasses import dataclass, field

from .control import Controller
from .tools import call_tool


@dataclass(frozen=True)
class Operator:
    name: str
    functions: tuple[str, ...]
    every: int = 1


OPERATORS = (
    Operator("Healer", ("self_healing", "coverage_optimization")),
    Operator("Integrator", ("self_configuration",)),
    Operator("Mobility", ("mobility_robustness",)),
    Operator("Balancer", ("load_balancing",), every=2),
    Operator("Saver", ("energy_saving",), every=3),
)
NAMES = {o.name for o in OPERATORS}


@dataclass
class OperatorTeam:
    ctl: Controller
    rest: dict[str, int] = field(default_factory=dict)      # operator or issue id -> tick when it may act again

    def run(self) -> None:
        ctl, t = self.ctl, self.ctl.net.tick
        issues = call_tool(ctl, "list_issues", {}, "team")["issues"]
        users_suffer = any(b != "energy" for b in ctl.net.score(ctl.net.recent(6))["breaches"])
        for op in OPERATORS:
            mine = [c.status for c in ctl.changes if c.agent == op.name]
            if t % op.every or self.rest.get(op.name, 0) > t or "verifying" in mine:
                continue
            if op.name == "Saver" and (users_suffer or "awaiting_approval" in mine):    # no power saving while users suffer
                continue
            issue = next((i for i in issues if i["son_function"] in op.functions and self.rest.get(i["id"], 0) <= t), None)
            if not issue:
                continue
            plan = call_tool(ctl, "plan_with_son", {"function": issue["son_function"], "cell": issue["cells"][0]}, op.name)
            if not plan.get("worth_doing"):
                self.rest[issue["id"]] = t + 8
                continue
            result = call_tool(ctl, "propose_change", {"actions": plan["actions"], "purpose": issue["son_function"],
                                                       "reason": f"{issue['headline']}. {issue['likely_cause']}."}, op.name)
            self.rest[issue["id"]] = t + (7 if result["status"] == "verifying" else 12)
            self.rest[op.name] = t + 1
