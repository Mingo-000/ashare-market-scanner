"""Read-only comparison of Sina, Tencent, Tongdaxin and AKShare market data sources.

All outputs are isolated under ASHARE_DIAGNOSTICS_ROOT. No production data is read or written.
"""
from __future__ import annotations
import ast, csv, gzip, json, os, re, sys, time, traceback
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
import requests

ROOT = Path(os.getenv("ASHARE_DIAGNOSTICS_ROOT", "/var/lib/ashare-cloud-assets/runtime/diagnostics"))
BASE = ROOT / "market-source-comparison"
RUN = datetime.now(timezone.utc).astimezone().strftime("%Y%m%dT%H%M%S%z")
OUT = BASE / RUN
TIMEOUT = (8, 20)
HEADERS = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131 Safari/537.36",
           "Accept": "application/json,text/plain,*/*", "Referer": "https://finance.sina.com.cn/"}
SESSION = requests.Session()
SESSION.headers.update(HEADERS)
HTTP_LOG = []
SUMMARY = {"run_id": RUN, "started_at": datetime.now().astimezone().isoformat(),
           "sources": {}, "output_root": str(OUT)}
FAIL_CODES = {401, 403, 429}

class Breaker:
    def __init__(self, name):
        self.name, self.open, self.errors = name, False, 0
    def fail(self, status=None):
        if status in FAIL_CODES:
            self.open = True
        else:
            self.errors += 1
            if self.errors >= 3:
                self.open = True
    def ok(self):
        self.errors = 0
    def check(self):
        if self.open:
            raise RuntimeError(f"{self.name}: circuit breaker OPEN")

def save_raw(source, name, content):
    p = OUT / source / "raw" / (re.sub(r"[^A-Za-z0-9_.-]", "_", name) + ".txt.gz")
    p.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(p, "wb") as f:
        f.write(content if isinstance(content, bytes) else str(content).encode("utf-8", "replace"))
    return str(p.relative_to(OUT))

def request(source, breaker, url, params=None):
    breaker.check()
    started = time.monotonic()
    try:
        r = SESSION.get(url, params=params, timeout=TIMEOUT)
        elapsed = round((time.monotonic() - started) * 1000, 1)
        rec = {"source": source, "url": r.url, "http_status": r.status_code,
               "elapsed_ms": elapsed, "bytes": len(r.content), "error": ""}
        HTTP_LOG.append(rec)
        if r.status_code in FAIL_CODES or r.status_code >= 500:
            breaker.fail(r.status_code)
            rec["error"] = f"HTTP {r.status_code}"
            raise RuntimeError(rec["error"])
        if r.status_code >= 400:
            breaker.fail(r.status_code)
            rec["error"] = f"HTTP {r.status_code}"
            raise RuntimeError(rec["error"])
        breaker.ok()
        return r
    except Exception as e:
        last = HTTP_LOG[-1] if HTTP_LOG and HTTP_LOG[-1].get("source") == source else {}
        logged_response = bool(last.get("url") == getattr(locals().get("r", None), "url", None))
        if not logged_response:
            HTTP_LOG.append({"source": source, "url": url, "http_status": None,
                             "elapsed_ms": round((time.monotonic()-started)*1000,1),
                             "bytes": 0, "error": repr(e)})
            breaker.fail()
        raise

def decode_jsonish(text):
    s = text.strip()
    try: return json.loads(s)
    except Exception: pass
    # Some older Sina endpoints emit JavaScript array/object literals.
    s = re.sub(r'([{,]\s*)([A-Za-z_$][\w$]*)(\s*:)', r'\1"\2"\3', s)
    s = s.replace("undefined", "null")
    return ast.literal_eval(s)

