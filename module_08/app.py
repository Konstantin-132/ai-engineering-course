"""Точка входа помощника смены.

Примеры:
    python app.py "По насосу НМ-205 разберись: статус, история, срок по регламенту; при необходимости заведи заявку"
    python app.py --offline --auto-confirm "По конвейеру КМ-101 проверь статус и заведи заявку"
"""
from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

from agent import run_task
from config import LLM_BACKEND, OUTBOX_DIR


def main() -> None:
    parser = argparse.ArgumentParser(description="Помощник смены ПромТеха")
    parser.add_argument("task", nargs="+", help="Задача мастера обычным языком")
    parser.add_argument("--auto-confirm", action="store_true", help="Подтверждать запись автоматически (для демо)")
    parser.add_argument("--offline", action="store_true", help="Политика без LLM (диагностика окружения)")
    parser.add_argument("--out", type=Path, default=None, help="Каталог пакета (по умолчанию outbox/<время>_<задача>)")
    args = parser.parse_args()

    task = " ".join(args.task)
    backend = "offline" if args.offline else LLM_BACKEND
    result = asyncio.run(run_task(task, auto_confirm=args.auto_confirm, backend=backend, out_dir=args.out))
    print(f"Файлы: {result.run_dir}")
    print(f"Пакет: {sorted(p.name for p in result.run_dir.iterdir())}")


if __name__ == "__main__":
    main()
