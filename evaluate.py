
import sys
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_DIR / "src"))

from context_builder import search_context


# Тестовые запросы и документы, которые должны находиться
TEST_CASES = [
    {
        "query": "British afternoon tea",
        "expected": "topic_01_afternoon_tea.md"
    },
    {
        "query": "London Underground buses",
        "expected": "topic_02_london_transport.md"
    },
    {
        "query": "British weather expressions rain",
        "expected": "topic_03_weather.md"
    },
    {
        "query": "coastal walks seaside UK",
        "expected": "topic_04_coastal_walks.md"
    }
]


def evaluate():
    hits = 0

    print("Оценка качества поиска")
    print("-" * 45)

    for case in TEST_CASES:
        results = search_context(case["query"], top_k=3)

        found_names = [item["name"] for item in results]
        expected = case["expected"]

        if expected in found_names:
            hits += 1
            rank = found_names.index(expected) + 1
            print(f"OK: {case['query']} — место {rank}")
        else:
            print(f"MISS: {case['query']}")
            print(f"Ожидался файл: {expected}")
            print(f"Найдены файлы: {found_names}")

    hit_rate = hits / len(TEST_CASES) * 100

    print("-" * 45)
    print(f"Найдено правильных документов: {hits}/{len(TEST_CASES)}")
    print(f"Hit Rate@3: {hit_rate:.1f}%")


if __name__ == "__main__":
    evaluate()
