import unittest

from ashare.research.replay.three_candidate import (
    parse_candidate_tokens,
    parse_publish_date,
    BOARDS,
)


class ThreeCandidateParsingTests(unittest.TestCase):
    def test_research_universe_excludes_chinext_and_star(self):
        self.assertEqual(BOARDS, ("main_sh", "main_sz"))
    def test_publish_date_ignores_inconsistent_weekday_annotation(self):
        self.assertEqual(parse_publish_date("11/8（周六晚）"), "2026-11-08")

    def test_invalid_publish_date_is_rejected(self):
        self.assertIsNone(parse_publish_date("02/30（周末）"))

    def test_candidate_tokens_keep_explicit_backup_separate(self):
        tokens = parse_candidate_tokens(
            "神州信息(000555)、电科网安(002268)、格尔软件(603232)；备选：四川长虹、中国长城"
        )
        self.assertEqual([item["name"] for item in tokens[:3]], ["神州信息", "电科网安", "格尔软件"])
        self.assertTrue(all(item["group"] == "core" for item in tokens[:3]))
        self.assertTrue(all(item["group"] == "backup" for item in tokens[3:]))

    def test_candidate_code_is_extracted_without_overwriting_name(self):
        tokens = parse_candidate_tokens("常山北明(000158)、金螳螂(000158，代码存疑)")
        self.assertEqual(tokens[0]["code"], "000158")
        self.assertEqual(tokens[1]["name"], "金螳螂")
        self.assertEqual(tokens[1]["code"], "000158")


if __name__ == "__main__":
    unittest.main()
