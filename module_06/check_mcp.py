"""Проверка MCP-сервера модуля 6 по протоколу — без GigaChat и без ключей."""
import asyncio
import json
import sys
from pathlib import Path

from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

HERE = Path(__file__).parent


async def main() -> None:
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(HERE / "mcp_server_basic.py")],
        cwd=str(HERE),
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            print("tools:", [t.name for t in tools.tools])
            for name, args in (
                ("get_equipment_status", {"equipment_id": "PUMP-07"}),
                ("get_equipment_status", {"equipment_id": "CONV-09"}),
                ("get_equipment_status", {"equipment_id": "NO-SUCH-ID"}),
                ("create_incident", {"equipment_id": "CONV-09", "description": "шум ленты",
                                     "priority": "low", "role": "engineer"}),
                ("create_incident", {"equipment_id": "CONV-09", "description": "шум",
                                     "priority": "urgent", "role": "engineer"}),
            ):
                result = await session.call_tool(name, args)
                payload = json.loads(result.content[0].text)
                print(f"{name} {args} -> ok={payload.get('ok')} "
                      f"{(payload.get('error') or payload.get('status') or payload.get('incident', {}).get('id'))}")
            resources = await session.list_resources()
            print("resources:", [str(r.uri) for r in resources.resources])


asyncio.run(main())
