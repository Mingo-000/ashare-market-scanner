#!/usr/bin/env python3
"""Daily-bar collection business module: fetch, validate, and persist one board."""
import atexit, csv, json, math, re, time, os, socket, multiprocessing, tempfile
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
import baostock as bs
from ashare.storage.paths import data_root, universe_path, results_root
from ashare.providers.baostock_concurrency import login_with_slot, logout_with_slot, release_connection_slot
from ashare.collectors.daily_backfill import _atomic_write_daily_snapshot, _valid_daily_row

# BaoStock uses blocking sockets; bound waits so a stalled response cannot
# hold an entire board scan indefinitely.
socket.setdefaulttimeout(30)
MAX_REQUEST_ATTEMPTS = 2
DEFAULT_FETCH_WORKERS = 1
MAX_FETCH_WORKERS = 1
_WORKER_CONNECTION_SLOT = None


def _logout_baostock_worker():
    global _WORKER_CONNECTION_SLOT
    try:
        logout_with_slot(bs, _WORKER_CONNECTION_SLOT)
    finally:
        _WORKER_CONNECTION_SLOT = None


def daily_fetch_workers():
    raw = os.getenv("DAILY_FETCH_WORKERS", str(DEFAULT_FETCH_WORKERS)).strip()
    try:
        workers = int(raw)
    except ValueError as exc:
        raise RuntimeError("DAILY_FETCH_WORKERS must be an integer") from exc
    if not 1 <= workers <= MAX_FETCH_WORKERS:
        raise RuntimeError(f"DAILY_FETCH_WORKERS must be between 1 and {MAX_FETCH_WORKERS}")
    return workers


def _init_baostock_worker():
    """Give each spawned worker its own BaoStock session; never share sockets."""
    global _WORKER_CONNECTION_SLOT
    login, _WORKER_CONNECTION_SLOT = login_with_slot(bs)
    if login.error_code != "0":
        raise RuntimeError("BaoStock worker login failed: " + login.error_msg)
    atexit.register(_logout_baostock_worker)

BJ=timezone(timedelta(hours=8))
NOW=datetime.now(BJ)
AS_OF_DATE=os.getenv("AS_OF_DATE","").strip()
TODAY=datetime.strptime(AS_OF_DATE,"%Y-%m-%d").date() if AS_OF_DATE else NOW.date()
SESSION_CUTOFF=TODAY if AS_OF_DATE else (TODAY if NOW.hour >= 15 else TODAY-timedelta(days=1))
HISTORY_DAYS=int(os.getenv("HISTORY_DAYS","1"))
BOARD=os.getenv("BOARD","").strip()
VALID_BOARDS=("main_sh","main_sz","star","chinext")
FIELDS="date,code,open,high,low,close,volume,amount,tradestatus"
PRICE_FIELDS=("open","high","low","close")
NUMERIC=PRICE_FIELDS+("volume","amount")

def board(code):
    if re.fullmatch(r"sh\.(60|68)\d{4}",code):
        return "star" if code.startswith("sh.68") else "main_sh"
    if re.fullmatch(r"sz\.00\d{4}",code): return "main_sz"
    if re.fullmatch(r"sz\.30\d{4}",code): return "chinext"
    return None


def fetch_stock_rows(code, start_date, end_date):
    """Fetch one stock with bounded socket waits and isolated retries."""
    last_error = None
    started = time.monotonic()
    for attempt in range(1, MAX_REQUEST_ATTEMPTS + 1):
        try:
            q = bs.query_history_k_data_plus(
                code, FIELDS, start_date, end_date,
                frequency="d", adjustflag="3"
            )
            if q.error_code != "0":
                last_error = "query error: " + q.error_msg
                raise RuntimeError(last_error)
            rows = []
            while q.next():
                rows.append(dict(zip(q.fields, q.get_row_data())))
            if q.error_code != "0":
                last_error = "read error: " + q.error_msg
                raise RuntimeError(last_error)
            return rows, None, attempt - 1, time.monotonic() - started
        except Exception as exc:
            last_error = repr(exc)
            if attempt >= MAX_REQUEST_ATTEMPTS:
                break
            try:
                bs.logout()
            except Exception:
                pass
            try:
                login = bs.login()
                if login.error_code != "0":
                    last_error += "; reconnect failed: " + login.error_msg
            except Exception as reconnect_exc:
                last_error += "; reconnect exception: " + repr(reconnect_exc)
            time.sleep(min(attempt * 2, 10))
    return None, last_error, MAX_REQUEST_ATTEMPTS - 1, time.monotonic() - started

