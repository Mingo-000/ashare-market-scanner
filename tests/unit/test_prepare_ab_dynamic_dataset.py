import json
import unittest

from ashare.research.optimization.prepare_ab_dynamic_dataset import _json_event


class PrepareDynamicDatasetTests(unittest.TestCase):
    def test_forward_labels_are_separated_and_tuple_state_keys_are_json_safe(self):
        event = {
            "date": "2026-01-01", "board": "main_sh", "code": "sh.600001",
            "b_states": {(5, 2): {"decline_pct": 6.0}},
            "forward": {"1": 1.0, "5": 3.0},
        }
        feature, label = _json_event(event)
        self.assertNotIn("forward", feature)
        self.assertEqual(feature["b_states"], {"5:2": {"decline_pct": 6.0}})
        json.dumps(feature, ensure_ascii=False)
        json.dumps(label, ensure_ascii=False)
        self.assertEqual(label["forward"], {"1": 1.0, "5": 3.0})
        self.assertEqual(label["date"], feature["date"])
        self.assertEqual(label["code"], feature["code"])

    def test_source_event_is_not_mutated(self):
        event = {
            "date": "2026-01-01", "board": "star", "code": "sh.688001",
            "b_states": {}, "forward": {"1": None},
        }
        _json_event(event)
        self.assertIn("forward", event)
        self.assertEqual(event["b_states"], {})


if __name__ == "__main__":
    unittest.main()
