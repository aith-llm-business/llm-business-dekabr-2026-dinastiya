
import math
import re
from pathlib import Path
from collections import Counter


# Путь к папке с материалами
PROJECT_DIR = Path(__file__).resolve().parent.parent
KNOWLEDGE_BASE = PROJECT_DIR / "knowledge_base"


def tokenize(text):
    """Разбивает текст на отдельные слова."""
    return re.findall(r"[a-zA-Zа-яА-ЯёЁ]+", text.lower())


def load_documents():
    """Загружает все Markdown-файлы из базы знаний."""
    documents = []

    for file_path in KNOWLEDGE_BASE.glob("*.md"):
        text = file_path.read_text(encoding="utf-8")

        documents.append({
            "name": file_path.name,
            "text": text,
            "tokens": tokenize(text)
        })

    return documents


def bm25_score(query_tokens, document, documents, k1=1.5, b=0.75):
    """Вычисляет релевантность документа запросу по BM25."""
    doc_tokens = document["tokens"]
    doc_length = len(doc_tokens)

    if doc_length == 0:
        return 0.0

    average_length = sum(
        len(doc["tokens"]) for doc in documents
    ) / len(documents)

    frequencies = Counter(doc_tokens)
    score = 0.0

    for term in query_tokens:
        frequency = frequencies[term]

        if frequency == 0:
            continue

        document_frequency = sum(
            1 for doc in documents
            if term in set(doc["tokens"])
        )

        inverse_frequency = math.log(
            1 + (len(documents) - document_frequency + 0.5)
            / (document_frequency + 0.5)
        )

        numerator = frequency * (k1 + 1)
        denominator = frequency + k1 * (
            1 - b + b * doc_length / average_length
        )

        score += inverse_frequency * numerator / denominator

    return score


def search_context(query, top_k=3):
    """Находит наиболее подходящие документы."""
    documents = load_documents()

    if not documents:
        return []

    query_tokens = tokenize(query)

    if not query_tokens:
        return []

    results = []

    for document in documents:
        score = bm25_score(query_tokens, document, documents)

        results.append({
            "name": document["name"],
            "score": score,
            "text": document["text"]
        })

    results.sort(key=lambda item: item["score"], reverse=True)

    return [
        result for result in results[:top_k]
        if result["score"] >= 2.0
    ]


def main():
    print("Поиск по базе знаний виртуального блогера")
    print("Введите тему или вопрос. Для выхода напишите exit.")

    while True:
        query = input("\nВаш запрос: ").strip()

        if query.lower() in ("exit", "выход"):
            break

        results = search_context(query)

        if not results:
            print("Подходящие материалы не найдены.")
            continue

        print("\nНайденные материалы:")

        for result in results:
            print(f"\nФайл: {result['name']}")
            print(f"Оценка релевантности: {result['score']:.3f}")
            print(result["text"])


if __name__ == "__main__":
    main()
