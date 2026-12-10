"""Atomic daily snapshot publication with rollback and SHA-256 version history."""
import csv,hashlib,json,math,os,tempfile
from datetime import datetime,timezone
from pathlib import Path
FIELDS=("date","code","name","open","high","low","close","volume","amount","tradestatus")
BOARDS={"main_sh","main_sz","chinext","star"}
def sha256_file(p):
 h=hashlib.sha256()
 with Path(p).open("rb") as f:
  for b in iter(lambda:f.read(1048576),b""): h.update(b)
 return h.hexdigest()
def _fsync(p):
 try:
  fd=os.open(str(p),os.O_RDONLY)
  try: os.fsync(fd)
  finally: os.close(fd)
 except OSError: pass
def _tmp(folder,prefix,data):
 fd,n=tempfile.mkstemp(prefix=prefix,suffix=".tmp",dir=folder)
 try:
  with os.fdopen(fd,"wb") as f: f.write(data); f.flush(); os.fsync(f.fileno())
 except Exception:
  try: os.unlink(n)
  except FileNotFoundError: pass
  raise
 return n
def _manifest(p,board):
 if not p.exists(): return {"schema_version":1,"dataset":"four_board_daily_bars","board":board,"updated_at_utc":None,"dates":{}}
 m=json.loads(p.read_text(encoding="utf-8"))
 if m.get("schema_version")!=1 or m.get("board")!=board or not isinstance(m.get("dates"),dict): raise RuntimeError("Invalid daily manifest")
 return m
def _sha(m,date): return ((m.get("dates") or {}).get(date) or {}).get("current",{}).get("sha256")
def _recover(target,mp,jp):
 if not jp.exists(): return
 j=json.loads(jp.read_text()); m=json.loads(mp.read_text()) if mp.exists() else {}
 actual=sha256_file(target) if target.is_file() else None
 committed=_sha(m,j["date"])==j["new_sha"] and actual==j["new_sha"]
 if not committed and actual==j["new_sha"]:
  if j.get("old_sha"):
   backup=Path(j["backup"])
   if not backup.is_file() or sha256_file(backup)!=j["old_sha"]: raise RuntimeError("Missing verified rollback backup")
   temp=_tmp(target.parent,".rollback.",backup.read_bytes()); os.replace(temp,target); _fsync(target.parent)
  else: target.unlink(missing_ok=True); _fsync(target.parent)
 elif not committed and actual!=j.get("old_sha"): raise RuntimeError("Unexpected target SHA during recovery")
 try: Path(j["manifest_temp"]).unlink()
 except FileNotFoundError: pass
 jp.unlink(missing_ok=True); _fsync(target.parent)
def _old_rows(p):
 if not p.is_file(): return [],True
 try:
  with p.open(newline="",encoding="utf-8-sig") as f:
   r=csv.DictReader(f)
   if not r.fieldnames or not set(FIELDS).issubset(r.fieldnames): return [],False
   return list(r),True
 except (OSError,csv.Error,UnicodeError): return [],False
def _validate(p,rows,date):
 with Path(p).open(newline="",encoding="utf-8-sig") as f:
  r=csv.DictReader(f)
  if tuple(r.fieldnames or ())!=FIELDS: raise RuntimeError("CSV schema mismatch")
  actual=list(r)
 if len(actual)!=len(rows): raise RuntimeError("CSV row-count mismatch")
 keys=set()
 for x in actual:
  code=(x.get("code") or "").strip()
  if not code or x.get("date")!=date or (code,date) in keys: raise RuntimeError("Empty/duplicate code or wrong date")
  keys.add((code,date)); n={}
  for k in ("open","high","low","close","volume","amount"):
   try: n[k]=float(x[k])
   except (TypeError,ValueError,KeyError) as e: raise RuntimeError("Invalid "+k) from e
   if not math.isfinite(n[k]): raise RuntimeError("Non-finite "+k)
  if min(n[k] for k in ("open","high","low","close"))<=0 or n["high"]<max(n["open"],n["close"],n["low"]) or n["low"]>min(n["open"],n["close"],n["high"]): raise RuntimeError("Invalid OHLC")
  if n["volume"]<0 or n["amount"]<0 or x.get("tradestatus") not in {"0","1"}: raise RuntimeError("Invalid volume/amount/tradestatus")
 if keys!={(str(x.get("code","")),str(x.get("date",""))) for x in rows}: raise RuntimeError("CSV keys mismatch")
