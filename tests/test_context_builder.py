
import sys
import unittest
from pathlib import Path

# Добавляем папку src, чтобы Python нашёл программу поиска
PROJECT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_DIR / "src"))

from context_builder import search_context


class TestContextBuilder(unittest.TestCase):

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


if __name__ == "__main__":
    unittest.main()
