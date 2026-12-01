#!/usr/bin/env python3
"""Full-universe BaoStock daily-bar integrity and throughput test."""
import csv, json, re, time, os
from datetime import datetime, timedelta, timezone
from pathlib import Path
import baostock as bs

# Stop the whole scan after three BaoStock reconnect cycles.
MAX_RECONNECTS = 3
RECONNECT_COUNT = 0
QUERY_SECONDS = 0.0
READ_SECONDS = 0.0
RECONNECT_SECONDS = 0.0
PROCESS_SECONDS = 0.0

class ReconnectLimitExceeded(RuntimeError):
    pass

BJ=timezone(timedelta(hours=8))
NOW=datetime.now(BJ)
TODAY=NOW.date()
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
    """Fetch one stock; record query/read/reconnect latency separately."""
    global RECONNECT_COUNT, QUERY_SECONDS, READ_SECONDS, RECONNECT_SECONDS
    last_error = None
    for attempt in range(1, MAX_RECONNECTS + 2):
        try:
            t_query = time.monotonic()
            q = bs.query_history_k_data_plus(
                code, FIELDS, start_date, end_date,
                frequency="d", adjustflag="3"
            )
            QUERY_SECONDS += time.monotonic() - t_query
            if q.error_code != "0":
                last_error = "query error: " + q.error_msg
                raise RuntimeError(last_error)
            rows = []
            t_read = time.monotonic()
            while q.next():
                rows.append(dict(zip(q.fields, q.get_row_data())))
            READ_SECONDS += time.monotonic() - t_read
            if q.error_code != "0":
                last_error = "read error: " + q.error_msg
                raise RuntimeError(last_error)
            return rows, None, attempt - 1
        except ReconnectLimitExceeded:
            raise
        except Exception as exc:
            last_error = repr(exc)
            if RECONNECT_COUNT >= MAX_RECONNECTS:
                raise ReconnectLimitExceeded(
                    "BaoStock reconnect limit reached (%d); last error: %s"
                    % (RECONNECT_COUNT, last_error)
                )
            RECONNECT_COUNT += 1
            t_reconnect = time.monotonic()
            print("BaoStock reconnect %d/%d after %s: %s" %
                  (RECONNECT_COUNT, MAX_RECONNECTS, code, last_error), flush=True)
            try:
                bs.logout()
            except Exception as logout_exc:
                print("BaoStock logout warning: " + repr(logout_exc), flush=True)
            try:
                login = bs.login()
                if login.error_code != "0":
                    last_error += "; reconnect login failed: " + login.error_msg
            except Exception as reconnect_exc:
                last_error += "; reconnect exception: " + repr(reconnect_exc)
            finally:
                RECONNECT_SECONDS += time.monotonic() - t_reconnect
            if RECONNECT_COUNT >= MAX_RECONNECTS:
                raise ReconnectLimitExceeded(
                    "BaoStock logout/login cycle reached %d; stop scan. Last error: %s"
                    % (MAX_RECONNECTS, last_error)
                )
            time.sleep(min(attempt, 2))
    return None, last_error, RECONNECT_COUNT


