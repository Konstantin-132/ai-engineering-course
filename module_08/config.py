"""Общие настройки проекта «Помощник смены ПромТеха» (М8)."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
CORPUS_DIR = DATA_DIR / "corpus"
OUTBOX_DIR = BASE_DIR / "outbox"
INDEX_DIR = DATA_DIR / ".index"
INDEX_FILE = INDEX_DIR / "bm25_index.json"
TICKETS_FILE = DATA_DIR / "tickets.json"
STATUS_FILE = DATA_DIR / "equipment_status.json"
REGISTRY_FILE = DATA_DIR / "equipment_registry.json"

load_dotenv(BASE_DIR / ".env")

LLM_BACKEND = os.getenv("LLM_BACKEND", "gigachat").strip().lower()
GIGACHAT_CREDENTIALS = os.getenv("GIGACHAT_CREDENTIALS", "").strip()
GIGACHAT_MODEL = os.getenv("GIGACHAT_MODEL", "GigaChat-2").strip()
MAX_STEPS = int(os.getenv("MAX_STEPS", "8"))
RAG_TOP_K = int(os.getenv("RAG_TOP_K", "4"))
VERIFY_SSL = os.getenv("GIGACHAT_VERIFY_SSL", "false").strip().lower() in ("1", "true", "yes")
