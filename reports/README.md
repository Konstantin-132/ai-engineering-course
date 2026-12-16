# Следы прогонов

Логи локальных запусков: что именно проверено и с каким результатом.
Получены без ключей GigaChat и без сети — на заглушках, реальном корпусе
документов и реальной модели эмбеддингов.

| Файл | Что проверяет | Итог |
|---|---|---|
| `module_03_vector_store.log` | индекс Модуля 3 в embedded-Qdrant: поиск, контрольные вопросы, калибровка порога, сравнение с поиском по документам целиком | 8/8 нужный документ в тройке, модель multilingual, порог 0.40 |
| `module_04_conflict.log` | конфликт версий регламента и `resolve_conflicts` | устаревшая редакция (`REGL-GEN-01-OLD`, score 0.806) отброшена, осталась действующая 3.1 |
| `module_05_routing_dry.log` | маршрутизатор обращений по 20 контрольным случаям | 19/20 (единственный промах — известная ловушка «газета/газ») |
| `module_06_mcp_protocol.log` | MCP-сервер по протоколу через `mcp.ClientSession` | tools `get_equipment_status`, `create_incident`; resource `equipment://list`; отказы по роли, приоритету и неизвестному коду оборудования |
| `module_08_demo.log` | финальный проект: 8 ситуаций A–H | A, G, H — заявки; B, C, D, E, F — корректные отказы |

Как пересобрать:

```bash
cd module_03 && python ingestion.py --embedded && python vector_store.py --embedded
cd module_04 && python evaluate_rag.py --embedded --conflict
cd module_05 && python multi_chain.py --dry
cd module_06 && python check_mcp.py && python shift_review_m12.py
cd module_08 && python demo.py
```
