import unittest

from ashare.diagnostics.sina_market_context_smoke import count_mismatch_labels


class SinaSmokeStatusTests(unittest.TestCase):
    def test_reports_sample_count_mismatch(self):
        report = {
            "sample_members": {
                "industry": {"count_match": True},
                "concept": {"count_match": False},
            },
            "duplicate_probe": {"source_count_matches_unique": True},
        }
        self.assertEqual(count_mismatch_labels(report), ["sample_members.concept"])

    def test_reports_duplicate_probe_count_mismatch(self):
        report = {
            "sample_members": {"industry": {"count_match": True}},
            "duplicate_probe": {"source_count_matches_unique": False},
        }
        self.assertEqual(count_mismatch_labels(report), ["duplicate_probe"])

    def test_user_accepted_new_swzz_155_override_is_not_a_smoke_failure(self):
        report = {
            "sample_members": {"industry": {"count_match": True}},
            "duplicate_probe": {
                "source_member_count": 153,
                "accepted_member_count": 155,
                "unique_codes": 155,
                "source_count_matches_unique": False,
                "accepted_count_matches_unique": True,
            },
        }
        self.assertEqual(count_mismatch_labels(report), [])

    def test_no_mismatch_returns_empty_list(self):
        report = {
            "sample_members": {"industry": {"count_match": True}},
            "duplicate_probe": {"source_count_matches_unique": True},
        }
        self.assertEqual(count_mismatch_labels(report), [])


if __name__ == "__main__":
    unittest.main()
