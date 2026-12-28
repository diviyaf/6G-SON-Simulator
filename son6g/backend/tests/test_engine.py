import pytest

from son.actions import Action
from son.control import Controller
from son.functions import SON, find_issues
from son.network import Network, inject
from son.operators import OperatorTeam
from son.tools import TOOLS, call_tool


def make(scenario=None, mode="guarded", ticks=5) -> Controller:
    n = Network(7)
    ctl = Controller(n, mode)
    for _ in range(ticks):
        n.step()
    if scenario:
        inject(n, scenario)
    n.step()
    return ctl


def propose(ctl, actions, agent="a", **kw):
    return call_tool(ctl, "propose_change", {"actions": actions, "reason": "test", **kw}, agent)


def run(ctl, ticks, team=None):
    for _ in range(ticks):
        ctl.net.step()
        ctl.verify()
        if team:
            team.run()


def offset(v, cell="M3B"):
    return [{"type": "set_offset", "cell": cell, "value": v}]


def state_of(ctl):
    n = ctl.net
    return (repr(n.cells), n.users.x.tolist(), n.users.cell.tolist(), repr(n.radio_rng.bit_generator.state), repr(n.move_rng.bit_generator.state), n.kpis, len(ctl.changes))


def test_same_seed_same_network():
    assert make().net.kpis == make().net.kpis


def test_users_move_the_same_with_and_without_agents():
    a, b = make("crowd", "full"), make("crowd", "full")
    run(a, 12, OperatorTeam(a))
    run(b, 12)
    assert a.changes and (a.net.users.x == b.net.users.x).all()


@pytest.mark.parametrize("scenario", ["outage", "badconfig", "newsite", "night"])
def test_looking_and_planning_change_nothing(scenario):
    ctl = make(scenario)
    before = state_of(ctl)
    for t in ("get_network_brief", "list_issues", "list_cells"):
        call_tool(ctl, t, {}, "a")
    call_tool(ctl, "inspect_cell", {"cell": "M1A"}, "a")
    for f in SON:
        call_tool(ctl, "plan_with_son", {"function": f}, "a")
    call_tool(ctl, "simulate_change", {"actions": [{"type": "set_tilt", "cell": "M2B", "value": 4}]}, "a")
    ctl.net.signal_map()
    assert state_of(ctl) == before


@pytest.mark.parametrize("action", [
    {"type": "set_power", "cell": "M1A", "value": 90}, {"type": "set_tilt", "cell": "M1A", "value": 15}, {"type": "set_tilt", "cell": "X", "value": 5},
    {"type": "nope", "cell": "M1A"}, {"type": "set_tilt", "cell": "M1A"}, {"type": "set_tilt", "cell": "S1", "value": 2}, {"type": "set_offset", "cell": "M1A", "value": float("nan")},
    {"type": "wake_cell", "cell": "M1A"}])
def test_bad_actions_are_refused_with_a_reason(action):
    r = propose(make(), [action])
    assert r["status"] == "invalid" and len(r["errors"][0]) > 15


def test_same_setting_twice_is_refused():
    assert propose(make(), offset(1) + offset(2))["status"] == "invalid"


def test_twin_stops_harm():
    ctl = make("outage", "full")
    r = propose(ctl, [{"type": "sleep_cell", "cell": c} for c in ("M1B", "M1C", "M3C", "M2B", "M3B")])
    assert r["status"] == "rejected_by_twin" and ctl.net.cell("M1B").active


def test_risky_change_waits_for_a_person():
    ctl = make("night")
    run(ctl, 12)
    r = next(r for c in ctl.net.cells if c.layer == "macro" and (r := propose(ctl, [{"type": "sleep_cell", "cell": c.id}]))["status"] == "awaiting_approval")
    assert not any("approve" in t for t in TOOLS)
    assert ctl.approve(r["change"]) and ctl.get(r["change"]).status == "verifying"
    assert not ctl.approve(r["change"])


def test_advise_mode_holds_everything():
    ctl = make(mode="advise")
    assert propose(ctl, offset(1))["status"] == "awaiting_approval" and ctl.net.cell("M3B").offset == 0


def test_lease_and_priority():
    ctl = make(mode="full")
    assert propose(ctl, offset(1), "a", purpose="load_balancing")["status"] == "verifying"
    assert propose(ctl, offset(0), "b", purpose="energy_saving")["status"] == "blocked_by_lease"
    assert propose(ctl, offset(0), "b", purpose="self_healing")["status"] != "blocked_by_lease"


def test_idempotency():
    ctl = make(mode="full")
    a, b = (propose(ctl, offset(1), idempotency_key="k") for _ in range(2))
    assert a["change"] == b["change"] and len(ctl.changes) == 1


def test_rollback_restores_only_its_own_setting_and_in_order():
    ctl = make(mode="full")
    first = propose(ctl, offset(1))
    propose(ctl, [{"type": "set_hysteresis", "cell": "M3B", "value": 2.5}])
    second = propose(ctl, offset(2))
    assert "Roll that back first" in call_tool(ctl, "rollback_change", {"change": first["change"], "reason": "t"}, "a")["error"]
    for ch in (second, first):
        call_tool(ctl, "rollback_change", {"change": ch["change"], "reason": "t"}, "a")
    c = ctl.net.cell("M3B")
    assert (c.offset, c.hysteresis) == (0, 2.5)


@pytest.mark.parametrize("harmful, status", [(True, "rolled_back"), (False, "verified")])
def test_guardrail_undoes_harm_but_not_bad_luck(harmful, status):
    ctl = make(mode="full")
    propose(ctl, offset(1))
    ch = ctl.changes[0]
    for k in ch.sim["without_change"]:                      # as if things had looked perfect before
        ch.sim["without_change"][k] = 0 if any(w in k for w in ("fail", "kw", "pong")) else 100
    if harmful:
        for cell in ("M1B", "M1C", "M2B"):
            ch.before[cell] = ctl.net.cell(cell).__class__(**ctl.net.cell(cell).__dict__)
            ch.actions.append(Action("sleep_cell", cell))
            ctl.net.cell(cell).state = "asleep"
    next(i for i in ctl.net.intents if i.id == "energy").weight = 0 if harmful else 5
    run(ctl, 6)
    assert ch.status == status


def test_agents_cannot_move_goals():
    ctl = make(mode="full")
    r = call_tool(ctl, "request_goal_change", {"intent": "energy", "target": 30, "reason": "t"}, "a")
    energy = next(i for i in ctl.net.intents if i.id == "energy")
    assert r["status"] == "awaiting_approval" and energy.target == 14
    ctl.approve(r["change"])
    assert energy.target == 30


@pytest.mark.parametrize("scenario, gone", [("newsite", {"identity_conflict", "missing_neighbors"}), ("badconfig", {"late_handover"})])
def test_agents_clear_the_fault(scenario, gone):
    ctl = make(scenario)
    run(ctl, 25, OperatorTeam(ctl))
    assert not gone & {i.type for i in find_issues(ctl.net)}
