import argparse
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

# Функциональные слова, оформление карточек и общие для сериала слова.
# В самом задании продюсера они сохраняются.
STOP_WORDS = frozenset("""
a an the this that my his her it i we you they me our at and or for from to of
by in is are on with was were be has have who why how what where when do does
s as can after before out up into about new inspector inspection case
category description status demonstration data
""".split())


def tokenize(text):
    """Разбивает текст на отдельные слова."""
    return re.findall(r"[a-zA-Zа-яА-ЯёЁ]+", text.lower())


def load_documents(folder=None):
    """Загружает все Markdown-файлы из базы знаний."""
    documents = []

    for file_path in sorted((folder or KNOWLEDGE_BASE).glob("topic_*.md")):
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


def search_context(query, top_k=3, *, folder=None, baseline=False):
    """Ранжирует архив. При baseline=True используются исходные правила поиска."""
    tokens = tokenize(query)
    if not baseline:
        tokens = list(dict.fromkeys(t for t in tokens if t not in STOP_WORDS))
    if not tokens or top_k <= 0:
        return []

    documents = load_documents(folder)
    # Одно общее слово в длинном запросе не различает похожие карточки.
    # Например, "hotel" подходит для обзора всех выпусков про отель,
    # а "hotel parking fees" требует данных именно о парковке.
    common = set()
    if not baseline and len(tokens) > 1:
        counts = Counter(t for doc in documents for t in set(doc["tokens"]))
        common = {term for term in tokens if counts[term] > 1}

    results = []
    for doc in documents:
        matches = set(tokens).intersection(doc["tokens"])
        if not matches or (len(matches) == 1 and matches <= common):
            continue
        score = bm25_score(tokens, doc, documents)
        if score >= MIN_SCORE or (not baseline and len(tokens) == 1):
            results.append({"name": doc["name"], "score": score, "text": doc["text"]})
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


def build_context(query, top_k=3, *, brief=None):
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

    if brief is None:
        mode = "Обычный выпуск. Без брендов, рекламы и призывов к покупке."
    elif brief.strip():
        mode = "Интеграция. Данные брифа для проверки продюсером.\n" + brief.strip()
    else:
        mode = "Интеграция. Бриф отсутствует. Запросить у продюсера товар и подтверждённые свойства."
    context_parts = [
        "КОНТЕКСТ ДЛЯ ПОДГОТОВКИ СЦЕНАРИЯ",
        "ЗАДАНИЕ ПРОДЮСЕРА",
        query.strip(),
        mode,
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
            "КАРТОЧКИ ИДЕЙ ДЛЯ СВЕРКИ ПОВТОРОВ (НЕ ПОДТВЕРЖДАЮТ ФАКТЫ О ТОВАРЕ)"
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
    parser = argparse.ArgumentParser(description="Материалы для сценария The Inspector")
    parser.add_argument("--ad", action="store_true", help="Запросить бриф отдельно для каждого выпуска")
    args = parser.parse_args()
    print("Сборка контекста для виртуального блогера")
    print("Введите запрос продюсера. Для выхода напишите exit.")

    while True:
        query = input("\nЗапрос: ").strip()

        if query.lower() in ("exit", "выход"):
            break

        if not tokenize(query):
            print("Введите непустой запрос.")
            continue

        brief = input("Демонстрационный бриф: ") if args.ad else None
        context = build_context(query, brief=brief)

        print("\nСОБРАННЫЙ КОНТЕКСТ:")
        print("-" * 50)
        print(context)
        print("-" * 50)


if __name__ == "__main__":
    main()
