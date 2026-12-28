"""MCP over HTTP at /mcp, on the same live network the console shows."""
from __future__ import annotations

import json

from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.transport_security import TransportSecuritySettings

from .config import Config
from .operators import NAMES
from .runtime import Runtime
from .tools import TOOLS, is_error

INSTRUCTIONS = ("You operate a simulated 6G radio network. Loop: get_network_brief, plan_with_son, propose_change with a reason, "
                "wait about a minute of network time, get_change. Network time runs about 13 times faster than real time. Prefer plan_with_son "
                "to hand-picked values. If a change is refused, read the reason. High-risk changes wait for a person, so carry on with other work.")
RESERVED = NAMES | {"You", "Guardrail", "Network", "Claude", "Console", "team"}


def agent_name(name: str | None) -> str:
    """Outside agents choose their own name, but cannot pass as a built-in agent or a person."""
    name = "".join(ch for ch in (name or "") if ch.isprintable()).strip()[:40] or "MCP agent"
    return f"{name} (external)" if name in RESERVED else name


def build_mcp(runtime: Runtime, config: Config):
    async def list_tools(ctx, params) -> types.ListToolsResult:
        return types.ListToolsResult(tools=[
            types.Tool(name=t.name, description=t.description, input_schema=t.schema_dict(),
                       annotations=types.ToolAnnotations(read_only_hint=t.read_only, destructive_hint=not t.read_only)) for t in TOOLS.values()])

    async def call(ctx, params) -> types.CallToolResult:
        request = getattr(ctx, "request", None)
        name = agent_name(request.headers.get("x-agent-name") if request else None)
        result = await runtime.tool(params.name, params.arguments, name)
        return types.CallToolResult(content=[types.TextContent(type="text", text=json.dumps(result))], is_error=is_error(result))

    server = Server("6g-son-prototype", version="0.2.0", instructions=INSTRUCTIONS, on_list_tools=list_tools, on_call_tool=call)
    hosts = [h for x in config.allowed_hosts for h in (x, f"{x}:*")]
    security = TransportSecuritySettings(allowed_hosts=hosts, allowed_origins=[f"{s}://{h}" for h in hosts for s in ("http", "https")])
    app = server.streamable_http_app(streamable_http_path="/mcp", stateless_http=True, json_response=True, transport_security=security)
    return server, app
