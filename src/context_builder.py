
import math
import re
from pathlib import Path
from collections import Counter


# Пути к папкам проекта
PROJECT_DIR = Path(__file__).resolve().parent.parent
KNOWLEDGE_BASE = PROJECT_DIR / "knowledge_base"

# Обязательные документы: добавляются в каждый собранный контекст
PROFILE_FILE = "blogger_profile.md"
RULES_FILE = "content_rules.md"

# Порог релевантности тематических документов
MIN_SCORE = 2.0


def tokenize(text):
    """Разбивает текст на отдельные слова."""
    return re.findall(r"[a-zA-Zа-яА-ЯёЁ]+", text.lower())


def load_documents():
    """Загружает все Markdown-файлы из базы знаний."""
    documents = []

    for file_path in sorted(KNOWLEDGE_BASE.glob("*.md")):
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

    if average_length == 0:
        return 0.0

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
    """Ищет подходящие материалы в архиве тем."""
    query_tokens = tokenize(query)

    if not query_tokens:
        return []

    # Ищем только среди тематических документов,
    # не включая профиль и общие правила.
    documents = [
        document for document in load_documents()
        if document["name"].startswith("topic_")
    ]

    if not documents:
        return []

    results = []

    for document in documents:
        score = bm25_score(query_tokens, document, documents)

        if score >= MIN_SCORE:
            results.append({
                "name": document["name"],
                "score": score,
                "text": document["text"]
            })

    results.sort(key=lambda item: item["score"], reverse=True)

    return results[:top_k]


def load_required_document(filename):
    """Загружает обязательный документ по его имени."""
    file_path = KNOWLEDGE_BASE / filename

    if not file_path.exists():
        raise FileNotFoundError(
            f"Обязательный документ не найден: {filename}"
        )

    return file_path.read_text(encoding="utf-8")


def build_context(query, top_k=3):
    """
    Собирает единый контекст для дальнейшей передачи LLM.

    В контекст всегда входят профиль блогера и правила контента.
    Тематические материалы добавляются по результатам поиска BM25.
    """
    if not tokenize(query):
        return ""

    profile = load_required_document(PROFILE_FILE)
    rules = load_required_document(RULES_FILE)
    topic_results = search_context(query, top_k)

    context_parts = [
        "КОНТЕКСТ ДЛЯ ПОДГОТОВКИ СЦЕНАРИЯ",
        "",
        "ИСТОЧНИК: blogger_profile.md",
        profile,
        "",
        "ИСТОЧНИК: content_rules.md",
        rules
    ]

    if topic_results:
        context_parts.extend([
            "",
            "РЕЛЕВАНТНЫЕ МАТЕРИАЛЫ ИЗ АРХИВА"
        ])

        for result in topic_results:
            context_parts.extend([
                "",
                f"ИСТОЧНИК: {result['name']}",
                f"Оценка релевантности: {result['score']:.3f}",
                result["text"]
            ])
    else:
        context_parts.extend([
            "",
            "В архиве не найдены подходящие тематические материалы.",
            "Не следует придумывать сведения об архивных публикациях."
        ])

    return "\n".join(context_parts)


def main():
    print("Сборка контекста для виртуального блогера")
    print("Введите запрос продюсера. Для выхода напишите exit.")

    while True:
        query = input("\nЗапрос: ").strip()

        if query.lower() in ("exit", "выход"):
            break

        if not tokenize(query):
            print("Введите непустой запрос.")
            continue

        context = build_context(query)

        print("\nСОБРАННЫЙ КОНТЕКСТ:")
        print("-" * 50)
        print(context)
        print("-" * 50)


if __name__ == "__main__":
    main()
