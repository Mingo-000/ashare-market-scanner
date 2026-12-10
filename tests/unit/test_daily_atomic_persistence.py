import csv,json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from ashare.storage.daily_atomic import publish_daily_snapshot,sha256_file,_recover,_tmp,_validate
def rows(close="10.5"):
 return [{"date":"2026-12-08","code":"sh.600000","name":"浦发银行","open":"10","high":"11","low":"9","close":close,"volume":"100","amount":"1000","tradestatus":"1"}]
class DailyAtomicPersistenceTests(unittest.TestCase):
 def pub(self,root,data,v):
  return publish_daily_snapshot(root/"boards"/"main_sh"/"daily"/"2026-12-08.csv",data,board="main_sh",trade_date="2026-12-08",collected_at_bj="2026-12-10T15:31:00+08:00",collection_version=v,run_id="offline",run_attempt="1",code_sha="a"*40)
 def test_first_write_manifest_sha(self):
  with tempfile.TemporaryDirectory() as t:
   r=self.pub(Path(t),rows(),"v1"); m=json.loads(Path(r["manifest_path"]).read_text()); self.assertEqual(sha256_file(r["snapshot_path"]),r["snapshot_sha256"]); self.assertEqual(m["dates"]["2026-12-08"]["current"]["sha256"],r["snapshot_sha256"]); self.assertEqual(sha256_file(r["manifest_path"]),r["manifest_sha256"])
 def test_recollect_archives_old(self):
  with tempfile.TemporaryDirectory() as t:
   a=self.pub(Path(t),rows(),"v1"); b=self.pub(Path(t),rows("10.8"),"v2"); e=json.loads(Path(b["manifest_path"]).read_text())["dates"]["2026-12-08"]; self.assertNotEqual(a["snapshot_sha256"],b["snapshot_sha256"]); self.assertEqual(e["current"]["overwritten_rows"],1); self.assertEqual(e["versions"][0]["sha256"],a["snapshot_sha256"]); self.assertEqual(sha256_file(e["versions"][0]["archived_file"]),a["snapshot_sha256"])
 def test_invalid_new_data_keeps_old(self):
  with tempfile.TemporaryDirectory() as t:
   a=self.pub(Path(t),rows(),"v1"); p=Path(a["snapshot_path"]); old=p.read_bytes()
   with self.assertRaises(RuntimeError): self.pub(Path(t),rows("0"),"v2")
   self.assertEqual(p.read_bytes(),old)
 def test_manifest_failure_rolls_back(self):
  with tempfile.TemporaryDirectory() as t:
   root=Path(t); a=self.pub(root,rows(),"v1"); p=Path(a["snapshot_path"]); old=p.read_bytes(); real=os.replace; flag={"done":False}
   def fail(src,dst):
    if Path(dst).name=="manifest.json" and not flag["done"]: flag["done"]=True; raise OSError("injected")
    return real(src,dst)
   with patch("ashare.storage.daily_atomic.os.replace",side_effect=fail):
    with self.assertRaises(OSError): self.pub(root,rows("10.9"),"v2")
   self.assertEqual(p.read_bytes(),old); m=json.loads((p.parent/"manifest.json").read_text()); self.assertEqual(m["dates"]["2026-12-08"]["current"]["sha256"],a["snapshot_sha256"])
 def test_interrupted_publish_recovers(self):
  with tempfile.TemporaryDirectory() as t:
   root=Path(t); a=self.pub(root,rows(),"v1"); b=self.pub(root,rows("10.6"),"v2"); p=Path(b["snapshot_path"]); backup=p.parent/"versions"/"2026-12-08"/(b["snapshot_sha256"]+".csv"); backup.parent.mkdir(parents=True,exist_ok=True); backup.write_bytes(p.read_bytes())
   data=rows("10.7"); fd,staged=tempfile.mkstemp(dir=p.parent)
   with os.fdopen(fd,"w",newline="",encoding="utf-8-sig") as f:
    w=csv.DictWriter(f,fieldnames=("date","code","name","open","high","low","close","volume","amount","tradestatus")); w.writeheader(); w.writerows(data); f.flush(); os.fsync(f.fileno())
   _validate(staged,data,"2026-12-08"); new=sha256_file(staged); mt=_tmp(p.parent,".manifest.",b"{}"); jp=p.parent/".2026-12-08.publish-journal.json"; jp.write_text(json.dumps({"date":"2026-12-08","new_sha":new,"old_sha":b["snapshot_sha256"],"backup":str(backup),"manifest_temp":mt})); os.replace(staged,p); _recover(p,p.parent/"manifest.json",jp); self.assertEqual(sha256_file(p),b["snapshot_sha256"]); self.assertFalse(jp.exists())
 def test_overwrite_insert_counts(self):
  with tempfile.TemporaryDirectory() as t:
   root=Path(t); self.pub(root,rows(),"v1"); extra={"date":"2026-12-08","code":"sh.600001","name":"测试股","open":"5","high":"6","low":"4","close":"5.5","volume":"20","amount":"100","tradestatus":"1"}; r=self.pub(root,rows("10.6")+[extra],"v2"); self.assertEqual(r["overwritten_rows"],1); self.assertEqual(r["inserted_rows"],1)
if __name__=="__main__": unittest.main()