def walk_nodes(obj, path=()):
    found = []
    if isinstance(obj, list):
        if len(obj) >= 3 and isinstance(obj[0], str) and isinstance(obj[2], str) and obj[2]:
            name, code = obj[0], obj[2]
            joined = "/".join(path)
            if any(k in joined for k in ("行业", "概念")):
                kind = "industry" if "行业" in joined else "concept"
                found.append({"name": name, "code": code, "kind": kind, "tree_path": joined})
        for item in obj:
            found.extend(walk_nodes(item, path + ((obj[0],) if obj and isinstance(obj[0], str) else ())))
    return found

def rows_from_payload(payload):
    if isinstance(payload, list): return payload
    if isinstance(payload, dict):
        for key in ("data", "list", "rows", "items", "result"):
            if key in payload:
                v = payload[key]
                if isinstance(v, list): return v
                if isinstance(v, dict):
                    for k in ("list", "rows", "items", "data"):
                        if isinstance(v.get(k), list): return v[k]
    return []

def run_sina():
    name="sina"; b=Breaker(name); d=OUT/name; d.mkdir(parents=True, exist_ok=True)
    result={"status":"started","board_counts":{},"member_counts":{},"quote_fields":{},
            "boards":[],"errors":[],"http_ok":0,"http_failed":0}
    try:
        r=request(name,b,"https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/Market_Center.getHQNodes")
        save_raw(name,"node_tree",r.content)
        tree=decode_jsonish(r.text)
        nodes=walk_nodes(tree)
        # De-duplicate by node code while preserving first occurrence.
        uniq={x["code"]:x for x in nodes}
        nodes=list(uniq.values())
        result["board_counts"]={"total":len(nodes),
            "industry":sum(x["kind"]=="industry" for x in nodes),
            "concept":sum(x["kind"]=="concept" for x in nodes)}
        with open(d/"boards.json","w",encoding="utf-8") as f: json.dump(nodes,f,ensure_ascii=False,indent=2)
        all_fields=set(); total_members=0; complete=0
        for i,node in enumerate(nodes):
            b.check()
            board_rows=[]; page=1; expected=None
            try:
                while page <= 500:
                    rr=request(name,b,"https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/Market_Center.getHQNodeData",
                        {"page":page,"num":100,"sort":"symbol","asc":1,"node":node["code"],"symbol":"","_s_r_a":"page"})
                    raw=rr.text
                    save_raw(name,f"members_{node['code']}_p{page}",rr.content)
                    data=decode_jsonish(raw) if raw.strip() else []
                    if not isinstance(data,list):
                        raise ValueError(f"Expected list, got {type(data).__name__}")
                    if not data: break
                    board_rows.extend(data)
                    page+=1
                    if len(data)<100: break
                codes=[str(x.get("code") or x.get("symbol") or "") for x in board_rows]
                codes=[x for x in codes if x]
                dup=len(codes)-len(set(codes))
                fields=sorted(set().union(*(set(x.keys()) for x in board_rows))) if board_rows else []
                all_fields.update(fields)
                if board_rows: complete+=1
                total_members+=len(board_rows)
                result["boards"].append({**node,"members":len(board_rows),"unique_codes":len(set(codes)),
                    "duplicate_codes":dup,"pages":page-1,"fields":fields,
                    "sample":board_rows[:2],"status":"ok" if board_rows else "empty"})
            except Exception as e:
                result["errors"].append({"board":node,"error":repr(e)})
                result["boards"].append({**node,"status":"failed","error":repr(e)})
                if b.open: break
        result["member_counts"]={"total_rows":total_members,"boards_with_members":complete,
            "boards_total":len(nodes),"coverage":round(complete/len(nodes),4) if nodes else 0}
        result["quote_fields"]=sorted(all_fields)
        result["status"]="complete" if nodes and complete==len(nodes) else ("partial" if nodes else "failed")
    except Exception as e:
        result["status"]="failed"; result["fatal_error"]=repr(e); result["traceback"]=traceback.format_exc()
    result["circuit_breaker_open"]=b.open
    SUMMARY["sources"][name]=result

