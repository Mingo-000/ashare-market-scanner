import unittest
from ashare.reporting.chart_selection import select_chart_candidates
def c(code,score): return {"code":code,"score_total":score,"final_candidate":True}
class ChartSelectionTests(unittest.TestCase):
    def test_released_quota_only_moves_among_selected_boards(self):
        boards=[{"board":"main_sh","candidates":[c("600001",50)]},
                {"board":"main_sz","candidates":[c(f"000{i:03d}",90-i) for i in range(20)]},
                {"board":"chinext","candidates":[c("300001",95)]},
                {"board":"star","candidates":[c("688001",99)]}]
        result=select_chart_candidates(boards,("main_sh","main_sz","chinext","star"))
        self.assertEqual(result["summary"]["selected_capacity"],40)
        self.assertEqual(result["summary"]["selected_candidate_count"],23)
        self.assertEqual(sum(x["chart_selected"] for x in boards[1]["candidates"]),20)
    def test_single_board_capacity_is_only_its_own_quota(self):
        boards=[{"board":"main_sh","candidates":[c(str(i),i) for i in range(20)]}]
        result=select_chart_candidates(boards,("main_sh",))
        self.assertEqual(result["summary"]["selected_capacity"],12)
        self.assertEqual(result["summary"]["selected_candidate_count"],12)
    def test_low_scores_are_not_gated_and_total_is_capped(self):
        boards=[{"board":b,"candidates":[c(f"{b}-{i}",i) for i in range(20)]}
                for b in ("main_sh","main_sz","chinext","star")]
        result=select_chart_candidates(boards,("main_sh","main_sz","chinext","star"))
        self.assertEqual(result["summary"]["selected_candidate_count"],40)
        self.assertTrue(any(x["chart_selected"] and x["score_total"]<80 for b in boards for x in b["candidates"]))
if __name__ == "__main__": unittest.main()
