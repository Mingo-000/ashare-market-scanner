"""Maintain a separate Sina taxonomy snapshot and constituent dataset."""
from ashare.storage.paths import data_root
from ashare.collectors.market_context_sina import MarketConstituentsCollector, SinaClient

class _FilteredSinaClient(SinaClient):
    sector_type = None
    def get_sector_spot(self):
        return [row for row in super().get_sector_spot() if row["sector_type"] == self.sector_type]
    def get_board_tree(self):
        return [row for row in super().get_board_tree() if row["sector_type"] == self.sector_type]

class ConceptPoolCollector:
    sector_type = "concept"
    def __init__(self):
        client = _FilteredSinaClient()
        client.sector_type = self.sector_type
        root = data_root() / "market_context" / "sina_sectors" / self.sector_type
        self.collector = MarketConstituentsCollector(data_dir=root, client=client)
    def collect(self, trade_date=None, mode="weekly"):
        return self.collector.collect_members_snapshot(trade_date, mode=mode)