def run_tencent():
    name="tencent"; b=Breaker(name); d=OUT/name; d.mkdir(parents=True,exist_ok=True)
    result={"status":"started","probes":[],"board_counts":{},"member_capability":"unverified",
            "errors":[],"circuit_breaker_open":False}
    endpoint="https://proxy.finance.qq.com/cgi/cgi-bin/rank/pt/getRank"
    for board_type in ("hy2","gn"):
        try:
            # Minimal documented classification parameter; preserve full response for schema discovery.
            r=request(name,b,endpoint,{"board_type":board_type})
            save_raw(name,f"rank_{board_type}",r.content)
            try: payload=decode_jsonish(r.text)
            except Exception: payload={"raw_text_prefix":r.text[:2000]}
            rows=rows_from_payload(payload)
            fields=sorted(set().union(*(set(x.keys()) for x in rows if isinstance(x,dict)))) if rows else []
            result["probes"].append({"board_type":board_type,"http_status":r.status_code,
                "payload_type":type(payload).__name__,"row_count":len(rows),"fields":fields,
                "sample":rows[:3]})
            result["board_counts"][board_type]=len(rows)
            if any(isinstance(x,dict) and any(k in x for k in ("stocks","members","stock_list","stockList")) for x in rows):
                result["member_capability"]="embedded_member_data_detected"
        except Exception as e:
            result["errors"].append({"board_type":board_type,"error":repr(e)})
            if b.open: break
    # Do not invent an undocumented constituent endpoint. Mark explicit gap if the rank API omits members.
    if result["member_capability"]=="unverified":
        result["member_capability"]="not_returned_by_rank_endpoint; dedicated member endpoint requires verification"
    result["status"]="complete" if len(result["probes"])==2 and all(x["row_count"]>0 for x in result["probes"]) else ("partial" if result["probes"] else "failed")
    result["circuit_breaker_open"]=b.open
    SUMMARY["sources"][name]=result

def run_tdx():
    name="tdx"; d=OUT/name; d.mkdir(parents=True,exist_ok=True)
    result={"status":"blocked","transport":"SDK/non-HTTP","http_status":"N/A",
            "sdk_candidates":[],"board_counts":{},"member_counts":{},"errors":[]}
    # TDX TQ is documented as tqcenter/tqserver SDK, not a public HTTP REST API.
    for mod in ("tqserver","tqcenter"):
        try:
            m=__import__(mod)
            result["sdk_candidates"].append({"module":mod,"import":"ok","path":getattr(m,"__file__",None)})
        except Exception as e:
            result["sdk_candidates"].append({"module":mod,"import":"failed","error":repr(e)})
    result["status"]="sdk_available_uninitialized" if any(x["import"]=="ok" for x in result["sdk_candidates"]) else "blocked_sdk_not_installed"
    result["note"]="No HTTP status exists for the documented TQ SDK calls. No credentials, client DLL or server connection are assumed."
    SUMMARY["sources"][name]=result


