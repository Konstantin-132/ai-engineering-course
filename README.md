# ai-engineering-course

Репозиторий курса «ИИ в ПромТехе» (СПбГУТ) и финального проекта.

## Финальный проект (М8): «Помощник смены ПромТеха»

Система закрывает обращение мастера смены: собирает факты из системы учёта и
корпуса документов через **MCP** и **RAG**, при необходимости оформляет заявку
только после подтверждения человека и сохраняет пакет результата (заявка или
отказ, сменный лист, трасса шагов).

Всё в [`module_08/`](module_08/):

- [`module_08/README.md`](module_08/README.md) — архитектура и запуск;
- [`module_08/REPORT.md`](module_08/REPORT.md) — записка к проекту;
- [`module_08/outbox/demo/`](module_08/outbox/demo/) — примеры прогонов ситуаций A–H;
- [`module_08/BRIEF.md`](module_08/BRIEF.md), [`ACCEPTANCE.md`](module_08/ACCEPTANCE.md) — задание и приёмка.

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
