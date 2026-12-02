#!/usr/bin/env python3
"""Full-universe BaoStock daily-bar integrity and throughput test."""
import csv, json, re, time, os, socket
from datetime import datetime, timedelta, timezone
from pathlib import Path
import baostock as bs

# BaoStock uses blocking sockets; bound waits so a stalled response cannot
# hold an entire board scan indefinitely.
socket.setdefaulttimeout(30)
MAX_REQUEST_ATTEMPTS = 3

BJ=timezone(timedelta(hours=8))
NOW=datetime.now(BJ)
AS_OF_DATE=os.getenv("AS_OF_DATE","").strip()
TODAY=datetime.strptime(AS_OF_DATE,"%Y-%m-%d").date() if AS_OF_DATE else NOW.date()
SESSION_CUTOFF=TODAY if AS_OF_DATE else (TODAY if NOW.hour >= 15 else TODAY-timedelta(days=1))
HISTORY_DAYS=int(os.getenv("HISTORY_DAYS","1"))
BOARD=os.getenv("BOARD","").strip()
VALID_BOARDS=("main_sh","main_sz","star","chinext")
if BOARD not in VALID_BOARDS:
    raise RuntimeError("BOARD must be one of: "+", ".join(VALID_BOARDS))
OUT=Path("output"); OUT.mkdir(exist_ok=True)
REPORT=OUT/(BOARD+"_baostock_report.json")
FIELDS="date,code,open,high,low,close,volume,amount,tradestatus,isST"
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
            return rows, None, attempt - 1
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
    return None, last_error, MAX_REQUEST_ATTEMPTS - 1

