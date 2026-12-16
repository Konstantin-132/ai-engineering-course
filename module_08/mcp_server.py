"""MCP-сервер инструментов помощника смены (stdio).

Инструменты — отдельный контур доступа к системам:
  * чтение справочников и оперативных статусов (учёт);
  * поиск по корпусу документов (RAG);
  * запись заявки в систему учёта.

Запуск: python mcp_server.py   (транспорт stdio, для агента и MCP-клиентов)
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from mcp.server.fastmcp import FastMCP

import rag
from config import CORPUS_DIR, REGISTRY_FILE, STATUS_FILE, TICKETS_FILE

mcp = FastMCP("promteh-shift-tools", log_level="WARNING")


def _read_json(path: Path, default):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


@mcp.tool()
def list_equipment() -> dict:
    """Список допустимых кодов оборудования из реестра НСИ."""
    registry = _read_json(REGISTRY_FILE, {"equipment": []})
    return {"equipment": registry.get("equipment", [])}


@mcp.tool()
def get_equipment_status(code: str) -> dict:
    """Оперативный статус единицы оборудования по коду (система учёта)."""
    data = _read_json(STATUS_FILE, {"equipment": []})
    for item in data.get("equipment", []):
        if item.get("id", "").lower() == code.strip().lower():
            return {"found": True, "updated_at": data.get("updated_at"), **item}
    registry = _read_json(REGISTRY_FILE, {"equipment": []})
    known = any(e.get("id", "").lower() == code.strip().lower() for e in registry.get("equipment", []))
    if known:
        return {"found": False, "error": f"Код {code} есть в реестре, но оперативного статуса нет"}
    return {"found": False, "error": f"Код {code} не найден ни в реестре, ни в системе учёта"}


@mcp.tool()
def get_equipment_history(code: str) -> dict:
    """История инцидентов по оборудованию из журнала (корпус документов)."""
    incidents: list[dict] = []
    code_norm = code.strip().lower()
    for path in sorted(CORPUS_DIR.glob("*.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        if "инцидент" not in (doc.get("type", "").lower()) and "INC" not in doc.get("doc_id", ""):
            continue
        equipment = [str(e).lower() for e in (doc.get("equipment") or [])]
        if code_norm not in equipment:
            continue
        text = "\n".join(r.get("text", "") for r in doc.get("records", []))
        incidents.append(
            {
                "doc_id": doc.get("doc_id"),
                "date": doc.get("date"),
                "title": doc.get("title"),
                "text": text,
                "source": f"data/corpus/{path.name}",
            }
        )
    if not incidents:
        return {"found": False, "incidents": [], "note": f"Записей об инцидентах по {code} в журнале нет"}
    return {"found": True, "incidents": incidents}


@mcp.tool()
def search_corpus(query: str, k: int = 4) -> dict:
    """Семантический/полнотекстовый поиск по корпусу ПромТеха (BM25-индекс)."""
    hits = rag.search(query, k=k)
    return {
        "query": query,
        "hits": hits,
        "note": "Пустой список означает, что в корпусе нет подходящих данных — не выдумывайте нормы.",
    }


@mcp.tool()
def create_ticket(code: str, summary: str, priority: str = "средний") -> dict:
    """Создать заявку на техническое обслуживание. Вызывать только после подтверждения человека."""
    registry = _read_json(REGISTRY_FILE, {"equipment": []})
    if not any(e.get("id", "").lower() == code.strip().lower() for e in registry.get("equipment", [])):
        return {"created": False, "error": f"Код {code} отсутствует в реестре — заявка не создана"}

    tickets = _read_json(TICKETS_FILE, {"tickets": []})
    seq = len(tickets.get("tickets", [])) + 1
    ticket = {
        "id": f"ЗВ-{datetime.now():%Y%m%d}-{seq:03d}",
        "equipment_id": code,
        "summary": summary,
        "priority": priority,
        "status": "создана",
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "created_by": "помощник смены (по подтверждению мастера)",
    }
    tickets.setdefault("tickets", []).append(ticket)
    TICKETS_FILE.write_text(json.dumps(tickets, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"created": True, "ticket": ticket}


if __name__ == "__main__":
    mcp.run(transport="stdio")
