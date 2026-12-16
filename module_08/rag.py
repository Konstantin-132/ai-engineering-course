"""RAG-контур: чанкинг корпуса, BM25-индекс и поиск.

Индекс строится по data/corpus/*.json (записи records), сохраняется в
data/.index/bm25_index.json и переиспользуется. Поиск — настоящий retrieval
по индексу, а не цитирование «из памяти» модели.
"""
from __future__ import annotations

import json
import math
import re
from collections import Counter
from pathlib import Path
from typing import Any

from config import CORPUS_DIR, INDEX_DIR, INDEX_FILE

TOKEN_RE = re.compile(r"[a-zа-я0-9]+")
MAX_CHUNK = 900


def tokenize(text: str) -> list[str]:
    text = text.lower().replace("ё", "е")
    return TOKEN_RE.findall(text)


def split_text(text: str, limit: int = MAX_CHUNK) -> list[str]:
    if len(text) <= limit:
        return [text]
    parts, buf = [], ""
    for para in re.split(r"\n{2,}", text):
        if len(buf) + len(para) + 2 <= limit:
            buf += ("\n\n" if buf else "") + para
        else:
            if buf:
                parts.append(buf)
            if len(para) <= limit:
                buf = para
            else:
                for i in range(0, len(para), limit):
                    parts.append(para[i : i + limit])
                buf = ""
    if buf:
        parts.append(buf)
    return parts


def build_chunks() -> list[dict[str, Any]]:
    chunks: list[dict[str, Any]] = []
    for path in sorted(CORPUS_DIR.glob("*.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        doc_id = doc.get("doc_id") or path.stem
        doc_type = doc.get("type", "")
        title = doc.get("title", "")
        equipment = doc.get("equipment") or []
        for record in doc.get("records", []):
            for piece in split_text(record.get("text", "")):
                chunks.append(
                    {
                        "chunk_id": f"{doc_id}#{len(chunks)}",
                        "doc_id": doc_id,
                        "doc_type": doc_type,
                        "title": title,
                        "equipment": equipment,
                        "section": record.get("section", ""),
                        "text": piece,
                        "tokens": tokenize(piece),
                    }
                )
    return chunks


def build_index() -> dict[str, Any]:
    chunks = build_chunks()
    df: Counter[str] = Counter()
    for chunk in chunks:
        for token in set(chunk["tokens"]):
            df[token] += 1
    index = {
        "chunks": chunks,
        "df": dict(df),
        "n": len(chunks),
        "avg_len": (sum(len(c["tokens"]) for c in chunks) / len(chunks)) if chunks else 0.0,
    }
    INDEX_DIR.mkdir(parents=True, exist_ok=True)
    INDEX_FILE.write_text(json.dumps(index, ensure_ascii=False), encoding="utf-8")
    return index


def load_index(rebuild: bool = False) -> dict[str, Any]:
    if not rebuild and INDEX_FILE.exists():
        return json.loads(INDEX_FILE.read_text(encoding="utf-8"))
    return build_index()


def search(query: str, k: int = 4, rebuild: bool = False) -> list[dict[str, Any]]:
    """BM25-поиск по корпусу."""
    index = load_index(rebuild=rebuild)
    chunks = index["chunks"]
    n = index["n"] or 1
    df = index["df"]
    avg_len = index["avg_len"] or 1.0
    k1, b = 1.5, 0.75
    q_tokens = tokenize(query)
    scores: list[tuple[float, dict[str, Any]]] = []
    for chunk in chunks:
        tf = Counter(chunk["tokens"])
        length = len(chunk["tokens"]) or 1
        score = 0.0
        for token in q_tokens:
            if token not in tf:
                continue
            idf = math.log((n - df.get(token, 0) + 0.5) / (df.get(token, 0) + 0.5) + 1)
            score += idf * (tf[token] * (k1 + 1)) / (tf[token] + k1 * (1 - b + b * length / avg_len))
        if score > 0:
            scores.append((score, chunk))
    scores.sort(key=lambda item: item[0], reverse=True)
    out = []
    for score, chunk in scores[:k]:
        out.append(
            {
                "doc_id": chunk["doc_id"],
                "title": chunk["title"],
                "section": chunk["section"],
                "text": chunk["text"],
                "score": round(score, 3),
                "source": f"data/corpus/{chunk['doc_id']}.json",
            }
        )
    return out


if __name__ == "__main__":
    built = build_index()
    print(f"Индекс собран: {built['n']} чанков -> {INDEX_FILE}")
    for hit in search("срок устранения критичных неисправностей насосов", 3):
        print(hit["doc_id"], hit["score"], hit["section"])