def publish_daily_snapshot(target,rows,*,board,trade_date,collected_at_bj,collection_version,run_id="",run_attempt="",code_sha=""):
 target=Path(target)
 if target.name!=trade_date+".csv" or target.parent.name!="daily" or board not in BOARDS: raise ValueError("Invalid daily target/board")
 target.parent.mkdir(parents=True,exist_ok=True); mp=target.parent/"manifest.json"; jp=target.parent/("."+trade_date+".publish-journal.json")
 _recover(target,mp,jp); rows=[dict(x) for x in rows]
 keys=[(str(x.get("code","")),str(x.get("date",""))) for x in rows]
 if not rows or any(not c or dt!=trade_date for c,dt in keys) or len(set(keys))!=len(keys): raise RuntimeError("Empty/duplicate/wrong-date snapshot")
 fd,staged=tempfile.mkstemp(prefix="."+trade_date+".",suffix=".tmp",dir=target.parent)
 try:
  with os.fdopen(fd,"w",newline="",encoding="utf-8-sig") as f:
   w=csv.DictWriter(f,fieldnames=FIELDS); w.writeheader(); w.writerows(sorted(rows,key=lambda x:str(x["code"]))); f.flush(); os.fsync(f.fileno())
  _validate(staged,rows,trade_date); new_sha=sha256_file(staged); m=_manifest(mp,board)
  exists=target.is_file(); old_sha=sha256_file(target) if exists else None; old,readable=_old_rows(target) if exists else ([],True); backup=None
  if exists:
   folder=target.parent/"versions"/trade_date; folder.mkdir(parents=True,exist_ok=True); backup=folder/(old_sha+".csv")
   if backup.exists():
    if sha256_file(backup)!=old_sha: raise RuntimeError("Archive SHA mismatch")
   else:
    tmp=_tmp(folder,".archive.",target.read_bytes())
    try:
     if sha256_file(tmp)!=old_sha: raise RuntimeError("Archive copy mismatch")
     os.replace(tmp,backup); _fsync(folder)
    finally:
     try: os.unlink(tmp)
     except FileNotFoundError: pass
  old_by={str(x.get("code","")):x for x in old}; new_by={str(x.get("code","")):x for x in rows}
  changed=sum(1 for c in old_by.keys()&new_by.keys() if any(str(old_by[c].get(k,""))!=str(new_by[c].get(k,"")) for k in FIELDS))
  inserted=len(new_by.keys()-old_by.keys()); removed=len(old_by.keys()-new_by.keys())
  prev=(m.get("dates") or {}).get(trade_date) or {}; history=list(prev.get("versions") or [])
  if exists and not any(x.get("sha256")==old_sha for x in history):
   oldrec=dict(prev.get("current") or {}); oldrec.update({"sha256":old_sha,"file":str(target),"archived_file":str(backup),"archived_at_utc":datetime.now(timezone.utc).isoformat(),"readable_for_row_diff":readable}); history.append(oldrec)
  current={"file":str(target),"sha256":new_sha,"row_count":len(rows),"collected_at_bj":collected_at_bj,"collection_version":collection_version,"run_id":run_id,"run_attempt":run_attempt,"code_sha":code_sha,"previous_sha256":old_sha,"overwritten_rows":changed,"inserted_rows":inserted,"removed_rows":removed}
  m.setdefault("dates",{})[trade_date]={"current":current,"versions":history}; m["updated_at_utc"]=datetime.now(timezone.utc).isoformat()
  mt=_tmp(target.parent,".manifest.",(json.dumps(m,ensure_ascii=False,indent=2,sort_keys=True)+"\n").encode())
  j={"date":trade_date,"new_sha":new_sha,"old_sha":old_sha,"backup":str(backup) if backup else None,"manifest_temp":mt}
  jt=_tmp(target.parent,".journal.",(json.dumps(j,ensure_ascii=False,indent=2)+"\n").encode()); os.replace(jt,jp); _fsync(target.parent)
  try:
   os.replace(staged,target); _fsync(target.parent); os.replace(mt,mp); _fsync(target.parent)
  except Exception: _recover(target,mp,jp); raise
  jp.unlink(missing_ok=True); _fsync(target.parent)
  return {"snapshot_path":str(target),"snapshot_sha256":new_sha,"manifest_path":str(mp),"manifest_sha256":sha256_file(mp),"collection_version":collection_version,"row_count":len(rows),"overwritten_rows":changed,"inserted_rows":inserted,"removed_rows":removed,"previous_sha256":old_sha,"archived_previous_path":str(backup) if backup else None}
 finally:
  try: os.unlink(staged)
  except FileNotFoundError: pass
