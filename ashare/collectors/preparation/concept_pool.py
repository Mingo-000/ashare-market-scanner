"""Collect one Sina board taxonomy and its constituents into its own snapshot tree."""
from ashare.storage.paths import data_root
from ashare.collectors.market_context_sina import MarketConstituentsCollector

class ConceptPoolCollector:
    sector_type = "concept"

    def __init__(self):
        root = data_root() / "market_context" / "sina_sectors" / self.sector_type
        self.collector = MarketConstituentsCollector(data_dir=root)

    def collect(self, trade_date=None, mode="weekly"):
        return self.collector.collect_members_snapshot(
            trade_date=trade_date, mode=mode, sector_type=self.sector_type
        )
