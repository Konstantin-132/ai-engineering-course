# ai-engineering-course

Репозиторий курса «ИИ в ПромТехе» (СПбГУТ): практики модулей 0–7 и финальный
проект «Помощник смены ПромТеха» (модуль 8).

## Что в репозитории

| Модуль | Тема | Ключевые файлы | Состояние |
|---|---|---|---|
| `module_00` | Первый вызов LLM: GigaChat и HuggingFace | `hello_llm.py` | код готов, нужен ключ GigaChat/HF для прогона |
| `module_01` | Клиент LLM, токены, замер стоимости | `llm_client.py` | код готов, нужен ключ |
| `module_02` | Промпт-инжиниринг, структурированный вывод | `prompt_lab.py`, `structured_output.py` | код готов, нужен ключ |
| `module_03` | Корпус, парсинг документов, эмбеддинги, векторный поиск | `parse_documents.py`, `generate_corpus.py`, `embeddings_demo.py`, `ingestion.py`, `vector_store.py` | **прогнано локально**: корпус 4 внешних документа, 919 чанков, multilingual-модель, зазор 0.394 |
| `module_04` | RAG-ассистент, оценка качества, конфликт версий | `rag_assistant.py`, `evaluate_rag.py`, `vector_store.py` | индекс собран (921 чанк), порог 0.50, `resolve_conflicts` проверен на реальной выдаче |
| `module_05` | LCEL-цепочки, диалог с памятью, маршрутизация | `simple_chain.py`, `rag_lcel.py`, `multi_chain.py` | офлайн-проверка пройдена, маршрутизатор 19/20 |
| `module_06` | MCP-сервер и хост | `mcp_server_basic.py`, `check_mcp.py`, `shift_review_m12.py` | **MCP-протокол проверен** (`check_mcp.py`), нужен ключ для LLM-хоста |
| `module_07` | Агент с инструментами, оценка агентного поведения | `tool_use_native.py`, `agent_eval.py` | цикл агента проверен подменой модели: подтверждение, отказ, лимит шагов |
| `module_08` | Финальный проект «Помощник смены ПромТеха» | `agent.py`, `mcp_server.py`, `rag.py`, `demo.py` | **работает офлайн**, прогон A–H пройден |

## Финальный проект (М8)

Система закрывает обращение мастера смены: собирает факты из системы учёта и
корпуса документов через **MCP** и **RAG**, при необходимости оформляет заявку
только после подтверждения человека и сохраняет пакет результата (заявка или
отказ, сменный лист, трасса шагов).

- [`module_08/README.md`](module_08/README.md) — архитектура и запуск;
- [`module_08/REPORT.md`](module_08/REPORT.md) — записка к проекту;
- [`module_08/outbox/demo/`](module_08/outbox/demo/) — примеры прогонов ситуаций A–H;
- [`module_08/BRIEF.md`](module_08/BRIEF.md), [`module_08/ACCEPTANCE.md`](module_08/ACCEPTANCE.md) — задание и приёмка.

Быстрый старт:

```bash
cd module_08
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env      # вписать GIGACHAT_CREDENTIALS
python app.py --offline "По насосу НМ-205 проверь статус и историю"
python demo.py
```

Ключ GigaChat хранится в `.env` и не попадает в git.

## Как запускать модули 3–4 без Docker

Векторная база Qdrant умеет работать в embedded-режиме (локальная папка,
без сервера и веб-интерфейса) — флаг `--embedded`:

```bash
cd module_03
python parse_documents.py          # скачать и распарсить внешние документы
python generate_corpus.py          # сгенерировать внутренние документы (нужен ключ)
python ingestion.py --embedded     # собрать индекс
python vector_store.py --embedded  # поиск, контрольные вопросы, порог
python embeddings_demo.py          # сравнение моделей эмбеддингов

cd ../module_04
python evaluate_rag.py --embedded            # разметка + LLM-as-Judge
python evaluate_rag.py --embedded --sweep    # перебор CHUNK_SIZE/OVERLAP
python evaluate_rag.py --embedded --conflict # конфликт версий регламента
```

## Проверки без ключей и сети

```bash
python module_05/multi_chain.py --dry   # маршрутизация по 20 контрольным случаям
python module_06/check_mcp.py           # MCP-сервер по протоколу: tools + resources
python module_06/shift_review_m12.py    # сценарии смены и разбор audit_log.jsonl
```

## Окружение

Python 3.11, зависимости по модулям — в `requirements.txt` каждого модуля.
Модули 3–4 требуют `sentence-transformers` (torch CPU) и `qdrant-client`;
модули 5–8 — `langchain-core`, `langchain-gigachat`, `gigachat`, `mcp`,
`python-dotenv`. Ключи и токены — только в `.env` (в `.gitignore`).