def run_akshare():
    name = "akshare"
    b = Breaker(name)
    d = OUT / name
    d.mkdir(parents=True, exist_ok=True)
    result = {"status": "started", "board_counts": {}, "member_counts": {},
              "quote_fields": {}, "boards": [], "errors": [], "circuit_breaker_open": False}
    try:
        import akshare as ak
    except Exception as e:
        result["status"] = "blocked_package_missing"
        result["fatal_error"] = repr(e)
        SUMMARY["sources"][name] = result
        return

    original_request = requests.sessions.Session.request

    def monitored_request(session, method, url, **kwargs):
        b.check()
        started = time.monotonic()
        try:
            response = original_request(session, method, url, **kwargs)
            elapsed = round((time.monotonic() - started) * 1000, 1)
            status = response.status_code
            HTTP_LOG.append({"source": name, "url": response.url, "http_status": status,
                             "elapsed_ms": elapsed, "bytes": len(response.content),
                             "error": f"HTTP {status}" if status >= 400 else ""})
            if status >= 400:
                b.fail(status)
                response.raise_for_status()
            b.ok()
            return response
        except Exception as e:
            last = HTTP_LOG[-1] if HTTP_LOG and HTTP_LOG[-1]["source"] == name else {}
            if not last or last.get("url") != url:
                HTTP_LOG.append({"source": name, "url": url, "http_status": None,
                                 "elapsed_ms": round((time.monotonic()-started)*1000, 1),
                                 "bytes": 0, "error": repr(e)})
                b.fail()
            raise

    requests.sessions.Session.request = monitored_request
    try:
        board_specs = [
            ("industry", ak.stock_board_industry_name_em, ak.stock_board_industry_cons_em),
            ("concept", ak.stock_board_concept_name_em, ak.stock_board_concept_cons_em),
        ]
        for kind, list_func, member_func in board_specs:
            b.check()
            names_df = list_func()
            names_path = d / f"{kind}_boards.csv"
            names_df.to_csv(names_path, index=False, encoding="utf-8-sig")
            records = names_df.to_dict(orient="records")
            result["board_counts"][kind] = len(records)
            name_col = next((c for c in ("板块名称", "名称") if c in names_df.columns), None)
            code_col = next((c for c in ("板块代码", "代码") if c in names_df.columns), None)
            if not name_col:
                raise ValueError(f"{kind}: cannot identify board-name column; columns={list(names_df.columns)}")
            result["quote_fields"][kind] = list(names_df.columns)
            kind_members = 0
            kind_ok = 0
            for idx, board in enumerate(records):
                b.check()
                board_name = str(board.get(name_col, "")).strip()
                board_code = str(board.get(code_col, "")).strip() if code_col else ""
                try:
                    members_df = member_func(symbol=board_name)
                    members = members_df.to_dict(orient="records")
                    members_df.to_csv(d / f"{kind}_{idx:04d}_{re.sub(r'[^A-Za-z0-9_-]', '_', board_name)}.csv",
                                      index=False, encoding="utf-8-sig")
                    codes = []
                    for row in members:
                        for key in ("代码", "证券代码", "股票代码"):
                            if row.get(key):
                                codes.append(str(row[key]))
                                break
                    fields = list(members_df.columns)
                    kind_members += len(members)
                    kind_ok += 1
                    result["boards"].append({"kind": kind, "name": board_name, "code": board_code,
                        "members": len(members), "unique_codes": len(set(codes)),
                        "duplicate_codes": len(codes)-len(set(codes)), "fields": fields,
                        "sample": members[:2], "status": "ok" if members else "empty"})
                except Exception as e:
                    result["errors"].append({"kind": kind, "board": board_name, "error": repr(e)})
                    result["boards"].append({"kind": kind, "name": board_name, "code": board_code,
                                             "status": "failed", "error": repr(e)})
                    if b.open:
                        break
            result["member_counts"][kind] = {"total_rows": kind_members,
                "boards_with_members": kind_ok, "boards_total": len(records),
                "coverage": round(kind_ok/len(records), 4) if records else 0}
            if b.open:
                break
        expected_kinds = {"industry", "concept"}
        complete_lists = set(result["board_counts"]) == expected_kinds and all(result["board_counts"].get(k, 0) > 0 for k in expected_kinds)
        complete_members = all(result.get("member_counts", {}).get(k, {}).get("coverage", 0) == 1 for k in expected_kinds)
        result["status"] = "complete" if complete_lists and complete_members else ("partial" if result["board_counts"] else "failed")
    except Exception as e:
        result["status"] = "partial" if result["board_counts"] else "failed"
        result["fatal_error"] = repr(e)
        result["traceback"] = traceback.format_exc()
    finally:
        requests.sessions.Session.request = original_request
    result["circuit_breaker_open"] = b.open
    SUMMARY["sources"][name] = result

