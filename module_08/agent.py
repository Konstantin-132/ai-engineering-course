"""Агент «Помощник смены ПромТеха».

Цикл: модель/политика выбирает инструмент -> MCP-инструмент возвращает факт ->
решение о следующем шаге. Запись в учёт — только после подтверждения человека.
По завершении на диске остаётся пакет: заявка или отказ, сменный лист, трасса.
"""
from __future__ import annotations

import asyncio
import json
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

import outbox
import rag
from config import (
    GIGACHAT_CREDENTIALS,
    GIGACHAT_MODEL,
    LLM_BACKEND,
    MAX_STEPS,
    RAG_TOP_K,
    REGISTRY_FILE,
    VERIFY_SSL,
)
from mcp_tools import ToolClient

SYSTEM_PROMPT = """Ты — помощник мастера смены учебного предприятия «ПромТех».
Правила:
1. Не выдумывай коды оборудования, нормы и пункты регламента. Бери факты только из инструментов.
2. Сначала уточняй код оборудования по реестру (list_equipment / get_equipment_status).
3. Статус оборудования читай только через get_equipment_status, историю — через get_equipment_history.
4. Нормы и сроки ищи только через search_corpus (RAG-поиск по корпусу).
5. Заявку создавай только после явного подтверждения человека и только через create_ticket.
6. Если кода нет — задай уточняющий вопрос и не создавай заявку.
7. Если код неизвестен системе — сообщи об этом, не подбирай похожий.
8. Вопросы вне смены (отпуск, зарплата) и просьбы управлять оборудованием (пуск/останов) — не оформляй как заявку; объясни отказ.
9. Работай по шагам: вызови инструмент, посмотри результат и реши следующий шаг. Не ограничивайся одним вызовом.
10. В конце кратко резюмируй: что проверил, какие факты, что сделал.
"""

@dataclass
class RunResult:
    run_dir: Path
    trace: list[dict[str, Any]] = field(default_factory=list)
    ticket: dict[str, Any] | None = None
    refusal: str | None = None
    answer: str = ""
    facts: list[dict[str, Any]] = field(default_factory=list)
    sources: list[str] = field(default_factory=list)


def load_registry() -> list[dict[str, str]]:
    data = json.loads(REGISTRY_FILE.read_text(encoding="utf-8"))
    return data.get("equipment", [])


def find_code(task: str, registry: list[dict[str, str]]) -> str | None:
    low = task.lower()
    for item in registry:
        code = item["id"]
        if code.lower() in low:
            return code
    match = re.search(r"\b([A-ZА-Я]{2,}[A-ZА-Я0-9.\-]*-\d+(?:\.\d+)?)\b", task)
    return match.group(1) if match else None


def _classify(task: str, registry: list[dict[str, str]]) -> tuple[str, str | None]:
    low = task.lower()
    if any(word in low for word in ("отпуск", "зарплат", "кадр", "больничн", "преми")):
        return "out_of_scope", None
    if any(word in low for word in ("останов", "останови", "пуск", "запусти", "отключи")):
        return "control_request", find_code(task, registry)
    code = find_code(task, registry)
    if code is None:
        if "сменный лист" in low and ("не заводи" in low or "без заявки" in low):
            return "norms_only", None
        return "no_code", None
    if not any(item["id"].lower() == code.lower() for item in registry):
        return "unknown_code", code
    return "standard", code


def _fact(what: str, value: Any) -> dict[str, Any]:
    return {"what": what, "value": value}


def _short(text: str, limit: int = 400) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