def write_report(x):
    REPORT.write_text(json.dumps(x,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(x,ensure_ascii=False,indent=2),flush=True)

def main():
    global PROCESS_SECONDS
    t0=time.monotonic(); logged=False
    report={"tested_at_beijing":datetime.now(BJ).isoformat(),"verdict":"FAILED_BEFORE_COMPLETION",
      "fatal_error":None,"board":BOARD,"universe_count":0,"board_counts":{},"processed_stocks":0,
      "successful_stocks":0,"api_or_processing_errors":0,"rows_received":0,"valid_rows":0,
      "invalid_rows":0,"empty_fields":{},"invalid_examples":[],"errors_sample":[],
      "no_data_stocks":0,"incomplete_stocks":0,"missing_sessions_total":0,
      "request_timeouts":0,"request_retries":0,"slowest_request_seconds":0,
      "reconnect_count":0,"query_seconds":0,"response_read_seconds":0,"reconnect_seconds":0}
    try:
        login=bs.login()
        if login.error_code!="0": raise RuntimeError("BaoStock login failed: "+login.error_msg)
        logged=True
        cal=bs.query_trade_dates(start_date=(TODAY-timedelta(days=45)).isoformat(),end_date=TODAY.isoformat())
        if cal.error_code!="0": raise RuntimeError("Trade calendar failed: "+cal.error_msg)
        days=[]
        while cal.next():
            x=dict(zip(cal.fields,cal.get_row_data()))
            if x.get("is_trading_day")=="1" and x.get("calendar_date","") <= (TODAY.isoformat() if NOW.hour >= 15 else (TODAY-timedelta(days=1)).isoformat()):
                days.append(x["calendar_date"])
        if cal.error_code!="0": raise RuntimeError("Trade calendar read failed: "+cal.error_msg)
        if HISTORY_DAYS not in (1,10):
            raise RuntimeError("HISTORY_DAYS must be 1 or 10, got "+str(HISTORY_DAYS))
        dates=days[-HISTORY_DAYS:]
        if len(dates)!=HISTORY_DAYS:
            raise RuntimeError("Need "+str(HISTORY_DAYS)+" completed sessions, got "+str(len(dates)))
        date_set=set(dates)
        report.update({"trading_dates":dates,"history_start":dates[0],"as_of_date":dates[-1]})

        rs=bs.query_all_stock(day=dates[-1])
        if rs.error_code!="0": raise RuntimeError("Stock list failed: "+rs.error_msg)
        universe=[]
        while rs.next():
            x=dict(zip(rs.fields,rs.get_row_data()))
            code=x.get("code",""); name=x.get("code_name",""); b=board(code)
            if b==BOARD and x.get("tradeStatus")=="1" and "ST" not in name.upper() and "退" not in name:
                universe.append({"code":code,"name":name,"board":b})
        if rs.error_code!="0": raise RuntimeError("Stock list read failed: "+rs.error_msg)
        universe.sort(key=lambda x:x["code"])
        counts={b:sum(1 for x in universe if x["board"]==b) for b in ("main_sh","star","main_sz","chinext")}
        report.update({"universe_count":len(universe),"board_counts":counts})
        minimums={"main_sh":1000,"main_sz":900,"star":400,"chinext":900}
        if len(universe)<minimums[BOARD]:
            raise RuntimeError("Eligible "+BOARD+" universe unexpectedly small: "+str(len(universe))+
                               " (minimum "+str(minimums[BOARD])+")")

        errors=[]; results=[]; valid_rows=[]; invalid=0; received=0; valid=0
        timeout_count=0; retry_count=0; slowest_request=0.0; progress_started=time.monotonic()
        empty_fields={}; invalid_examples=[]; missing_total=0; incomplete=0
        request_start=time.monotonic()
        for i,stock in enumerate(universe,1):
            try:
                one_start=time.monotonic()
                print("START %d/%d %s %s" % (i, len(universe), stock["code"], stock["name"]), flush=True)
                rows, fetch_error, retries=fetch_stock_rows(stock["code"],dates[0],dates[-1])
                one_elapsed=time.monotonic()-one_start
                slowest_request=max(slowest_request,one_elapsed)
                retry_count+=retries
                if fetch_error is not None:
                    if "timeout" in fetch_error.lower():
                        timeout_count+=1
                    errors.append({"code":stock["code"],"stage":"query_or_read_after_retries",
                                   "error":fetch_error,"attempts":MAX_RECONNECTS + 1,
                                   "elapsed_seconds":round(one_elapsed,2)})
                    continue
                process_start=time.monotonic()
                unexpected=[r.get("date","") for r in rows if r.get("date","") not in date_set]
                if unexpected:
                    errors.append({"code":stock["code"],"stage":"calendar_validation","unexpected_dates":unexpected[:10]})
                rows=[r for r in rows if r.get("date","") in date_set]
                received+=len(rows); got_dates={r.get("date","") for r in rows}
                missing=sorted(date_set-got_dates); missing_total+=len(missing)
                if missing: incomplete+=1
                stock_invalid=0
                for r in rows:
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
                        valid_rows.append({"date":r["date"],"code":stock["code"],"name":stock["name"],
                          "open":r["open"],"high":r["high"],"low":r["low"],"close":r["close"],
                          "volume":volume,"amount":amount,"tradestatus":status})
                results.append({"code":stock["code"],"name":stock["name"],"board":stock["board"],
                  "rows":len(rows),"valid_rows":len(rows)-stock_invalid,"invalid_rows":stock_invalid,
                  "missing_dates":missing,"unexpected_dates":unexpected,
                  "duplicate_dates":len(got_dates)!=len(rows)})
                PROCESS_SECONDS += time.monotonic()-process_start
                print("DONE %d/%d %s fetch=%.2fs rows=%d" %
                      (i, len(universe), stock["code"], one_elapsed, len(rows)), flush=True)
            except ReconnectLimitExceeded:
                raise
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
        no_data=sum(1 for x in results if x["rows"]==0)
        duplicate=sum(1 for x in results if x["duplicate_dates"])
        daily=Path("data/boards")/BOARD/"daily"; daily.mkdir(parents=True,exist_ok=True)
        by_date={d:[] for d in dates}
        for r in valid_rows: by_date[r["date"]].append(r)
        header=["date","code","name","open","high","low","close","volume","amount","tradestatus"]
        for d,rows in by_date.items():
            with (daily/(d+".csv")).open("w",newline="",encoding="utf-8-sig") as f:
                w=csv.DictWriter(f,fieldnames=header); w.writeheader()
                w.writerows(sorted(rows,key=lambda x:x["code"]))
        with (Path("data/boards")/BOARD/"universe.csv").open("w",newline="",encoding="utf-8-sig") as f:
            w=csv.DictWriter(f,fieldnames=["code","name","board"]); w.writeheader(); w.writerows(universe)
        # Keep only the latest ten daily files for this board.
        saved=sorted(daily.glob("????-??-??.csv"))
        for old_file in saved[:-10]: old_file.unlink()
        success=len(results); rate=success/len(universe)
        passed=(rate>=.98 and not errors and invalid==0 and no_data==0 and duplicate==0)
        report.update({"processed_stocks":len(universe),"successful_stocks":success,
          "api_or_processing_errors":len(errors),"success_rate":round(rate,4),
          "rows_received":received,"valid_rows":valid,"invalid_rows":invalid,
          "empty_fields":empty_fields,"invalid_examples":invalid_examples,
          "no_data_stocks":no_data,"incomplete_stocks":incomplete,"missing_sessions_total":missing_total,
          "duplicate_date_stocks":duplicate,"rows_per_date":{d:len(by_date[d]) for d in dates},
          "persisted_valid_rows":len(valid_rows),"errors_sample":errors[:100],
          "request_timeouts":timeout_count,"request_retries":retry_count,
          "slowest_request_seconds":round(slowest_request,2),
          "reconnect_count":RECONNECT_COUNT,
          "query_seconds":round(QUERY_SECONDS,2),
          "response_read_seconds":round(READ_SECONDS,2),
          "reconnect_seconds":round(RECONNECT_SECONDS,2),
          "processing_seconds":round(PROCESS_SECONDS,2),
          "elapsed_request_seconds":round(req_elapsed,1),
          "seconds_per_stock":round(req_elapsed/len(universe),3),
          "estimated_full_universe_minutes":round(req_elapsed/60,1),
          "verdict":"PASS_FULL_UNIVERSE" if passed else "NEEDS_REVIEW",
          "history_days_requested":HISTORY_DAYS,"board":BOARD,
          "note":"Only rows explicitly marked tradestatus=0 with valid identical OHLC may have blank volume/amount normalized to zero. Normal-trading rows with blanks, unknown status, or inconsistent suspended OHLC remain invalid. Missing sessions are reported separately."})
    except Exception as e:
        report["fatal_error"]=repr(e)
        report.update({"reconnect_count":RECONNECT_COUNT,
          "query_seconds":round(QUERY_SECONDS,2),
          "response_read_seconds":round(READ_SECONDS,2),
          "reconnect_seconds":round(RECONNECT_SECONDS,2),
          "processing_seconds":round(PROCESS_SECONDS,2)})
    finally:
        if logged:
            try: bs.logout()
            except Exception as e: report["logout_error"]=repr(e)
        report["elapsed_seconds"]=round(time.monotonic()-t0,1)
        write_report(report)
    if report["verdict"]!="PASS_FULL_UNIVERSE":
        raise SystemExit("Full-universe test did not pass: "+report["verdict"])

if __name__=="__main__": main()
