"""Пакет результата на диске: заявка/отказ, сменный лист, трасса."""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from config import OUTBOX_DIR


def slugify(text: str, limit: int = 40) -> str:
    text = text.lower().replace("ё", "е")
    text = re.sub(r"[^a-zа-я0-9]+", "-", text).strip("-")
    return (text[:limit].strip("-") or "run")


def new_run_dir(task: str, base: Path | None = None) -> Path:
    root = base or OUTBOX_DIR
    root.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    path = root / f"{stamp}_{slugify(task)}"
    path.mkdir(parents=True, exist_ok=True)
    return path


def write_shift_sheet(
    path: Path,
    task: str,
    facts: list[dict[str, Any]],
    decision: str,
    sources: list[str],
    ticket: dict[str, Any] | None,
    refusal_reason: str | None,
) -> Path:
    lines = [
        "# Сменный лист помощника смены ПромТеха",
        "",
        f"- Дата: {datetime.now():%Y-%m-%d %H:%M}",
        f"- Задача мастера: {task}",
        "",
        "## Что проверили",
    ]
    for fact in facts:
        lines.append(f"- {fact.get('what')}: {fact.get('value')}")
    lines += ["", "## Источники"]
    for source in sources:
        lines.append(f"- {source}")
    lines += ["", "## Решение", decision]
    if ticket:
        lines += ["", "## Заявка", f"- Номер: {ticket.get('id')}", f"- Оборудование: {ticket.get('equipment_id')}", f"- Приоритет: {ticket.get('priority')}", f"- Статус: {ticket.get('status')}"]
    if refusal_reason:
        lines += ["", "## Почему заявка не создана", refusal_reason]
    lines += ["", "## Пакет", "- ticket.json или refusal.md, shift_sheet.md, trace.json", ""]
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def write_refusal(path: Path, reason: str, details: str = "") -> Path:
    text = ["# Отказ в создании заявки", "", f"Причина: {reason}", ""]
    if details:
        text += [details, ""]
    path.write_text("\n".join(text), encoding="utf-8")
    return path


def write_ticket(path: Path, ticket: dict[str, Any]) -> Path:
    path.write_text(json.dumps(ticket, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def write_trace(path: Path, trace: list[dict[str, Any]], meta: dict[str, Any]) -> Path:
    payload = {
        "meta": meta,
        "steps": trace,
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path