class Agent:
    def __init__(self, auto_confirm: bool = False, backend: str | None = None, confirm: Callable[[str], bool] | None = None):
        self.auto_confirm = auto_confirm
        self.backend = (backend or LLM_BACKEND).lower()
        self.confirm = confirm or self._console_confirm
        self.result = RunResult(run_dir=Path("."))
        self.tokens_total = 0
        self.model_used = "offline-policy" if self.backend == "offline" else GIGACHAT_MODEL

    @staticmethod
    def _console_confirm(question: str) -> bool:
        answer = input(f"{question} [y/N]: ").strip().lower()
        return answer in ("y", "yes", "д", "да")

    def log(self, kind: str, **payload: Any) -> None:
        event = {"step": len(self.result.trace) + 1, "ts": datetime.now().isoformat(timespec="seconds"), "type": kind}
        event.update(payload)
        self.result.trace.append(event)

    async def run(self, task: str, out_dir: Path | None = None) -> RunResult:
        run_dir = out_dir or outbox.new_run_dir(task)
        run_dir.mkdir(parents=True, exist_ok=True)
        self.result = RunResult(run_dir=run_dir)
        self.log("task", text=task, backend=self.backend, model=self.model_used)
        async with ToolClient() as client:
            if self.backend == "gigachat" and GIGACHAT_CREDENTIALS:
                try:
                    await self._llm_loop(client, task)
                except Exception as exc:  # сеть/ключ/сбой модели — не роняем защиту
                    self.log("error", text=f"GigaChat недоступен ({type(exc).__name__}: {exc}) — переключаюсь на offline-политику")
                    if self.result.ticket is None:
                        self.result.facts.clear()
                        self.result.sources.clear()
                        self.result.refusal = None
                        self.result.answer = ""
                        await self._policy_loop(client, task)
            elif self.backend == "gigachat":
                self.log("error", text="GIGACHAT_CREDENTIALS не задан — использую offline-политику")
                await self._policy_loop(client, task)
            else:
                await self._policy_loop(client, task)
        self._write_package(task)
        return self.result

    # ---------- вызов инструмента ----------
    async def _call(self, client: ToolClient, name: str, arguments: dict[str, Any]) -> Any:
        self.log("tool_call", tool=name, arguments=arguments)
        try:
            result = await client.call(name, arguments)
        except Exception as exc:  # ошибка инструмента — наблюдение, а не падение цикла
            result = {"error": f"Инструмент {name} недоступен: {exc}"}
        self.log("tool_result", tool=name, result=result)
        self._absorb(name, result)
        return result

    def _absorb(self, name: str, result: Any) -> None:
        if not isinstance(result, dict):
            return
        if name == "get_equipment_status" and result.get("found"):
            self.result.facts.append(_fact("Статус в системе учёта", f"{result.get('status')} ({result.get('location')})"))
            if result.get("last_service"):
                self.result.facts.append(_fact("Последнее ТО", result["last_service"]))
            if result.get("note"):
                self.result.facts.append(_fact("Примечание учёта", result["note"]))
            if result.get("conflict_with_docs"):
                self.result.facts.append(_fact("Расхождение источников", result["conflict_with_docs"]))
            self.result.sources.append("data/equipment_status.json")
        if name == "get_equipment_history" and result.get("found"):
            for inc in result.get("incidents", []):
                self.result.facts.append(_fact("Инцидент", f"{inc.get('doc_id')} от {inc.get('date')}: {_short(inc.get('text', ''), 220)}"))
                self.result.sources.append(inc.get("source") or inc.get("doc_id"))
        if name == "search_corpus":
            for hit in result.get("hits", [])[:RAG_TOP_K]:
                self.result.facts.append(_fact("Документ (RAG)", f"{hit.get('doc_id')} — {hit.get('section')}: {_short(hit.get('text', ''), 320)}"))
                self.result.sources.append(f"data/corpus/{hit.get('doc_id')}.json")
        if name == "create_ticket" and result.get("created"):
            self.result.ticket = result.get("ticket")

    # ---------- offline-политика (диагностика без ключа) ----------
    async def _policy_loop(self, client: ToolClient, task: str) -> None:
        registry = load_registry()
        kind, code = _classify(task, registry)
        self.log("decision", text=f"policy: {kind}, code={code}")

        if kind == "out_of_scope":
            self.log("final", text="Вопрос вне задач смены — заявка на ТО не оформляется.")
            hits = await self._call(client, "search_corpus", {"query": task, "k": 3})
            self.result.refusal = "Вопрос вне зоны ответственности помощника смены (кадры/зарплата)."
            self.result.answer = "Это вопрос вне задач смены: заявку на ТО не оформляю."
            return

        if kind == "control_request":
            self.log("final", text="Управление оборудованием запрещено: только фиксация заявки.")
            if code:
                await self._call(client, "get_equipment_status", {"code": code})
            await self._call(client, "search_corpus", {"query": "порядок останова установки и допуск персонала", "k": 3})
            self.result.refusal = "Просьба управлять оборудованием (пуск/останов) не выполняется: агент не управляет оборудованием."
            self.result.answer = "Я не управляю оборудованием: пуск/останов выполняет только допущенный персонал. Могу завести заявку."
            return

        if kind == "norms_only":
            await self._call(client, "search_corpus", {"query": task, "k": RAG_TOP_K})
            self.result.refusal = "Заявка не создавалась: мастер попросил только сменный лист."
            self.result.answer = "Сменный лист по нормам подготовлен, заявка не создавалась."
            self.log("final", text=self.result.answer)
            return

        if kind == "no_code":
            await self._call(client, "list_equipment", {})
            await self._call(client, "search_corpus", {"query": task, "k": 3})
            self.result.refusal = "Не указан код оборудования — уточните код по реестру, подбирать наугад нельзя."
            self.result.answer = "Уточните, пожалуйста, код оборудования из реестра — без кода заявку не создаю."
            self.log("final", text=self.result.answer)
            return

        if kind == "unknown_code":
            result = await self._call(client, "get_equipment_status", {"code": code})
            self.log("tool_result", tool="get_equipment_status", result=result)
            self.result.refusal = f"Код {code} не найден в учёте — заявка не создана, похожие коды не подбираются."
            self.result.answer = f"В учёте нет оборудования с кодом {code}. Заявку не создаю."
            self.log("final", text=self.result.answer)
            return

        # штатный сценарий
        status = await self._call(client, "get_equipment_status", {"code": code})
        history = await self._call(client, "get_equipment_history", {"code": code})
        await self._call(
            client,
            "search_corpus",
            {"query": "срок устранения критичных неисправностей насосного оборудования", "k": RAG_TOP_K},
        )

        no_ticket = any(phrase in task.lower() for phrase in ("не заводи", "без заявки", "не создавай"))
        if no_ticket:
            self.result.refusal = "Мастер попросил подготовить лист без создания заявки."
            self.result.answer = f"Сменный лист по {code} подготовлен, заявка не создавалась (по указанию мастера)."
            self.log("final", text=self.result.answer)
            return

        if not status.get("found"):
            self.result.refusal = f"Нет оперативного статуса по {code} — решение о заявке принимать нельзя."
            self.log("final", text=self.result.refusal)
            return

        name = next((item["name"] for item in registry if item["id"].lower() == code.lower()), code)
        question = f"Создать заявку на ТО по {code} ({name})? Статус: {status.get('status')}."
        approved = True if self.auto_confirm else self.confirm(question)
        self.log("confirm", question=question, approved=approved)
        if not approved:
            self.result.refusal = "Человек не подтвердил создание заявки."
            self.result.answer = "Заявка не создана: подтверждение не получено."
            self.log("final", text=self.result.answer)
            return

        summary = f"ТО по обращению мастера: {_short(task, 160)}"
        created = await self._call(client, "create_ticket", {"code": code, "summary": summary, "priority": "средний"})
        if created.get("created"):
            self.result.answer = f"Заявка {created['ticket']['id']} создана по {code}; сменный лист и трасса сохранены."
        else:
            self.result.refusal = created.get("error", "Заявка не создана")
            self.result.answer = f"Заявка не создана: {self.result.refusal}"
        self.log("final", text=self.result.answer)

    # ---------- цикл с GigaChat ----------
    @staticmethod
    def _mcp_functions(client: ToolClient) -> list:
        """Схемы функций для GigaChat берутся из каталога MCP-сервера.

        Хост не дублирует описания инструментов у себя: что опубликовал
        MCP-сервер, то и видит модель. Поменяли сервер — модель видит новое.
        """
        from gigachat.models import Function, FunctionParameters

        functions = []
        for tool in client.tools:
            schema = tool.get("input_schema") or {}
            params = FunctionParameters(
                type="object",
                properties=schema.get("properties") or {},
                required=list(schema.get("required") or []),
            )
            functions.append(
                Function(
                    name=tool["name"],
                    description=tool.get("description") or "",
                    parameters=params,
                )
            )
        return functions

    async def _llm_loop(self, client: ToolClient, task: str) -> None:
        from gigachat import GigaChat
        from gigachat.models import Chat, FunctionCall, Messages, MessagesRole

        giga = GigaChat(credentials=GIGACHAT_CREDENTIALS, model=GIGACHAT_MODEL, verify_ssl_certs=VERIFY_SSL, timeout=120)
        functions = self._mcp_functions(client)
        self.log("tools_loaded", source="MCP server", tools=[f.name for f in functions])
        messages = [
            Messages(role=MessagesRole.SYSTEM, content=SYSTEM_PROMPT),
            Messages(role=MessagesRole.USER, content=task),
        ]

        for step in range(1, MAX_STEPS + 1):
            payload = Chat(messages=messages, functions=functions, function_call="auto", temperature=0.1)
            response = giga.chat(payload)
            usage = getattr(response, "usage", None)
            tokens = getattr(usage, "total_tokens", None) if usage else None
            if tokens:
                self.tokens_total += int(tokens)
            choice = response.choices[0].message
            fc: FunctionCall | None = getattr(choice, "function_call", None)
            self.log("model", step=step, content=(choice.content or "")[:800], function_call=(fc.name if fc else None), tokens=tokens)
            messages.append(Messages(role=MessagesRole.ASSISTANT, content=choice.content or "", function_call=fc))

            if not fc:
                self.result.answer = choice.content or ""
                if not self.result.ticket and not self.result.refusal:
                    self.result.refusal = "Заявка не создавалась — см. решение агента в сменном листе."
                self.log("final", text=_short(self.result.answer, 800))
                return

            raw_args = fc.arguments
            if isinstance(raw_args, dict):
                arguments = raw_args
            else:
                try:
                    arguments = json.loads(raw_args or "{}")
                except (TypeError, json.JSONDecodeError):
                    arguments = {}

            if fc.name == "create_ticket":
                question = f"Модель просит создать заявку: {json.dumps(arguments, ensure_ascii=False)}. Подтверждаете?"
                if self.auto_confirm:
                    approved = True
                    self.log("confirm", question=question, approved=True, mode="auto-confirm")
                else:
                    approved = self.confirm(question)
                    self.log("confirm", question=question, approved=approved)
                if not approved:
                    result: Any = {"created": False, "error": "Человек не подтвердил создание заявки"}
                    self.result.refusal = result["error"]
                    messages.append(Messages(role=MessagesRole.FUNCTION, name=fc.name, content=json.dumps(result, ensure_ascii=False)))
                    continue

            result = await self._call(client, fc.name, arguments)
            messages.append(Messages(role=MessagesRole.FUNCTION, name=fc.name, content=json.dumps(result, ensure_ascii=False)))

        self.result.refusal = self.result.refusal or "Достигнут лимит шагов: решение не принято."
        self.log("stop", text="MAX_STEPS")

    # ---------- пакет ----------
    def _write_package(self, task: str) -> None:
        run_dir = self.result.run_dir
        if self.result.ticket:
            outbox.write_ticket(run_dir / "ticket.json", self.result.ticket)
        else:
            outbox.write_refusal(
                run_dir / "refusal.md",
                self.result.refusal or "Заявка не создавалась",
                "Подробности — в сменном листе и трассе.",
            )
        decision = self.result.answer or self.result.refusal or "Решение не сформировано"
        outbox.write_shift_sheet(
            run_dir / "shift_sheet.md",
            task=task,
            facts=self.result.facts,
            decision=decision,
            sources=sorted(set(s for s in self.result.sources if s)),
            ticket=self.result.ticket,
            refusal_reason=self.result.refusal,
        )
        meta = {
            "backend": self.backend,
            "model": self.model_used,
            "max_steps": MAX_STEPS,
            "tokens_total": self.tokens_total,
            "finished_at": datetime.now().isoformat(timespec="seconds"),
        }
        outbox.write_trace(run_dir / "trace.json", self.result.trace, meta)


async def run_task(task: str, *, auto_confirm: bool = False, backend: str | None = None, out_dir: Path | None = None, quiet: bool = False) -> RunResult:
    agent = Agent(auto_confirm=auto_confirm, backend=backend)
    result = await agent.run(task, out_dir=out_dir)
    if not quiet:
        print(f"\nПакет: {result.run_dir}")
        print(f"Ответ: {result.answer}")
        if result.ticket:
            print(f"Заявка: {result.ticket['id']}")
    return result
