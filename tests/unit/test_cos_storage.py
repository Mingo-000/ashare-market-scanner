import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock
from ashare.storage.cos import CosConfigurationError, TencentCosStore
from ashare.storage.audit import record_audit_event

class CosStorageTests(unittest.TestCase):
    def test_requires_bucket(self):
        with self.assertRaises(CosConfigurationError):
            TencentCosStore(client=MagicMock(), bucket="")

    def test_upload_records_sha256_and_size(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample.bin"
            path.write_bytes(b"cos-test")
            digest = hashlib.sha256(b"cos-test").hexdigest()
            client = MagicMock()
            client.head_object.return_value = {"Metadata": {"sha256": digest}}
            store = TencentCosStore(client=client, bucket="unit-test")
            result = store.upload_file(path, "research/sample.bin")
            self.assertEqual(result["sha256"], digest)
            self.assertEqual(result["size"], 8)
            client.upload_file.assert_called_once()

    def test_rejects_traversal_keys(self):
        store = TencentCosStore(client=MagicMock(), bucket="unit-test")
        with self.assertRaises(ValueError):
            store.head_object("../outside")

    def test_audit_record_is_persisted_locally(self):
        with tempfile.TemporaryDirectory() as tmp:
            event = record_audit_event("cos.upload", details={"key": "x"}, local_root=tmp)
            saved = Path(event["local_path"]).read_text(encoding="utf-8")
            self.assertIn(event["event_id"], saved)
            self.assertIn("cos.upload", saved)

if __name__ == "__main__":
    unittest.main()
