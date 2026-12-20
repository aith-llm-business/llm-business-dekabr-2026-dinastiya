
import sys
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_DIR / "src"))

from context_builder import search_context


# Тестовые запросы и ожидаемые документы
TEST_CASES = [
    {
        "query": "British afternoon tea",
        "expected": ["topic_01_afternoon_tea.md"]
    },
    {
        "query": "London Underground buses",
        "expected": ["topic_02_london_transport.md"]
    },
    {
        "query": "British weather expressions rain",
        "expected": ["topic_03_weather.md"]
    },
    {
        "query": "coastal walks seaside UK",
        "expected": ["topic_04_coastal_walks.md"]
    },
    {
        "query": "British travel London coastal walks",
        "expected": [
            "topic_02_london_transport.md",
            "topic_04_coastal_walks.md"
        ]
    }
]


def evaluate():
    successful_cases = 0

    print("ОЦЕНКА КАЧЕСТВА ПОИСКА")
    print("=" * 60)

    for number, case in enumerate(TEST_CASES, start=1):
        query = case["query"]
        expected = case["expected"]

        results = search_context(query, top_k=3)
        found_names = [item["name"] for item in results]

        # Для успешного прохождения все ожидаемые документы
        # должны присутствовать среди первых трёх результатов.
        missing = [
            name for name in expected
            if name not in found_names
        ]

        success = len(missing) == 0

        if success:
            successful_cases += 1
            status = "OK"
        else:
            status = "MISS"

        print(f"\nТест {number}: {status}")
        print(f"Запрос: {query}")
        print(f"Ожидаемые документы: {expected}")
        print(f"Найденные документы: {found_names}")

        for name in expected:
            if name in found_names:
                rank = found_names.index(name) + 1
                print(f"  {name}: место {rank}")
            else:
                print(f"  {name}: НЕ НАЙДЕН")

    hit_rate = successful_cases / len(TEST_CASES) * 100

    print("\n" + "=" * 60)
    print(f"Успешные тесты: {successful_cases}/{len(TEST_CASES)}")
    print(f"Hit Rate@3: {hit_rate:.1f}%")


if __name__ == "__main__":
    evaluate()
