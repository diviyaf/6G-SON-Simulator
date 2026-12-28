"""Same network, same traffic, same fault: once left alone, once run by the built-in agents.

    python -m son.benchmark --seeds 20"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import mean

from .control import Controller
from .network import SCENARIOS, Network, inject
from .operators import OperatorTeam
from .radio import TICK_S

TICKS, MEASURED = 60, 20
KPIS = ("health", "coverage_pct", "served_pct", "immersive_pct", "ho_fail_pct", "energy_kw")


def run(job: tuple[str, int, bool]) -> tuple[str, bool, dict, Counter]:
    scenario, seed, agents = job
    net = Network(seed)
    ctl = Controller(net, "full")
    team = OperatorTeam(ctl)
    inject(net, scenario)
    for _ in range(TICKS):
        net.step()
        ctl.verify()
        if agents:
            team.run()
    tail = list(net.history)[-MEASURED:]
    return scenario, agents, {k: mean(h[k] for h in tail) for k in KPIS}, Counter(c.status for c in ctl.changes)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--seeds", type=int, default=20)
    p.add_argument("--out", type=Path, default=Path(__file__).with_name("benchmark.json"))
    a = p.parse_args()
    jobs = [(s, seed, agents) for s in SCENARIOS for seed in range(1, a.seeds + 1) for agents in (False, True)]
    with ProcessPoolExecutor() as pool:
        rows = list(pool.map(run, jobs, chunksize=4))
    results = {}
    for s in SCENARIOS:
        pick = lambda on, k: round(mean(r[2][k] for r in rows if r[0] == s and r[1] is on), 1)
        results[s] = {"label": SCENARIOS[s][0], "changes": dict(sum((r[3] for r in rows if r[0] == s and r[1]), Counter())),
                      **{k: {"off": pick(False, k), "on": pick(True, k)} for k in KPIS}}
        print(f"{s:10}", "  ".join(f"{k} {results[s][k]['off']}->{results[s][k]['on']}" for k in KPIS), results[s]["changes"])
    a.out.write_text(json.dumps({"seeds": a.seeds, "minutes": TICKS * TICK_S // 60, "measured_s": MEASURED * TICK_S, "results": results}, indent=1))


if __name__ == "__main__":
    main()
