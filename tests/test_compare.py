import unittest
from experiments.compare import _interval, host_key, split_id


class ProtocolTests(unittest.TestCase):
    def test_one_normalized_host_never_crosses_splits(self):
        direct = host_key("https://example.org/a")
        alias = host_key("http://www.EXAMPLE.org/b?a=1")
        self.assertEqual(direct, alias)
        self.assertEqual(split_id(direct), split_id(alias))
        self.assertIn(split_id(direct), {"dev", "test"})
        with self.assertRaises(ValueError):
            host_key("/missing-host")

    def test_bootstrap_keeps_paired_host_observations(self):
        rows = [
            {"id": "one", "f1": {"baseline": 0.5, "combined": 1.0}},
            {"id": "two", "f1": {"baseline": 1.0, "combined": 0.5}},
        ]
        results = _interval(rows, {"one": "same", "two": "same"})
        self.assertEqual(results, {"mean": 0.0, "lower_95": 0.0, "upper_95": 0.0})