def write_report(x):
    report_path=results_root("board-daily-collection")/(BOARD+"_baostock_report.json")
    report_path.write_text(json.dumps(x,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(x,ensure_ascii=False,indent=2),flush=True)

def main(board_name=None, *, as_of_date=None, history_days=None):
    global BOARD, TODAY, SESSION_CUTOFF, HISTORY_DAYS
    BOARD=(board_name or os.getenv("BOARD","")).strip()
    if as_of_date:
        TODAY=datetime.strptime(as_of_date, "%Y-%m-%d").date()
        SESSION_CUTOFF=TODAY
    if history_days is not None:
        HISTORY_DAYS=int(history_days)
    if BOARD not in VALID_BOARDS:
        raise RuntimeError("BOARD must be one of: "+", ".join(VALID_BOARDS))
    t0=time.monotonic(); logged=False; connection_slot=None
    report={"tested_at_beijing":datetime.now(BJ).isoformat(),"as_of_date":TODAY.isoformat(),"verdict":"FAILED_BEFORE_COMPLETION",
      "fatal_error":None,"board":BOARD,"universe_count":0,"board_counts":{},"processed_stocks":0,
      "successful_stocks":0,"api_or_processing_errors":0,"rows_received":0,"valid_rows":0,
      "invalid_rows":0,"empty_fields":{},"invalid_examples":[],"errors_sample":[],
      "no_data_stocks":0,"incomplete_stocks":0,"missing_sessions_total":0,
      "suspended_sessions_total":0,"suspended_stocks":0,
      "request_timeouts":0,"request_retries":0,"slowest_request_seconds":0}
    try:
        login, connection_slot=login_with_slot(bs)
        if login.error_code!="0": raise RuntimeError("BaoStock login failed: "+login.error_msg)
        logged=True
        cal=bs.query_trade_dates(start_date=(TODAY-timedelta(days=180)).isoformat(),end_date=TODAY.isoformat())
        if cal.error_code!="0": raise RuntimeError("Trade calendar failed: "+cal.error_msg)
        days=[]
        while cal.next():
            x=dict(zip(cal.fields,cal.get_row_data()))
            if x.get("is_trading_day")=="1" and x.get("calendar_date","") <= SESSION_CUTOFF.isoformat():
                days.append(x["calendar_date"])
        if cal.error_code!="0": raise RuntimeError("Trade calendar read failed: "+cal.error_msg)
        # The parent only needs BaoStock for the calendar. Release its slot
        # before spawning the worker so four board jobs can each use one worker
        # without starving their own process pools.
        parent_connection_slot=connection_slot
        logged=False
        connection_slot=None
        logout_with_slot(bs, parent_connection_slot)
        if HISTORY_DAYS not in (1,10,11,60):
            raise RuntimeError("HISTORY_DAYS must be 1, 10, 11, or 60, got "+str(HISTORY_DAYS))
        dates=days[-HISTORY_DAYS:]
        if len(dates)!=HISTORY_DAYS:
            raise RuntimeError("Need "+str(HISTORY_DAYS)+" completed sessions, got "+str(len(dates)))
        date_set=set(dates)
        report.update({"trading_dates":dates,"history_start":dates[0],"as_of_date":dates[-1]})

        # Use the canonical four-board universe refreshed at 10:00 Beijing time.
        pool_file=universe_path(BOARD)
        if not pool_file.is_file():
            raise RuntimeError("Canonical universe file is missing: "+str(pool_file))
        with pool_file.open(newline="",encoding="utf-8-sig") as f:
            stock_meta={}
            for row in csv.DictReader(f):
                code=(row.get("code") or "").strip()
                name=(row.get("name") or "").strip()
                board_name=(row.get("board") or "").strip()
                if code and name and board_name==BOARD:
                    if code in stock_meta:
                        raise RuntimeError("Duplicate code in canonical universe: "+code)
                    stock_meta[code]={"code":code,"name":name,"board":BOARD}
        universe=sorted(stock_meta.values(),key=lambda x:x["code"])
        counts={b:sum(1 for x in universe if x["board"]==b) for b in ("main_sh","star","main_sz","chinext")}
        manifest_path=data_root()/"universe"/"current_manifest.json"
        universe_date=None
        if manifest_path.is_file():
            try:
                universe_date=json.loads(manifest_path.read_text(encoding="utf-8")).get("as_of_date")
            except Exception:
                universe_date=None
        report.update({"universe_count":len(universe),"board_counts":counts,
                       "collection_universe_date":universe_date})
        minimums={"main_sh":1000,"main_sz":900,"star":400,"chinext":900}
        if len(universe)<minimums[BOARD]:
            raise RuntimeError("Canonical "+BOARD+" universe unexpectedly small: "+str(len(universe))+
                               " (minimum "+str(minimums[BOARD])+")")
        errors=[]; results=[]; valid_rows=[]; invalid=0; received=0; valid=0
        valid_expected_keys=set(); duplicate_rows=0; storage_conflicts=[]
        timeout_count=0; retry_count=0; slowest_request=0.0; progress_started=time.monotonic()
        empty_fields={}; invalid_examples=[]; missing_total=0; incomplete=0
        workers = daily_fetch_workers()
        report["fetch_workers"] = workers
        print(f"DAILY_FETCH_PARALLELISM workers={workers} transport=isolated-process-sessions", flush=True)
        request_start=time.monotonic()
        with ProcessPoolExecutor(
            max_workers=workers,
            mp_context=multiprocessing.get_context("spawn"),
            initializer=_init_baostock_worker,
        ) as fetch_pool:
            fetch_futures = [
                fetch_pool.submit(fetch_stock_rows, stock["code"], dates[0], dates[-1])
                for stock in universe
            ]
            for i,(stock,fetch_future) in enumerate(zip(universe,fetch_futures),1):
                try:
                    rows, fetch_error, retries, one_elapsed=fetch_future.result()
                    slowest_request=max(slowest_request,one_elapsed)
                    retry_count+=retries
                    if fetch_error is not None:
                        if "timeout" in fetch_error.lower():
                            timeout_count+=1
                        errors.append({"code":stock["code"],"stage":"query_or_read_after_retries",
                                       "error":fetch_error,"attempts":MAX_REQUEST_ATTEMPTS,
                                       "elapsed_seconds":round(one_elapsed,2)})
                        results.append({"code":stock["code"],"name":stock["name"],"board":stock["board"],
                                        "rows":0,"valid_rows":0,"invalid_rows":0,"missing_dates":dates,
                                        "suspended_dates":[],"unexpected_dates":[],"duplicate_dates":False,
                                        "duplicate_rows":0})
                        continue

                    unexpected=[r.get("date","") for r in rows if r.get("date","") not in date_set]
                    if unexpected:
                        errors.append({"code":stock["code"],"stage":"calendar_validation",
                                       "unexpected_dates":unexpected[:10]})
                    rows=[r for r in rows if r.get("date","") in date_set]
                    received+=len(rows)
                    got_dates={r.get("date","") for r in rows}
                    counts_by_date={}
                    for rr in rows:
                        counts_by_date[rr.get("date","")]=counts_by_date.get(rr.get("date",""),0)+1
                    duplicate_for_stock=sum(n-1 for n in counts_by_date.values() if n>1)
                    duplicate_rows+=duplicate_for_stock
                    duplicate_date_values={d for d,n in counts_by_date.items() if n>1}
                    stock_invalid=duplicate_for_stock
                    stock_valid=0
                    suspended_dates=[]

                    for r in rows:
                        if r.get("date","") in duplicate_date_values:
                            continue
                        trade_status=(r.get("tradestatus") or "").strip()
                        if trade_status=="0":
                            suspended_dates.append(r.get("date",""))
                            continue
                        if trade_status!="1":
                            invalid+=1
                            stock_invalid+=1
                            if len(invalid_examples)<100:
                                invalid_examples.append({
                                    "code":stock["code"],"name":stock["name"],"date":r.get("date"),
                                    "empty_fields":[],"malformed_fields":["tradestatus"],
                                    "ohlc_identical":False,
                                })
                            continue

                        missing_prices=[k for k in PRICE_FIELDS if not r.get(k,"").strip()]
                        malformed=[]
                        nums={}
                        for k in PRICE_FIELDS:
                            value=r.get(k,"").strip()
                            if value:
                                try:
                                    nums[k]=float(value)
                                    if not math.isfinite(nums[k]) or nums[k]<=0:
                                        malformed.append(k)
                                except ValueError:
                                    malformed.append(k)
                        volume=r.get("volume","").strip()
                        amount=r.get("amount","").strip()
                        missing_fields=missing_prices + [
                            key for key,value in (("volume",volume),("amount",amount)) if not value
                        ]
                        for key,value in (("volume",volume),("amount",amount)):
                            if value:
                                try:
                                    if not math.isfinite(float(value)) or float(value)<0:
                                        malformed.append(key)
                                except ValueError:
                                    malformed.append(key)
                        candidate={
                            "date":r.get("date",""),"code":stock["code"],"name":stock["name"],
                            "open":r.get("open",""),"high":r.get("high",""),
                            "low":r.get("low",""),"close":r.get("close",""),
                            "volume":volume,"amount":amount,
                        }
                        if not missing_fields and not malformed and not _valid_daily_row(
                            candidate, r.get("date",""), stock["code"]
                        ):
                            malformed.append("ohlc_geometry")

                        if missing_fields or malformed:
                            invalid+=1
                            stock_invalid+=1
                            for key in set(missing_fields):
                                empty_fields[key]=empty_fields.get(key,0)+1
                            if len(invalid_examples)<100:
                                invalid_examples.append({
                                    "code":stock["code"],"name":stock["name"],"date":r.get("date"),
                                    "empty_fields":sorted(set(missing_fields)),
                                    "malformed_fields":malformed,
                                    "ohlc_identical":bool(nums) and len(set(nums.values()))==1,
                                })
                        else:
                            valid+=1
                            stock_valid+=1
                            valid_expected_keys.add((stock["code"],r["date"]))
                            valid_rows.append(candidate)

                    # A stock is expected only from its first returned session in
                    # this window (new listings are not expected before listing).
                    first_returned_date=min(got_dates) if got_dates else dates[0]
                    expected_dates={day for day in dates if day>=first_returned_date}
                    normal_dates={
                        row.get("date","") for row in rows
                        if (row.get("tradestatus") or "").strip()=="1"
                        and row.get("date","") not in duplicate_date_values
                    }
                    missing=sorted(expected_dates-normal_dates-set(suspended_dates))
                    results.append({
                        "code":stock["code"],"name":stock["name"],"board":stock["board"],
                        "rows":len(rows),"valid_rows":stock_valid,"invalid_rows":stock_invalid,
                        "first_returned_date":first_returned_date,"missing_dates":missing,
                        "suspended_dates":sorted(set(suspended_dates)),
                        "unexpected_dates":unexpected,"duplicate_dates":bool(duplicate_for_stock),
                        "duplicate_rows":duplicate_for_stock,
                    })
                except Exception as exc:
                    errors.append({"code":stock["code"],"stage":"processing","error":repr(exc)})
                    if not any(item["code"]==stock["code"] for item in results):
                        results.append({
                            "code":stock["code"],"name":stock["name"],"board":stock["board"],
                            "rows":0,"valid_rows":0,"invalid_rows":0,"missing_dates":dates,
                            "suspended_dates":[],"unexpected_dates":[],
                            "duplicate_dates":False,"duplicate_rows":0,
                        })
                if i%20==0 or i==len(universe):
                    elapsed=time.monotonic()-progress_started
                    avg=elapsed/i
                    eta=max(0,avg*(len(universe)-i))
                    print("progress %d/%d (%.1f%%) successful=%d errors=%d retries=%d timeouts=%d rows=%d invalid=%d elapsed=%.1fmin eta=%.1fmin"%
                          (i,len(universe),100*i/len(universe),len(results),len(errors),retry_count,
                           timeout_count,received,invalid,elapsed/60,eta/60),flush=True)

        req_elapsed=time.monotonic()-request_start
        # No historical-universe audit: collect current active board universe only.
        # Empty/failed responses remain visible as zero-data stocks in the final report.
        missing_by_stock={}
        expected_by_stock={}
        result_by_code={x["code"]:x for x in results}
        expected_sessions=0
        for stock in universe:
            item=result_by_code.get(stock["code"],{})
            first_day=item.get("first_returned_date") or dates[0]
            expected_dates={d for d in dates if d >= first_day}
            suspended_dates=set(item.get("suspended_dates", []))
            expected_dates-=suspended_dates
            expected_by_stock[stock["code"]]=expected_dates
            expected_sessions+=len(expected_dates)
            got={r["date"] for r in valid_rows if r["code"]==stock["code"]}
            missing_by_stock[stock["code"]]=sorted(expected_dates-got)
        missing_total=sum(len(v) for v in missing_by_stock.values())
        incomplete=sum(1 for v in missing_by_stock.values() if v)
        for item in results:
            expected=expected_by_stock.get(item["code"],set())
            item["missing_dates"]=missing_by_stock.get(item["code"],[])
            item["expected_sessions"]=len(expected)
            item["valid_sessions"]=len(expected)-len(item["missing_dates"])
        no_data=sum(1 for x in results if x["rows"]==0)
        zero_data_stocks=[{"code":x["code"],"name":x["name"]} for x in results if x["rows"]==0]
        duplicate=sum(1 for x in results if x["duplicate_dates"])
        daily=data_root()/"boards"/BOARD/"daily"; daily.mkdir(parents=True,exist_ok=True)
        by_date={d:[] for d in dates}
        for r in valid_rows: by_date[r["date"]].append(r)
        header=["date","code","name","open","high","low","close","volume","amount"]
        # The canonical universe is read-only during daily-bar collection.
        # Suspended sessions must not retain stale/fabricated OHLC rows.
        suspended_keys={
            (item["code"], day)
            for item in results
            for day in item.get("suspended_dates", [])
        }
        merged_by_key={}
        for d in dates:
            p=daily/(d+".csv")
            if p.exists():
                with p.open(newline="",encoding="utf-8-sig") as rf:
                    for oldrow in csv.DictReader(rf):
                        oldrow={field:oldrow.get(field,"") for field in header}
                        key=(oldrow.get("code",""),oldrow.get("date",""))
                        if key in suspended_keys:
                            continue
                        if key[0] and key[1] in date_set: merged_by_key[key]=oldrow
        for row in valid_rows:
            key=(row["code"],row["date"])
            if key in merged_by_key:
                oldrow=merged_by_key[key]
                if any(str(oldrow.get(k,""))!=str(row.get(k,"")) for k in ("open","high","low","close","volume","amount")):
                    if _valid_daily_row(oldrow, key[1], key[0]):
                        storage_conflicts.append({"code":key[0],"date":key[1],"kept":"existing_valid_row"})
                        continue
                    merged_by_key[key]=row
                    continue
            else: merged_by_key[key]=row
        success=len(results); rate=success/len(universe)
        coverage=(valid/expected_sessions) if expected_sessions else 1.0
        passed=(coverage==1.0 and missing_total==0 and invalid==0 and
                duplicate_rows==0 and not errors and not storage_conflicts)
        persisted_count=0
        if passed:
            for d in dates:
                rows=[r for (code,dt),r in merged_by_key.items() if dt==d]
                expected_codes={
                    code for code, expected_days in expected_by_stock.items()
                    if d in expected_days
                }
                suspended_count=sum(1 for code, day in suspended_keys if day==d)
                _atomic_write_daily_snapshot(
                    daily/(d+".csv"), rows, expected_codes, BOARD, d,
                    {"NORMAL": len(expected_codes), "SUSPENDED": suspended_count},
                    source="BaoStock query_history_k_data_plus frequency=d adjustflag=3",
                )
                persisted_count+=len(rows)
        failure_rows=[]
        error_by_code={str(x.get("code","")):x for x in errors}
        for item in results:
            missing_dates_for_stock=item.get("missing_dates",[])
            if item.get("rows",0)==0 or item.get("invalid_rows",0)>0 or missing_dates_for_stock or item.get("code") in error_by_code:
                err=error_by_code.get(str(item.get("code","")), {})
                failure_rows.append({"trade_date":TODAY.isoformat(),"board":BOARD,"code":item.get("code",""),
                    "name":item.get("name",""),"failed_dates":";".join(missing_dates_for_stock),
                    "status":"FAIL","error":err.get("error","missing/invalid daily rows after two total requests"),
                    "attempts":err.get("attempts",MAX_REQUEST_ATTEMPTS)})
        failure_csv=results_root("board-daily-collection")/(BOARD+"_failed_codes.csv")
        failure_csv.parent.mkdir(parents=True,exist_ok=True)
        with failure_csv.open("w",newline="",encoding="utf-8-sig") as wf:
            writer=csv.DictWriter(wf,fieldnames=["trade_date","board","code","name","failed_dates","status","error","attempts"])
            writer.writeheader(); writer.writerows(failure_rows)
        report["failed_codes_csv"]=str(failure_csv)
        report["failed_code_count"]=len(failure_rows)
        report.update({"processed_stocks":len(universe),"successful_stocks":success,
          "api_or_processing_errors":len(errors),"success_rate":round(rate,4),"expected_stock_session_records":expected_sessions,"valid_expected_stock_session_records":len(valid_expected_keys),"stock_session_coverage":round(coverage,6),
          "rows_received":received,"valid_rows":valid,"invalid_rows":invalid,"duplicate_rows":duplicate_rows,"storage_conflicts":storage_conflicts[:100],
          "empty_fields":empty_fields,"invalid_examples":invalid_examples,
          "no_data_stocks":no_data,"incomplete_stocks":incomplete,"missing_sessions_total":missing_total,"zero_data_stocks":zero_data_stocks,
          "suspended_sessions_total":sum(len(x.get("suspended_dates", [])) for x in results),
          "suspended_stocks":sum(1 for x in results if x.get("suspended_dates")),
          "duplicate_date_stocks":duplicate,"rows_per_date":{d:len(by_date[d]) for d in dates},
          "persisted_valid_rows":persisted_count,"errors_sample":errors[:100],
          "request_timeouts":timeout_count,"request_retries":retry_count,
          "slowest_request_seconds":round(slowest_request,2),
          "elapsed_request_seconds":round(req_elapsed,1),
          "seconds_per_stock":round(req_elapsed/len(universe),3),
          "estimated_full_universe_minutes":round(req_elapsed/60,1),
          "verdict":"PASS_100_PERCENT_COVERAGE" if passed else "NEEDS_REVIEW",
          "history_days_requested":HISTORY_DAYS,"board":BOARD,
          "note":"Current active board universe only; historical backfill uses date-specific historical universes. Explicit tradestatus=0 sessions are counted as suspended and receive no OHLC row. Unknown status, missing normal bars, invalid fields, duplicates or unresolved conflicts block publication. Complete snapshots are staged, quality-checked, backed up with SHA256 and atomically replaced with a versioned manifest."})
    except Exception as e:
        report["fatal_error"]=repr(e)
    finally:
        if logged:
            try: logout_with_slot(bs, connection_slot)
            except Exception as e: report["logout_error"]=repr(e)
        elif connection_slot is not None:
            release_connection_slot(connection_slot)
        report["elapsed_seconds"]=round(time.monotonic()-t0,1)
        write_report(report)
    # Incomplete daily datasets are never published or treated as usable inputs.
    if report.get("fatal_error") is not None:
        raise SystemExit("Data collection failed: "+str(report.get("fatal_error")))
    if report.get("verdict") != "PASS_100_PERCENT_COVERAGE":
        raise SystemExit("Data collection quality gate failed: "+str(report.get("verdict")))
    return report

if __name__=="__main__": main()
