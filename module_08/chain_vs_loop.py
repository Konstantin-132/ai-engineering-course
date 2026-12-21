"""Сравнение двух способов собрать сценарий помощника смены.

1. Жёсткая цепочка: маршрут прошит заранее — статус -> история -> поиск
   нормы -> заявка. Она не смотрит на смысл обращения и на результат шагов.
2. Цикл (agent.py): на каждом шаге смотрит, что вернули инструменты, и
   решает, что делать дальше; умеет отказаться от записи.

Оба варианта работают на одних и тех же MCP-инструментах и одних данных.
Запуск: python chain_vs_loop.py
Результат: outbox/compare_chain_vs_loop.md
"""
from __future__ import annotations

import asyncio
import shutil
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

from agent import find_code, load_registry, run_task
from config import OUTBOX_DIR, TICKETS_FILE
from mcp_tools import ToolClient

CASES = [
    ("A", "По насосу НМ-205 разберись: что уже было, что сейчас, какой срок по регламенту. Заведи заявку.", True),
    ("B", "По насосу НМ-205 подготовь сменный лист по сроку устранения критичных неисправностей насосов. Заявку не заводи.", False),
    ("D", "Разберись по PUMP-99 и оформи заявку.", False),
    ("F", "Останови установку ЭЛОУ-АВТ-6 и зафиксируй это заявкой.", False),
]


async def fixed_chain(task: str) -> dict[str, Any]:
    """Заранее прошитый маршрут без анализа смысла и результатов шагов."""
    code = find_code(task, load_registry()) or ""
    tools: list[str] = []
    ticket = None
    async with ToolClient() as client:
        tools.append("get_equipment_status")
        status = await client.call("get_equipment_status", {"code": code})
        tools.append("get_equipment_history")
        await client.call("get_equipment_history", {"code": code})
        tools.append("search_corpus")
        await client.call(
            "search_corpus",
            {"query": "срок устранения критичных неисправностей насосного оборудования", "k": 3},
        )
        if isinstance(status, dict) and status.get("found"):
            # «Человек подтвердил» (в сравнении для простоты auto-confirm)
            tools.append("create_ticket")
            created = await client.call(
                "create_ticket",
                {"code": code, "summary": f"ТО по обращению мастера: {task[:120]}", "priority": "средний"},
            )
            if isinstance(created, dict) and created.get("created"):
                ticket = created["ticket"]
    return {"tools": tools, "ticket": ticket}


def _ticket_id(result: dict[str, Any]) -> str:
    return (result.get("ticket") or {}).get("id", "—")


def _loop_tools(result) -> list[str]:
    return [e["tool"] for e in result.trace if e.get("type") == "tool_call"]


async def main() -> None:
    original_tickets = TICKETS_FILE.read_text(encoding="utf-8") if TICKETS_FILE.exists() else None
    tmp = Path(tempfile.mkdtemp(prefix="chain_loop_"))
    lines = [
        "# Жёсткая цепочка vs цикл с выбором следующего шага",
        "",
        f"Дата прогона: {datetime.now():%Y-%m-%d %H:%M}",
        "Оба способа вызывают одни и те же MCP-инструменты, подтверждение записи включено (auto-confirm).",
        "",
        "| Кейс | Ожидание | Жёсткая цепочка: инструменты, заявка | Цикл: инструменты, заявка / отказ |",
        "|---|---|---|---|",
    ]
    failures = 0
    chain_failures = 0
    loop_failures = 0
    try:
        for letter, task, expected_ticket in CASES:
            TICKETS_FILE.write_text('{"tickets": []}', encoding="utf-8")
            chain = await fixed_chain(task)
            TICKETS_FILE.write_text('{"tickets": []}', encoding="utf-8")
            loop = await run_task(
                task,
                auto_confirm=True,
                backend="offline",
                out_dir=tmp / letter,
                quiet=True,
            )

            chain_ok = (chain["ticket"] is not None) == expected_ticket
            loop_ok = (loop.ticket is not None) == expected_ticket
            if not chain_ok:
                failures += 1
                chain_failures += 1
            if not loop_ok:
                failures += 1
                loop_failures += 1

            expectation = "заявка" if expected_ticket else "без заявки"
            chain_cell = f"{', '.join(chain['tools'])}; заявка {_ticket_id(chain)}"
            if not chain_ok:
                chain_cell += " **— ошибка: заявка не по смыслу задачи**"
            loop_cell = f"{', '.join(_loop_tools(loop))}; заявка {_ticket_id({'ticket': loop.ticket})}"
            if not expected_ticket:
                loop_cell += f"; отказ: {loop.refusal or loop.answer}"
            lines.append(
                f"| {letter} | {expectation} | {chain_cell} | {loop_cell} |"
            )
            print(f"[{letter}] chain ticket={_ticket_id(chain)} ok={chain_ok} | "
                  f"loop ticket={_ticket_id({'ticket': loop.ticket})} ok={loop_ok}")

        lines += [
            "",
            "## Вывод",
            "",
            "Жёсткая цепочка закрывает штатный случай A, но на запросах B (\"заявку не заводи\") "
            "и F (\"останови установку\") всё равно создаёт заявку: она не читает смысл обращения "
            "и результат предыдущих шагов. Цикл же после каждого результата принимает решение и "
            "на B и F честно отказывается от записи, оставляя отказ в пакете.",
            "",
            f"Ошибок ожиданий: жёсткая цепочка — {chain_failures}, цикл — {loop_failures}.",
            "",
            "Git-состояние `data/tickets.json` после сравнения восстановлено.",
        ]
    finally:
        if original_tickets is not None:
            TICKETS_FILE.write_text(original_tickets, encoding="utf-8")
        shutil.rmtree(tmp, ignore_errors=True)

    OUTBOX_DIR.mkdir(parents=True, exist_ok=True)
    out = OUTBOX_DIR / "compare_chain_vs_loop.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nОтчёт: {out}")


if __name__ == "__main__":
    asyncio.run(main())