def write_report(x):
    REPORT.write_text(json.dumps(x,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(x,ensure_ascii=False,indent=2),flush=True)

def main():
    t0=time.monotonic(); logged=False
    report={"tested_at_beijing":datetime.now(BJ).isoformat(),"as_of_date":TODAY.isoformat(),"verdict":"FAILED_BEFORE_COMPLETION",
      "fatal_error":None,"board":BOARD,"universe_count":0,"board_counts":{},"processed_stocks":0,
      "successful_stocks":0,"api_or_processing_errors":0,"rows_received":0,"valid_rows":0,
      "invalid_rows":0,"empty_fields":{},"invalid_examples":[],"errors_sample":[],
      "no_data_stocks":0,"incomplete_stocks":0,"missing_sessions_total":0,
      "request_timeouts":0,"request_retries":0,"slowest_request_seconds":0}
    try:
        login=bs.login()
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
        if HISTORY_DAYS not in (1,10,11,60):
            raise RuntimeError("HISTORY_DAYS must be 1, 10, 11, or 60, got "+str(HISTORY_DAYS))
        dates=days[-HISTORY_DAYS:]
        if len(dates)!=HISTORY_DAYS:
            raise RuntimeError("Need "+str(HISTORY_DAYS)+" completed sessions, got "+str(len(dates)))
        date_set=set(dates)
        report.update({"trading_dates":dates,"history_start":dates[0],"as_of_date":dates[-1]})

        # Fast collection path: query the current board universe once.
        # Historical stock-session coverage is audited only AFTER all daily bars
        # have been fetched and persisted, so audit latency cannot delay collection.
        latest_pool=bs.query_all_stock(day=dates[-1])
        if latest_pool.error_code!="0":
            raise RuntimeError("Current stock list failed for "+dates[-1]+": "+latest_pool.error_msg)
        stock_meta={}
        while latest_pool.next():
            x=dict(zip(latest_pool.fields,latest_pool.get_row_data()))
            code=x.get("code",""); name=x.get("code_name",""); b=board(code)
            if b==BOARD and x.get("tradeStatus")=="1" and "ST" not in name.upper() and "退" not in name:
                stock_meta[code]={"code":code,"name":name,"board":b}
        if latest_pool.error_code!="0":
            raise RuntimeError("Current stock list read failed: "+latest_pool.error_msg)
        universe=sorted(stock_meta.values(),key=lambda x:x["code"])
        counts={b:sum(1 for x in universe if x["board"]==b) for b in ("main_sh","star","main_sz","chinext")}
        report.update({"universe_count":len(universe),"board_counts":counts,
                       "collection_universe_date":dates[-1]})
        minimums={"main_sh":1000,"main_sz":900,"star":400,"chinext":900}
        if len(universe)<minimums[BOARD]:
            raise RuntimeError("Eligible "+BOARD+" universe unexpectedly small: "+str(len(universe))+
                               " (minimum "+str(minimums[BOARD])+")")
        errors=[]; results=[]; valid_rows=[]; invalid=0; received=0; valid=0
        valid_expected_keys=set(); duplicate_rows=0; storage_conflicts=[]
        timeout_count=0; retry_count=0; slowest_request=0.0; progress_started=time.monotonic()
        empty_fields={}; invalid_examples=[]; missing_total=0; incomplete=0
        request_start=time.monotonic()
        for i,stock in enumerate(universe,1):
            try:
                one_start=time.monotonic()
                rows, fetch_error, retries=fetch_stock_rows(stock["code"],dates[0],dates[-1])
                one_elapsed=time.monotonic()-one_start
                slowest_request=max(slowest_request,one_elapsed)
                retry_count+=retries
                if fetch_error is not None:
                    if "timeout" in fetch_error.lower():
                        timeout_count+=1
                    errors.append({"code":stock["code"],"stage":"query_or_read_after_retries",
                                   "error":fetch_error,"attempts":MAX_REQUEST_ATTEMPTS,
                                   "elapsed_seconds":round(one_elapsed,2)})
                    continue
                unexpected=[r.get("date","") for r in rows if r.get("date","") not in date_set]
                if unexpected:
                    errors.append({"code":stock["code"],"stage":"calendar_validation","unexpected_dates":unexpected[:10]})
                rows=[r for r in rows if r.get("date","") in date_set]
                received+=len(rows); got_dates={r.get("date","") for r in rows}
                # Do not infer missing sessions from the current universe.
                # Date-specific eligibility is checked in the post-collection audit.
                expected_dates=set(date_set)
                missing=[]
                counts_by_date={}
                for rr in rows: counts_by_date[rr.get("date","")]=counts_by_date.get(rr.get("date",""),0)+1
                duplicate_for_stock=sum(n-1 for n in counts_by_date.values() if n>1)
                duplicate_rows+=duplicate_for_stock
                duplicate_date_values={d for d,n in counts_by_date.items() if n>1}
                stock_invalid=duplicate_for_stock
                for r in rows:
                    if r.get("date","") in duplicate_date_values: continue
                    missing_prices=[k for k in PRICE_FIELDS if not r.get(k,"").strip()]
                    malformed=[]
                    nums={}
                    for k in PRICE_FIELDS:
                        v=r.get(k,"").strip()
                        if v:
                            try:
                                nums[k]=float(v)
                                if nums[k]<=0: malformed.append(k)
                            except ValueError: malformed.append(k)
                    status=r.get("tradestatus","").strip()
                    volume=r.get("volume","").strip()
                    amount=r.get("amount","").strip()
                    repair_note=None
                    # BaoStock documents suspended daily bars as unchanged OHLC,
                    # zero volume/amount, and blank turnover. Only repair blank
                    # volume/amount when the explicit status is suspended and
                    # all four valid OHLC values are identical.
                    if status=="0" and not missing_prices and not malformed:
                        if len(set(nums.values()))==1:
                            if not volume: volume="0"
                            if not amount: amount="0"
                            repair_note="suspended_status_confirmed_zero_volume_amount"
                        else:
                            malformed.append("suspended_ohlc_not_identical")
                    missing_fields=missing_prices + [k for k,v in (("volume",volume),("amount",amount)) if not v]
                    for k,v in (("volume",volume),("amount",amount)):
                        if v:
                            try:
                                if float(v)<0: malformed.append(k)
                            except ValueError: malformed.append(k)
                    if status not in ("0","1"): malformed.append("tradestatus")
                    if status=="1" and (not r.get("volume","").strip() or not r.get("amount","").strip()):
                        missing_fields=[*missing_fields, *[k for k in ("volume","amount") if not r.get(k,"").strip()]]
                    if missing_fields or malformed:
                        invalid+=1; stock_invalid+=1
                        for k in set(missing_fields): empty_fields[k]=empty_fields.get(k,0)+1
                        if len(invalid_examples)<100:
                            invalid_examples.append({"code":stock["code"],"name":stock["name"],"date":r.get("date"),
                              "tradestatus":status,"empty_fields":sorted(set(missing_fields)),
                              "malformed_fields":malformed,"ohlc_identical":bool(nums) and len(set(nums.values()))==1})
                    else:
                        valid+=1
                        valid_expected_keys.add((stock["code"],r["date"]))
                        valid_rows.append({"date":r["date"],"code":stock["code"],"name":stock["name"],
                          "open":r["open"],"high":r["high"],"low":r["low"],"close":r["close"],
                          "volume":volume,"amount":amount,"tradestatus":status})
                results.append({"code":stock["code"],"name":stock["name"],"board":stock["board"],
                  "rows":len(rows),"valid_rows":len(rows)-stock_invalid,"invalid_rows":stock_invalid,
                  "missing_dates":missing,"unexpected_dates":unexpected,
                  "duplicate_dates":bool(duplicate_for_stock),"duplicate_rows":duplicate_for_stock})
            except Exception as e:
                errors.append({"code":stock["code"],"stage":"processing","error":repr(e)})
            if i%20==0 or i==len(universe):
                elapsed=time.monotonic()-progress_started
                avg=elapsed/i
                eta=max(0,avg*(len(universe)-i))
                print("progress %d/%d (%.1f%%) successful=%d errors=%d retries=%d timeouts=%d rows=%d invalid=%d elapsed=%.1fmin eta=%.1fmin"%
                      (i,len(universe),100*i/len(universe),len(results),len(errors),retry_count,
                       timeout_count,received,invalid,elapsed/60,eta/60),flush=True)

        req_elapsed=time.monotonic()-request_start
        # Post-collection audit: retrieve each historical day's eligible universe
        # only after all current-universe daily bars have been collected.
        eligible_by_date={}
        historical_only_codes={}
        audit_errors=[]
        audit_attempts=3
        for d in dates:
            day_codes=set()
            last_error=None
            for attempt in range(1,audit_attempts+1):
                try:
                    rs=bs.query_all_stock(day=d)
                    if rs.error_code!="0":
                        raise RuntimeError(rs.error_msg)
                    while rs.next():
                        x=dict(zip(rs.fields,rs.get_row_data()))
                        code=x.get("code",""); name=x.get("code_name",""); b=board(code)
                        if b==BOARD and x.get("tradeStatus")=="1" and "ST" not in name.upper() and "退" not in name:
                            day_codes.add(code)
                            if code not in stock_meta:
                                historical_only_codes[code]={"code":code,"name":name,"board":b}
                    if rs.error_code!="0":
                        raise RuntimeError(rs.error_msg)
                    last_error=None
                    break
                except Exception as exc:
                    last_error=repr(exc)
                    if attempt<audit_attempts:
                        try:
                            bs.logout()
                        except Exception:
                            pass
                        try:
                            relog=bs.login()
                            if relog.error_code!="0":
                                last_error += "; relogin failed: "+relog.error_msg
                        except Exception as reconnect_exc:
                            last_error += "; relogin exception: "+repr(reconnect_exc)
                        time.sleep(attempt*2)
            if last_error is not None:
                audit_errors.append({"date":d,"attempts":audit_attempts,"error":last_error})
            else:
                eligible_by_date[d]=day_codes

        expected_keys={(code,d) for d,codes in eligible_by_date.items() for code in codes}
        valid_row_keys={(r["code"],r["date"]) for r in valid_rows}
        valid_expected_keys=valid_row_keys & expected_keys
        missing_keys=expected_keys-valid_row_keys
        missing_total=len(missing_keys)
        missing_by_stock={}
        for code,d in missing_keys:
            missing_by_stock.setdefault(code,[]).append(d)
        incomplete=len(missing_by_stock)
        for item in results:
            item["missing_dates"]=sorted(missing_by_stock.get(item["code"],[]))
            item["historical_expected_sessions"]=sum(1 for d,codes in eligible_by_date.items() if item["code"] in codes)
            item["valid_expected_sessions"]=sum(1 for d in dates if (item["code"],d) in valid_expected_keys)
        expected_sessions=len(expected_keys)
        report.update({
            "historical_universe_audit_completed":len(eligible_by_date)==len(dates),
            "historical_universe_audit_errors":audit_errors,
            "historical_only_stock_count":len(historical_only_codes),
            "historical_only_stocks_sample":list(historical_only_codes.values())[:100],
            "expected_stock_session_records":expected_sessions,
            "valid_expected_stock_session_records":len(valid_expected_keys),
            "stock_session_coverage":round(len(valid_expected_keys)/expected_sessions,6) if expected_sessions else None,
            "daily_eligible_counts":{d:len(v) for d,v in eligible_by_date.items()}
        })
        if audit_errors:
            report["audit_verdict"]="INCOMPLETE_HISTORICAL_UNIVERSE_AUDIT"
        else:
            report["audit_verdict"]="COMPLETE"
        no_data=sum(1 for x in results if x["rows"]==0)
        duplicate=sum(1 for x in results if x["duplicate_dates"])
        daily=Path("data/boards")/BOARD/"daily"; daily.mkdir(parents=True,exist_ok=True)
        by_date={d:[] for d in dates}
        for r in valid_rows: by_date[r["date"]].append(r)
        header=["date","code","name","open","high","low","close","volume","amount","tradestatus"]
        latest_codes=eligible_by_date.get(dates[-1],set())
        latest_universe=[stock_meta[c] for c in sorted(latest_codes)]
        with (Path("data/boards")/BOARD/"universe.csv").open("w",newline="",encoding="utf-8-sig") as f:
            w=csv.DictWriter(f,fieldnames=["code","name","board"]); w.writeheader(); w.writerows(latest_universe)
        # Historical daily bars are append-only: never delete older sessions.
        # HISTORY_DAYS controls the requested fetch window, not retention.
        success=len(results); rate=success/len(universe)
        coverage=(len(valid_expected_keys)/expected_sessions) if expected_sessions else 0.0
        daily=Path("data/boards")/BOARD/"daily"; daily.mkdir(parents=True,exist_ok=True)
        header=["date","code","name","open","high","low","close","volume","amount","tradestatus"]
        merged_by_key={}
        for d in dates:
            p=daily/(d+".csv")
            if p.exists():
                with p.open(newline="",encoding="utf-8-sig") as rf:
                    for oldrow in csv.DictReader(rf):
                        key=(oldrow.get("code",""),oldrow.get("date",""))
                        if key[0] and key[1] in date_set: merged_by_key[key]=oldrow
        for row in valid_rows:
            key=(row["code"],row["date"])
            if key in merged_by_key:
                oldrow=merged_by_key[key]
                if any(str(oldrow.get(k,""))!=str(row.get(k,"")) for k in ("open","high","low","close","volume","amount","tradestatus")):
                    storage_conflicts.append({"code":key[0],"date":key[1],"kept":"existing_valid_row"})
                    continue
            else: merged_by_key[key]=row
        for d in dates:
            rows=[r for (c,dt),r in merged_by_key.items() if dt==d]
            with (daily/(d+".csv")).open("w",newline="",encoding="utf-8-sig") as wf:
                w=csv.DictWriter(wf,fieldnames=header); w.writeheader(); w.writerows(sorted(rows,key=lambda x:x["code"]))
        persisted_count=len(merged_by_key)
        passed=(not audit_errors and coverage>=.99 and duplicate_rows==0 and not storage_conflicts)
        report.update({"processed_stocks":len(universe),"successful_stocks":success,
          "api_or_processing_errors":len(errors),"success_rate":round(rate,4),"expected_stock_session_records":expected_sessions,"valid_expected_stock_session_records":len(valid_expected_keys),"stock_session_coverage":round(coverage,6),
          "rows_received":received,"valid_rows":valid,"invalid_rows":invalid,"duplicate_rows":duplicate_rows,"storage_conflicts":storage_conflicts[:100],
          "empty_fields":empty_fields,"invalid_examples":invalid_examples,
          "no_data_stocks":no_data,"incomplete_stocks":incomplete,"missing_sessions_total":missing_total,
          "duplicate_date_stocks":duplicate,"rows_per_date":{d:len(by_date[d]) for d in dates},
          "persisted_valid_rows":persisted_count,"errors_sample":errors[:100],
          "request_timeouts":timeout_count,"request_retries":retry_count,
          "slowest_request_seconds":round(slowest_request,2),
          "elapsed_request_seconds":round(req_elapsed,1),
          "seconds_per_stock":round(req_elapsed/len(universe),3),
          "estimated_full_universe_minutes":round(req_elapsed/60,1),
          "verdict":"PASS_99_PERCENT_COVERAGE" if passed else ("AUDIT_INCOMPLETE_DATA_SAVED" if audit_errors else "NEEDS_REVIEW"),
          "history_days_requested":HISTORY_DAYS,"board":BOARD,
          "note":"Daily bars are collected from the current board universe first. Historical date-specific eligible universes are queried only after collection for the final audit. Invalid and duplicate records are excluded, never fabricated. Existing stored rows are retained on missing fetches; conflicting new rows do not overwrite stored rows."})
    except Exception as e:
        report["fatal_error"]=repr(e)
    finally:
        if logged:
            try: bs.logout()
            except Exception as e: report["logout_error"]=repr(e)
        report["elapsed_seconds"]=round(time.monotonic()-t0,1)
        write_report(report)
    # Data collection and persistence are not discarded because a post-run
    # audit endpoint is unavailable. The report carries the audit failure. 
    if report.get("fatal_error") is not None:
        raise SystemExit("Data collection failed: "+str(report["fatal_error"]))

if __name__=="__main__": main()