def main():
    OUT.mkdir(parents=True,exist_ok=False)
    for src in ("sina","tencent","tdx","akshare"): (OUT/src).mkdir(parents=True,exist_ok=True)
    run_sina(); run_tencent(); run_tdx(); run_akshare()
    SUMMARY["finished_at"]=datetime.now().astimezone().isoformat()
    SUMMARY["http_request_count"]=len(HTTP_LOG)
    SUMMARY["http_status_counts"]={}
    for row in HTTP_LOG:
        key=str(row["http_status"])
        SUMMARY["http_status_counts"][key]=SUMMARY["http_status_counts"].get(key,0)+1
    with open(OUT/"summary.json","w",encoding="utf-8") as f: json.dump(SUMMARY,f,ensure_ascii=False,indent=2)
    with open(OUT/"http_log.csv","w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=["source","url","http_status","elapsed_ms","bytes","error"])
        w.writeheader(); w.writerows(HTTP_LOG)
    with open(OUT/"comparison.csv","w",encoding="utf-8-sig",newline="") as f:
        w=csv.writer(f); w.writerow(["source","status","industry_boards","concept_boards","members","member_coverage","notes"])
        s=SUMMARY["sources"]
        a=s["sina"]; w.writerow(["sina",a.get("status"),a.get("board_counts",{}).get("industry"),a.get("board_counts",{}).get("concept"),a.get("member_counts",{}).get("total_rows"),a.get("member_counts",{}).get("coverage"),"See summary.json"])
        t=s["tencent"]; w.writerow(["tencent",t.get("status"),t.get("board_counts",{}).get("hy2"),t.get("board_counts",{}).get("gn"),"", "",t.get("member_capability")])
        x=s["tdx"]; w.writerow(["tdx",x.get("status"),"","","","","HTTP N/A; "+x.get("note","")])
        k=s["akshare"]; w.writerow(["akshare",k.get("status"),k.get("board_counts",{}).get("industry"),k.get("board_counts",{}).get("concept"),k.get("member_counts",{}), "", "See summary.json"])
    # Emit a compact, readable report to Actions logs while keeping full evidence on cloud.
    print("=== MARKET SOURCE DIAGNOSTIC SUMMARY ===")
    print(json.dumps({
        "run_id": RUN,
        "output": str(OUT),
        "finished_at": SUMMARY["finished_at"],
        "sources": {
            name: {
                key: value.get(key) for key in (
                    "status", "board_counts", "member_counts", "quote_fields",
                    "probes", "member_capability", "sdk_candidates", "boards",
                    "http_status", "circuit_breaker_open", "errors", "fatal_error", "note"
                ) if key in value
            } for name, value in SUMMARY["sources"].items()
        },
        "http_request_count": SUMMARY["http_request_count"],
        "http_status_counts": SUMMARY["http_status_counts"],
    }, ensure_ascii=False, separators=(",", ":")))
    print("=== HTTP REQUEST SUMMARY BY SOURCE ===")
    for source in ("sina", "tencent", "tdx", "akshare"):
        rows = [row for row in HTTP_LOG if row["source"] == source]
        counts = {}
        for row in rows:
            key = str(row["http_status"])
            counts[key] = counts.get(key, 0) + 1
        print(json.dumps({"source": source, "requests": len(rows), "status_counts": counts}, ensure_ascii=False))
    failures = [row for row in HTTP_LOG if row.get("error")]
    print("=== HTTP FAILURES ===")
    if failures:
        for row in failures:
            print(json.dumps(row, ensure_ascii=False))
    else:
        print("None")
    print("=== END MARKET SOURCE DIAGNOSTIC SUMMARY ===")
    # Diagnostics should finish and preserve partial evidence; source failures are reflected in summary.
    return 0

if __name__=="__main__":
    raise SystemExit(main())
