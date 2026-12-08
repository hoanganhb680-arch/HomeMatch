"""A real TCP connection to the same stateless MCP application mounted by FastAPI."""

import asyncio
import socket
from dataclasses import replace
from uuid import uuid4

from mcp import Client
from starlette.applications import Starlette
from uvicorn import Config, Server

pytest_plugins = ["test_chat"]


async def test_mcp_tcp_transport_scopes_and_schemas(runtime):
    accepted, release = asyncio.Event(), asyncio.Event()

    async def pause(*_, **kwargs):
        accepted.set()
        await release.wait()
        return []

    runtime.memory.retrieve = pause
    runtime.settings = replace(runtime.settings, benchmark_profile_tool=True)
    run_id = await runtime.start("alice", "thread", str(uuid4()), "Tầm 3 triệu")
    await asyncio.wait_for(accepted.wait(), 5)
    app = Starlette()
    runtime.mount_mcp(app)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        sock.listen()
        port = sock.getsockname()[1]
        server = Server(
            Config(
                app, host="127.0.0.1", port=port, lifespan="off", access_log=False, log_config=None
            )
        )
        serve = asyncio.create_task(server.serve(sockets=[sock]))
        try:
            while not server.started:
                await asyncio.sleep(0.005)
            async with Client(f"http://127.0.0.1:{port}/mcp/", mode="2026-07-28") as client:
                tools = (await client.list_tools()).tools
                assert {t.name for t in tools} == {"get_preferences", "update_preferences"}
                assert all(t.output_schema for t in tools)
                assert all("owner_id" not in t.input_schema["properties"] for t in tools)
                args = {"scope": "EFFECTIVE"}
                denied = await client.call_tool("get_preferences", args)
                assert denied.structured_content["status"] == "FORBIDDEN"
                meta = runtime.mcp.metadata(run_id, str(uuid4()), "get_preferences", args)
                ok = await client.call_tool("get_preferences", args, meta=meta)
                assert ok.structured_content["versions"] == {"persistent": 0, "current_search": 0}
                rejected = await client.call_tool(
                    "get_preferences", {"scope": "PERSISTENT"}, meta=meta
                )
                assert rejected.structured_content["status"] == "FORBIDDEN"
        finally:
            release.set()
            server.should_exit = True
            await serve
