import unittest
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import patch

from evaluate import evaluate, is_success


class EvaluationTests(unittest.TestCase):
    def test_all_references_required_in_any_order(self):
        self.assertTrue(is_success(["a", "b"], ["b", "x", "a"]))
        self.assertFalse(is_success(["a", "b"], ["a", "x", "y"]))

    def test_fourth_place_does_not_count(self):
        self.assertFalse(is_success(["a"], ["x", "y", "z", "a"]))

    def test_empty_result_must_match_expectation(self):
        self.assertTrue(is_success([], []))
        self.assertFalse(is_success([], ["x"]))
        self.assertFalse(is_success(["a"], []))

    @patch("evaluate.search_context", return_value=[])
    def test_correct_rejections_do_not_inflate_positive_rate(self, search):
        output = StringIO()
        with redirect_stdout(output):
            evaluate()
        self.assertIn("Все положительные: 0/8", output.getvalue())
        self.assertIn("Корректная пустая выдача: 2/2", output.getvalue())
        self.assertEqual(search.call_count, 10)
