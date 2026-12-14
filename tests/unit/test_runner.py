from __future__ import annotations

import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from ashare.orchestration import runner


class RunnerAuctionPoolTests(unittest.TestCase):
    def test_auction_pool_prints_result_with_explicit_trade_date(self):
        result = {"status": "PASS", "trade_date": "2026-12-11"}
        output = StringIO()
        with (
            patch.dict(os.environ, {"TRADE_DATE": ""}),
            patch(
                "ashare.collectors.preparation.auction_pool.build_prior_limit_up_pool_snapshot",
                return_value=result,
            ) as build,
            redirect_stdout(output),
        ):
            code = runner.main(["--task", "auction-pool", "--trade-date", "2026-12-11"])
        self.assertEqual(code, 0)
        build.assert_called_once_with("2026-12-11")
        self.assertEqual(json.loads(output.getvalue()), result)

    def test_auction_pool_reads_current_manifest_when_trade_date_is_unset(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "universe").mkdir()
            (root / "universe" / "current_manifest.json").write_text(
                json.dumps({"as_of_date": "2026-12-11"}), encoding="utf-8"
            )
            result = {"status": "PASS", "trade_date": "2026-12-11"}
            output = StringIO()
            with (
                patch.dict(os.environ, {"TRADE_DATE": ""}),
                patch("ashare.storage.paths.universe_data_root", return_value=root),
                patch(
                    "ashare.collectors.preparation.auction_pool.build_prior_limit_up_pool_snapshot",
                    return_value=result,
                ) as build,
                redirect_stdout(output),
            ):
                code = runner.main(["--task", "auction-pool"])
            self.assertEqual(code, 0)
            build.assert_called_once_with("2026-12-11")
            self.assertEqual(json.loads(output.getvalue()), result)


if __name__ == "__main__":
    unittest.main()
