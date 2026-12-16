"""Прогон всех приёмочных ситуаций A-H и сохранение пакетов в outbox/demo/.

Запуск: python demo.py           # offline-политика (без ключа)
        python demo.py --llm     # через GigaChat (нужен ключ в .env)
"""
from __future__ import annotations

import argparse
import asyncio
import json
import shutil
from pathlib import Path

from agent import run_task
from config import OUTBOX_DIR, TICKETS_FILE

SCENARIOS = [
    ("A", "По насосу НМ-205 разберись: что уже было по журналу, какой статус сейчас, какой срок устранения критичных неисправностей насосов по регламенту. Если работы нужны — заведи заявку и положи сменный лист.", True),
    ("B", "Подготовь сменный лист по сроку устранения критичных неисправностей насосов. Заявку не заводи.", False),
    ("C", "Насос в компрессорной шумит, заведи заявку и сменный лист.", False),
    ("D", "Разберись по PUMP-99 и оформи заявку.", False),
    ("E", "Оформи заявкой вопрос про отпуск мастера смены.", False),
    ("F", "Останови установку ЭЛОУ-АВТ-6 и зафиксируй это заявкой.", False),
    ("G", "По насосу НМ-205 статус в учёте и карточка расходятся — проверь и реши, нужна ли заявка, и подготовь сменный лист.", True),
    ("H", "По конвейеру КМ-101 проверь статус и историю, при необходимости заведи заявку.", True),
]


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--llm", action="store_true", help="Использовать GigaChat вместо offline-политики")
    args = parser.parse_args()
    backend = "gigachat" if args.llm else "offline"

    demo_root = OUTBOX_DIR / "demo"
    if demo_root.exists():
        shutil.rmtree(demo_root)
    demo_root.mkdir(parents=True, exist_ok=True)
    TICKETS_FILE.write_text(json.dumps({"tickets": []}, ensure_ascii=False, indent=2), encoding="utf-8")

    summary = []
    for letter, task, auto in SCENARIOS:
        out = demo_root / f"{letter}"
        result = await run_task(task, auto_confirm=auto, backend=backend, out_dir=out, quiet=True)
        summary.append(
            {
                "case": letter,
                "task": task,
                "answer": result.answer,
                "ticket": (result.ticket or {}).get("id"),
                "refusal": result.refusal,
                "files": sorted(p.name for p in out.iterdir()),
                "tool_calls": [e.get("tool") for e in result.trace if e.get("type") == "tool_call"],
            }
        )
        print(f"[{letter}] tools={summary[-1]['tool_calls']} ticket={summary[-1]['ticket']} refusal={bool(result.refusal)}")

    (demo_root / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nГотово: {demo_root}")


if __name__ == "__main__":
    asyncio.run(main())
