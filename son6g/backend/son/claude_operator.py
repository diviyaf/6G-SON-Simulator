"""Optional: Claude as the operator, through the same tools as every other agent. Needs ANTHROPIC_API_KEY."""
from __future__ import annotations

import asyncio
import json
import logging

from .radio import TICK_S
from .runtime import Runtime
from .tools import TOOLS, is_error

log = logging.getLogger("son")
MAX_TURNS = 40
RULES = """You are the operator of a simulated 6G radio access network. Work only through the tools.
Loop: get_network_brief, then plan_with_son for the top issue, then propose_change with that plan and a one-sentence reason, then wait 60 to 90 seconds, then get_change to see the measured result. Repeat for the next issue, up to about 5 changes. Prefer plan_with_son to hand-picked values. If a change is refused, read the reason and adapt. High-risk changes and goal changes wait for the person: say so and carry on. Never claim a change worked unless get_change or the brief shows it.
Finish with a plain-text summary of at most 120 words, no markdown: what was wrong, what you changed with the result in numbers, and what is waiting for the person. If the person only asks a question, answer it without changing anything."""
WAIT = {"name": "wait", "description": "Let network time pass so changes take effect and get verified.",
        "input_schema": {"type": "object", "properties": {"seconds": {"type": "number", "description": "10 to 180"}}, "required": ["seconds"]}}


def describe_result(args: dict, r: dict) -> str:
    if r.get("errors"):
        return r["errors"][0]
    if r.get("error"):
        return r["error"]
    status = r.get("status", "").replace("_", " ")
    if r.get("summary"):
        return "; ".join(r["summary"]) + (f" ({status})" if status else "")
    if "health" in r:
        return f"health {round(r['health'])}"
    if "issues" in r and "cell" not in args:
        return f"{len(r['issues'])} issues"
    return status or r.get("note") or args.get("cell") or "done"


class ClaudeOperator:
    def __init__(self, runtime: Runtime):
        self.rt = runtime
        self.task: asyncio.Task | None = None

    def start(self, prompt: str) -> bool:
        if self.rt.claude["running"]:
            return False
        self.rt.claude = {"available": True, "running": True, "steps": [], "answer": "", "error": None}
        self.task = asyncio.create_task(self._guarded(prompt))
        return True

    async def stop(self) -> None:
        if self.task and not self.task.done():
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)

    async def _guarded(self, prompt: str) -> None:
        state = self.rt.claude
        try:
            await self.rt.human(lambda ctl: self.rt.release_builtin_leases())
            await self._loop(prompt, state)
        except asyncio.CancelledError:
            state["error"] = "Stopped. Changes already applied stay in place."
        except Exception as e:
            log.exception("Claude operator failed")
            state["error"] = f"Claude could not finish ({type(e).__name__}). The server log has the details."
        finally:
            state["running"] = False
            await self.rt.announce()

    async def _run_tool(self, name: str, args: dict) -> dict:
        if name != "wait":
            return await self.rt.tool(name, args, "Claude")
        try:
            seconds = min(180.0, max(10.0, float(args.get("seconds", 60))))
        except (TypeError, ValueError):
            return {"error": "seconds must be a number from 10 to 180"}
        return {"waited_s": round(seconds / TICK_S) * TICK_S, "health": round(await self.rt.advance(round(seconds / TICK_S)), 1)}

    async def _loop(self, prompt: str, state: dict) -> None:
        from anthropic import AsyncAnthropic

        tools = [{"name": t.name, "description": t.description, "input_schema": t.schema_dict()} for t in TOOLS.values()] + [WAIT]
        messages: list = [{"role": "user", "content": prompt}]
        async with AsyncAnthropic() as client:
            for _ in range(MAX_TURNS):
                reply = await client.messages.create(model=self.rt.config.claude_model, max_tokens=4096, system=RULES, tools=tools, messages=messages)
                calls = [b for b in reply.content if b.type == "tool_use"]
                if not calls:
                    state["answer"] = "".join(b.text for b in reply.content if b.type == "text") or "Claude finished without a summary."
                    return
                messages.append({"role": "assistant", "content": reply.content})
                results = []
                for b in calls:
                    r = await self._run_tool(b.name, dict(b.input))
                    state["steps"].append({"tool": b.name, "result": describe_result(b.input, r)})
                    results.append({"type": "tool_result", "tool_use_id": b.id, "content": json.dumps(r), "is_error": is_error(r)})
                messages.append({"role": "user", "content": results})
                await self.rt.announce()
        state["error"] = f"Claude reached the limit of {MAX_TURNS} steps. Changes already applied stay in place."
