"""The live session: a clock, the network the agents run, an untouched copy to compare with, and a broadcast."""
from __future__ import annotations

import asyncio
import base64
import logging

import numpy as np

from .config import Config
from .control import Controller
from .functions import find_issues
from .network import Network, inject
from .operators import NAMES, OperatorTeam
from .radio import HALF_M, TICK_S
from .tools import call_tool, cell_row

log = logging.getLogger("son")
MAP_SIZE = 64


class Runtime:
    def __init__(self, config: Config):
        self.config = config
        self.lock = asyncio.Lock()             # the engine is not thread safe: one caller at a time
        self.playing = True
        self.operators_on = True
        self.mode = config.mode
        self.claude: dict = {"available": config.claude_ready, "running": False, "steps": [], "answer": "", "error": None}
        self._listeners: set[asyncio.Queue] = set()
        self._revision = 0
        self._load(config.scenario, config.seed)

    # ---- state changes ----
    def _load(self, scenario: str, seed: int) -> None:
        self.net, self.base = Network(seed), Network(seed)
        self.ctl = Controller(self.net, self.mode)
        self.team = OperatorTeam(self.ctl)
        for _ in range(12):
            self._tick(False)
        self.started = self.net.tick
        self.ctl.note("Network", inject(self.net, scenario), "event")
        inject(self.base, scenario)
        self._tick(False)

    def _tick(self, operators: bool) -> None:
        self.net.step()
        self.base.step()
        self.ctl.verify()
        if operators:
            self.team.run()

    async def _do(self, fn, *args):
        """Run engine work off the event loop, one at a time, then tell everyone who is watching."""
        async with self.lock:
            result = await asyncio.to_thread(fn, *args)
            await self._broadcast()
            return result

    async def load(self, scenario: str, seed: int | None) -> None:
        await self._do(self._load, scenario, self.config.seed if seed is None else seed)

    async def advance(self, ticks: int) -> float:
        """Let time pass on request, without the built-in agents."""
        for _ in range(ticks):
            await self._do(self._tick, False)
            await asyncio.sleep(0.06)
        return self.net.score(self.net.recent())["health"]

    async def tool(self, name: str, args: dict | None, agent: str) -> dict:
        return await self._do(lambda: call_tool(self.ctl, name, args, agent))

    async def human(self, fn):
        """fn gets the current controller. Only routes that check the operator key use this."""
        return await self._do(lambda: fn(self.ctl))

    def set_mode(self, mode: str) -> None:
        self.mode = self.ctl.mode = mode

    def release_builtin_leases(self) -> None:
        self.ctl.leases = {k: l for k, l in self.ctl.leases.items() if l.agent not in NAMES}

    async def set_goal(self, goal: dict) -> str | None:
        return await self.human(lambda ctl: ctl.set_goal(goal))

    # ---- clock ----
    async def run(self) -> None:
        while True:
            await asyncio.sleep(self.config.tick_seconds)
            if self.playing and not self.claude["running"]:
                try:
                    await self._do(self._tick, self.operators_on)
                except Exception:
                    log.exception("Tick failed")

    # ---- what the console sees ----
    def snapshot(self) -> dict:
        n, ctl = self.net, self.ctl
        self.base.intents = n.intents                      # both copies are judged by the same goals
        now, alone = n.recent(), self.base.recent()
        u, grid = n.users, n.signal_map(MAP_SIZE)
        hot = {k.split("/")[0] for k, l in ctl.leases.items() if l.until - 7 > n.tick}
        r = lambda d: {k: round(v, 1) for k, v in d.items()}
        self._revision += 1
        return {
            "revision": self._revision, "time_s": n.tick * TICK_S, "started_s": self.started * TICK_S, "tick_s": TICK_S, "scenario": n.scenario, "seed": n.seed,
            "mode": self.mode, "playing": self.playing, "operators_on": self.operators_on,
            "kpis": r(now), "alone": r(alone), "health": round(n.score(now)["health"], 1), "alone_health": round(n.score(alone)["health"], 1),
            "intents": [{"id": i.id, "kpi": i.kpi, "label": i.label, "op": i.op, "target": i.target, "weight": i.weight, "unit": i.unit, "met": i.margin(now) >= 0} for i in n.intents],
            "cells": [{**cell_row(c), "x": c.x, "y": c.y, "azimuth": c.azimuth, "just_changed": c.id in hot} for c in n.cells],
            "users": {"x": np.rint(u.x).astype(int).tolist(), "y": np.rint(u.y).astype(int).tolist(), "served": (u.served >= 0.9).astype(int).tolist()},
            "map": {"half_m": HALF_M, "size": MAP_SIZE, "signal": base64.b64encode((np.clip((grid + 4) / 30, 0, 1) * 255).astype(np.uint8).tobytes()).decode()},
            "series": [{"t": a["t"] * TICK_S, "agents": round(a["health"], 1), "alone": round(b["health"], 1)} for a, b in zip(n.history, self.base.history)],
            "issues": [i.as_dict() for i in find_issues(n)],
            "changes": [{**c.view(n.tick), "at_s": c.created * TICK_S} for c in reversed(ctl.changes)][:80],
            "log": [{**e, "at_s": e["t"] * TICK_S} for e in reversed(ctl.log)][:80],
            "claude": self.claude,
        }

    async def current(self) -> dict:
        async with self.lock:
            return await asyncio.to_thread(self.snapshot)

    async def _broadcast(self) -> None:
        if not self._listeners:
            return
        snap = await asyncio.to_thread(self.snapshot)
        for q in self._listeners:
            if q.full():                                   # a slow viewer skips frames, it does not hold up the rest
                q.get_nowait()
            q.put_nowait(snap)

    async def announce(self) -> None:
        async with self.lock:
            await self._broadcast()

    async def listen(self):
        q: asyncio.Queue = asyncio.Queue(maxsize=1)
        self._listeners.add(q)
        try:
            yield await self.current()
            while True:
                try:
                    yield await asyncio.wait_for(q.get(), 15)
                except TimeoutError:
                    yield None                             # keep-alive
        finally:
            self._listeners.discard(q)
