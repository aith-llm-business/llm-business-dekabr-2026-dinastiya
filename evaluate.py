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


TOP_K = 3
SHORT_CASES = [
    {"query": "London", "expected": ["topic_02_london_transport.md"]},
    {"query": "rain", "expected": ["topic_03_weather.md"]},
    {"query": "seaside", "expected": ["topic_04_coastal_walks.md"]},
]
EMPTY_RESULT_CASES = [
    {"query": "quantum physics", "expected": []},
    {"query": "", "expected": []},
]


def is_success(expected, found):
    """Все эталоны в первой тройке или строго пустая выдача."""
    if not expected:
        return not found
    return set(expected).issubset(found[:TOP_K])


def measure(cases):
    passed = 0
    for case in cases:
        query, expected = case["query"], case["expected"]
        found = [item["name"] for item in search_context(query, top_k=TOP_K)]
        success = is_success(expected, found)
        passed += int(success)
        print(f"{'PASS' if success else 'FAIL'} | {query!r} | {expected} | {found}")
    return passed


def summary(label, passed, total):
    print(f"{label}: {passed}/{total} ({passed / total:.1%})")


def evaluate():
    print("Статус | Запрос | Эталон | Файлы в порядке выдачи")
    baseline = measure(TEST_CASES)
    short = measure(SHORT_CASES)
    empty = measure(EMPTY_RESULT_CASES)

    print(f"\nВсе эталоны в топ-{TOP_K}")
    summary("Исходные", baseline, len(TEST_CASES))
    summary("Короткие", short, len(SHORT_CASES))
    summary("Все положительные", baseline + short, len(TEST_CASES) + len(SHORT_CASES))
    print()
    summary("Корректная пустая выдача", empty, len(EMPTY_RESULT_CASES))


if __name__ == "__main__":
    evaluate()
