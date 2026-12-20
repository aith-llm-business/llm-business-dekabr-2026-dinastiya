
import sys
import unittest
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_DIR / "src"))

from context_builder import search_context, build_context


class TestContextBuilder(unittest.TestCase):

    # Проверка поиска отдельных тем

    def test_afternoon_tea(self):
        results = search_context("British afternoon tea")
        self.assertTrue(results)
        self.assertEqual(results[0]["name"], "topic_01_afternoon_tea.md")

    def test_london_transport(self):
        results = search_context("London Underground buses")
        self.assertTrue(results)
        self.assertEqual(results[0]["name"], "topic_02_london_transport.md")

    def test_weather_expressions(self):
        results = search_context("British weather expressions rain")
        self.assertTrue(results)
        self.assertEqual(results[0]["name"], "topic_03_weather.md")

    def test_unknown_topic(self):
        results = search_context("quantum physics")
        self.assertEqual(results, [])

    # Проверка пограничных случаев

    def test_empty_search_query(self):
        results = search_context("")
        self.assertEqual(results, [])

    def test_empty_context_query(self):
        context = build_context("")
        self.assertEqual(context, "")

    # Проверка сборки единого контекста

    def test_context_contains_profile_and_rules(self):
        context = build_context("British afternoon tea")

        self.assertIn("blogger_profile.md", context)
        self.assertIn("content_rules.md", context)

    def test_context_contains_relevant_topic(self):
        context = build_context("British afternoon tea")

        self.assertIn("topic_01_afternoon_tea.md", context)
        self.assertIn("British afternoon tea", context)

    def test_unknown_topic_context_has_no_archive_materials(self):
        context = build_context("quantum physics")

        self.assertIn("blogger_profile.md", context)
        self.assertIn("content_rules.md", context)
        self.assertIn("В архиве не найдены подходящие тематические материалы", context)
        self.assertNotIn("ИСТОЧНИК: topic_", context)

    def test_ambiguous_query_includes_multiple_topics(self):
        query = "British travel London coastal walks"

        context = build_context(query)

        self.assertIn("topic_02_london_transport.md", context)
        self.assertIn("topic_04_coastal_walks.md", context)

if __name__ == "__main__":
    unittest.main()
