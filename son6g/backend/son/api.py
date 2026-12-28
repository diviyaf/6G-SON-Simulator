"""HTTP service: tools for agents, controls for people, a live stream, MCP, and the built front end.

    uvicorn son.api:app --port 8000"""
from __future__ import annotations

import asyncio
import contextlib
import hmac
import json
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .claude_operator import ClaudeOperator
from .config import Config
from .functions import SON
from .mcp_endpoint import agent_name, build_mcp
from .network import SCENARIOS
from .operators import OPERATORS
from .runtime import Runtime
from .tools import TOOLS

DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
BENCHMARK = Path(__file__).with_name("benchmark.json")


class ScenarioIn(BaseModel):
    scenario: Literal["steady", "outage", "crowd", "night", "newsite", "badconfig"]
    seed: int | None = Field(None, ge=0, le=1_000_000)


class SettingsIn(BaseModel):
    mode: Literal["advise", "guarded", "full"] | None = None
    playing: bool | None = None
    operators_on: bool | None = None


class GoalIn(BaseModel):
    intent: Literal["coverage", "service", "immersive", "mobility", "energy"]
    target: float | None = Field(None, allow_inf_nan=False)
    weight: float | None = Field(None, allow_inf_nan=False)


class PromptIn(BaseModel):
    prompt: str = Field(min_length=1, max_length=4000)


def create_app(config: Config | None = None) -> FastAPI:
    config = config or Config()
    rt = Runtime(config)
    claude = ClaudeOperator(rt)
    mcp_server, mcp_app = build_mcp(rt, config)

    @contextlib.asynccontextmanager
    async def lifespan(app: FastAPI):
        async with mcp_server.session_manager.run():
            clock = asyncio.create_task(rt.run())
            yield
            await claude.stop()
            clock.cancel()
            await asyncio.gather(clock, return_exceptions=True)

    app = FastAPI(title="6G SON prototype", version="0.2.0", lifespan=lifespan)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=config.allowed_hosts)
    app.state.runtime = rt

    def person(x_operator_key: Annotated[str | None, Header()] = None) -> None:
        """A custom header also stops other websites from posting here, because browsers ask permission first."""
        if not x_operator_key or not hmac.compare_digest(x_operator_key.encode(), config.operator_key.encode()):
            raise HTTPException(401, "This control is for people. It needs the operator key.")

    # ---- anyone ----
    @app.get("/api/state", tags=["see"])
    async def state() -> dict:
        return await rt.current()

    @app.get("/api/stream", tags=["see"], response_class=StreamingResponse)
    async def stream():
        """Server-sent events: the full state after every tick or change."""
        async def events():
            async for snap in rt.listen():
                yield ": keep-alive\n\n" if snap is None else f"data: {json.dumps(snap, separators=(',', ':'))}\n\n"
        return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})

    @app.get("/api/catalog", tags=["see"])
    async def catalog() -> dict:
        return {
            "scenarios": [{"id": k, "label": v[0], "does": v[1]} for k, v in SCENARIOS.items()],
            "functions": [{"id": k, "does": f.does, "priority": f.priority} for k, f in SON.items()],
            "operators": [{"name": o.name, "functions": o.functions} for o in OPERATORS],
            "tools": [{"name": t.name, "group": t.group, "description": t.description, "read_only": t.read_only, "example": t.example, "input_schema": t.schema_dict()} for t in TOOLS.values()],
            "benchmark": json.loads(BENCHMARK.read_text()) if BENCHMARK.exists() else None,
        }

    # ---- agents ----
    @app.post("/api/tools/{name}", tags=["agents"])
    async def tool(name: str, args: dict | None = None, x_agent_name: Annotated[str | None, Header()] = None) -> dict:
        """The same tools as MCP, for agents that prefer plain HTTP. Errors come back in the body, in words."""
        if name not in TOOLS:
            raise HTTPException(404, f"Unknown tool. Available: {', '.join(TOOLS)}.")
        return await rt.tool(name, args, agent_name(x_agent_name or "HTTP agent"))

    # ---- people ----
    people = {"tags": ["people"], "dependencies": [Depends(person)], "status_code": 204}

    @app.post("/api/operator/scenario", **people)
    async def scenario(body: ScenarioIn) -> None:
        await claude.stop()
        rt.claude = {**rt.claude, "steps": [], "answer": "", "error": None}
        await rt.load(body.scenario, body.seed)

    @app.patch("/api/operator/settings", **people)
    async def settings(body: SettingsIn) -> None:
        def run(ctl):
            if body.mode is not None:
                rt.set_mode(body.mode)
            if body.playing is not None:
                rt.playing = body.playing
            if body.operators_on is not None:
                rt.operators_on = body.operators_on
        await rt.human(run)

    @app.put("/api/operator/goal", **people)
    async def goal(body: GoalIn) -> None:
        if error := await rt.set_goal(body.model_dump()):
            raise HTTPException(422, error)

    @app.post("/api/operator/changes/{change_id}/{answer}", **people)
    async def answer_change(change_id: str, answer: Literal["approve", "decline"]) -> None:
        if not await rt.human(lambda ctl: getattr(ctl, answer)(change_id)):
            raise HTTPException(409, "That change is no longer waiting.")

    @app.post("/api/operator/claude", **people)
    async def claude_start(body: PromptIn) -> None:
        if not config.claude_ready:
            raise HTTPException(503, "Set ANTHROPIC_API_KEY on the server to use Claude here.")
        if not claude.start(body.prompt):
            raise HTTPException(409, "Claude is already working.")

    @app.delete("/api/operator/claude", **people)
    async def claude_stop() -> None:
        await claude.stop()

    app.router.routes.extend(mcp_app.routes)

    if DIST.exists():
        app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/", include_in_schema=False)
    async def console():
        page = DIST / "index.html"
        if not page.exists():
            raise HTTPException(404, "The front end is not built yet. Run: cd frontend && npm install && npm run build")
        return FileResponse(page, headers={"Cache-Control": "no-cache"})

    return app


app = create_app()
