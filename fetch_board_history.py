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
HISTORY_START_DATE=os.getenv("HISTORY_START_DATE","").strip()
EXCLUDE_TODAY=os.getenv("EXCLUDE_TODAY","0").strip().lower() in ("1","true","yes")
TODAY=datetime.strptime(AS_OF_DATE,"%Y-%m-%d").date() if AS_OF_DATE else NOW.date()
SESSION_CUTOFF=TODAY if AS_OF_DATE else (TODAY-timedelta(days=1) if EXCLUDE_TODAY else (TODAY if NOW.hour >= 15 else TODAY-timedelta(days=1)))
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
        calendar_start=HISTORY_START_DATE or (TODAY-timedelta(days=180)).isoformat()
        cal=bs.query_trade_dates(start_date=calendar_start,end_date=TODAY.isoformat())
        if cal.error_code!="0": raise RuntimeError("Trade calendar failed: "+cal.error_msg)
        days=[]
        while cal.next():
            x=dict(zip(cal.fields,cal.get_row_data()))
            if x.get("is_trading_day")=="1" and x.get("calendar_date","") <= SESSION_CUTOFF.isoformat():
                days.append(x["calendar_date"])
        if cal.error_code!="0": raise RuntimeError("Trade calendar read failed: "+cal.error_msg)
        if HISTORY_START_DATE:
            dates=[d for d in days if d >= HISTORY_START_DATE]
            if not dates:
                raise RuntimeError("No completed trading sessions since HISTORY_START_DATE="+HISTORY_START_DATE)
        else:
            if HISTORY_DAYS not in (1,10,11,60):
                raise RuntimeError("HISTORY_DAYS must be 1, 10, 11, or 60, got "+str(HISTORY_DAYS))
            dates=days[-HISTORY_DAYS:]
            if len(dates)!=HISTORY_DAYS:
                raise RuntimeError("Need "+str(HISTORY_DAYS)+" completed sessions, got "+str(len(dates)))
        date_set=set(dates)
        report.update({"trading_dates":dates,"history_start":dates[0],"as_of_date":dates[-1],
                       "history_start_requested":HISTORY_START_DATE or None,"history_days_requested":len(dates)})

        # Freeze the stock universe at the requested as-of date (2026-12-02 for this
        # backfill). Only stocks listed and active on that date belong to the universe.
        universe_date=AS_OF_DATE or dates[-1]
        latest_pool=bs.query_all_stock(day=universe_date)
        if latest_pool.error_code!="0":
            raise RuntimeError("Current stock list failed for "+dates[-1]+": "+latest_pool.error_msg)
        stock_meta={}
        excluded_st_codes=[]; excluded_delisting_name_codes=[]; excluded_other_status_codes=[]
        while latest_pool.next():
            x=dict(zip(latest_pool.fields,latest_pool.get_row_data()))
            code=x.get("code",""); name=x.get("code_name",""); b=board(code)
            if b==BOARD:
                if "ST" in name.upper():
                    excluded_st_codes.append(code)
                elif "退" in name:
                    excluded_delisting_name_codes.append(code)
                elif x.get("tradeStatus") not in ("0","1"):
                    excluded_other_status_codes.append(code)
                else:
                    stock_meta[code]={"code":code,"name":name,"board":b}
        if latest_pool.error_code!="0":
            raise RuntimeError("Current stock list read failed: "+latest_pool.error_msg)
        baseline_universe=sorted(stock_meta.values(),key=lambda x:x["code"])
        # One bulk metadata query validates IPO and delisting dates. The collection
        # universe is the baseline list minus securities delisted by the final date.
        basic=bs.query_stock_basic()
        if basic.error_code!="0":
            raise RuntimeError("Stock basic metadata query failed: "+basic.error_msg)
        basic_by_code={}
        while basic.next():
            x=dict(zip(basic.fields,basic.get_row_data()))
            if x.get("type")=="1":
                basic_by_code[x.get("code","")]={"ipo_date":x.get("ipoDate",""),"out_date":x.get("outDate","")}
        if basic.error_code!="0":
            raise RuntimeError("Stock basic metadata read failed: "+basic.error_msg)
        # The bulk endpoint can omit IPO dates for individual securities. Retry those
        # codes through the documented single-code endpoint; never infer IPO dates
        # from the first returned K-line because a stock may have been suspended.
        missing_basic=[x["code"] for x in baseline_universe
                       if not basic_by_code.get(x["code"]) or not basic_by_code[x["code"]].get("ipo_date")]
        for missing_code in missing_basic:
            single=bs.query_stock_basic(code=missing_code)
            if single.error_code!="0":
                raise RuntimeError("IPO-date fallback query failed for "+missing_code+": "+single.error_msg)
            found=False
            while single.next():
                item=dict(zip(single.fields,single.get_row_data()))
                if item.get("code")==missing_code and item.get("type")=="1" and item.get("ipoDate"):
                    basic_by_code[missing_code]={"ipo_date":item.get("ipoDate",""),"out_date":item.get("outDate","")}
                    found=True
            if single.error_code!="0":
                raise RuntimeError("IPO-date fallback read failed for "+missing_code+": "+single.error_msg)
            if not found:
                raise RuntimeError("IPO date remains unavailable after individual lookup: "+missing_code)
        delisted_during_window=[x["code"] for x in baseline_universe
                                if basic_by_code[x["code"]].get("out_date")
                                and basic_by_code[x["code"]]["out_date"] <= dates[-1]]
        universe=[x for x in baseline_universe if x["code"] not in set(delisted_during_window)]
        expected_by_code={}
        actual_expected_by_code={}
        pre_ipo_by_code={}
        for stock in universe:
            meta=basic_by_code[stock["code"]]
            ipo_date=meta["ipo_date"]
            stock["ipo_date"]=ipo_date
            # The full stock-session grid includes explicit pre-IPO placeholders.
            expected_by_code[stock["code"]]=set(dates)
            actual_expected_by_code[stock["code"]]={d for d in dates if d >= ipo_date}
            pre_ipo_by_code[stock["code"]]={d for d in dates if d < ipo_date}
            if not actual_expected_by_code[stock["code"]]:
                raise RuntimeError("No actual trading sessions in selected window: "+stock["code"])
        counts={b:sum(1 for x in universe if x["board"]==b) for b in ("main_sh","star","main_sz","chinext")}
        report.update({"baseline_universe_count":len(baseline_universe),
                       "excluded_st_count":len(excluded_st_codes),
                       "excluded_st_codes_sample":excluded_st_codes[:100],
                       "excluded_delisting_name_count":len(excluded_delisting_name_codes),
                       "excluded_other_trade_status_count":len(excluded_other_status_codes),
                       "excluded_delisted_during_window_count":len(delisted_during_window),
                       "excluded_delisted_codes_sample":delisted_during_window[:100],
                       "universe_count":len(universe),"board_counts":counts,
                       "collection_universe_date":universe_date})
        minimums={"main_sh":1000,"main_sz":900,"star":400,"chinext":900}
        if len(universe)<minimums[BOARD]:
            raise RuntimeError("Eligible "+BOARD+" universe unexpectedly small: "+str(len(universe))+
                               " (minimum "+str(minimums[BOARD])+")")
        errors=[]; results=[]; valid_rows=[]; invalid=0; received=0; valid=0
        valid_expected_keys=set(); valid_dates_by_stock={x["code"]:set() for x in universe}
        duplicate_rows=0; storage_conflicts=[]
        timeout_count=0; retry_count=0; slowest_request=0.0; progress_started=time.monotonic()
        empty_fields={}; invalid_examples=[]; missing_total=0; incomplete=0
        request_start=time.monotonic()
        # Pre-IPO placeholders are an explicit, separately counted data class.
        # They complete the date grid but do not replace missing post-IPO data.
        placeholder_count=0
        for stock in universe:
            for d in sorted(pre_ipo_by_code[stock["code"]]):
                valid_rows.append({"date":d,"code":stock["code"],"name":stock["name"],
                  "open":"-1","high":"-1","low":"-1","close":"-1",
                  "volume":"-1","amount":"-1","tradestatus":"-1"})
                valid_expected_keys.add((stock["code"],d))
                valid_dates_by_stock[stock["code"]].add(d)
                placeholder_count+=1
                valid+=1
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
                    results.append({"code":stock["code"],"name":stock["name"],"board":stock["board"],
                                    "rows":0,"valid_rows":0,"invalid_rows":0,"ipo_date":stock["ipo_date"],
                                    "expected_sessions":len(actual_expected_by_code[stock["code"]]),
                                    "missing_dates":sorted(actual_expected_by_code[stock["code"]]),
                                    "unexpected_dates":[],"duplicate_dates":False,"duplicate_rows":0})
                    continue
                stock_expected_dates=actual_expected_by_code[stock["code"]]
                unexpected=[r.get("date","") for r in rows if r.get("date","") not in stock_expected_dates]
                if unexpected:
                    errors.append({"code":stock["code"],"stage":"calendar_or_listing_validation","unexpected_dates":unexpected[:10]})
                rows=[r for r in rows if r.get("date","") in stock_expected_dates]
                received+=len(rows); got_dates={r.get("date","") for r in rows}
                missing=sorted(stock_expected_dates-got_dates)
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
                        valid_dates_by_stock[stock["code"]].add(r["date"])
                        valid_rows.append({"date":r["date"],"code":stock["code"],"name":stock["name"],
                          "open":r["open"],"high":r["high"],"low":r["low"],"close":r["close"],
                          "volume":volume,"amount":amount,"tradestatus":status})
                results.append({"code":stock["code"],"name":stock["name"],"board":stock["board"],
                  "rows":len(rows),"valid_rows":len(rows)-stock_invalid,"invalid_rows":stock_invalid,
                  "ipo_date":stock["ipo_date"],"expected_sessions":len(stock_expected_dates),
                  "missing_dates":missing,"unexpected_dates":unexpected,
                  "duplicate_dates":bool(duplicate_for_stock),"duplicate_rows":duplicate_for_stock})
            except Exception as e:
                errors.append({"code":stock["code"],"stage":"processing","error":repr(e)})
                if not any(x["code"]==stock["code"] for x in results):
                    results.append({"code":stock["code"],"name":stock["name"],"board":stock["board"],
                                    "rows":0,"valid_rows":0,"invalid_rows":0,"missing_dates":dates,
                                    "unexpected_dates":[],"duplicate_dates":False,"duplicate_rows":0})
            if i%20==0 or i==len(universe):
                elapsed=time.monotonic()-progress_started
                avg=elapsed/i
                eta=max(0,avg*(len(universe)-i))
                print("progress %d/%d (%.1f%%) processed=%d stock_errors=%d retries=%d terminal_timeouts=%d rows=%d invalid=%d elapsed=%.1fmin eta=%.1fmin current=%s"%
                      (i,len(universe),100*i/len(universe),len(results),len(errors),retry_count,
                       timeout_count,received,invalid,elapsed/60,eta/60,stock["code"]),flush=True)

        req_elapsed=time.monotonic()-request_start
        # Coverage is checked against independent IPO dates for the current
        # active non-ST universe; no first-returned-row inference is permitted.
        missing_by_stock={}
        expected_sessions=0
        for stock in universe:
            expected_dates=expected_by_code[stock["code"]]
            expected_sessions+=len(expected_dates)
            got=valid_dates_by_stock[stock["code"]]
            missing_by_stock[stock["code"]]=sorted(expected_dates-got)
        missing_total=sum(len(v) for v in missing_by_stock.values())
        incomplete=sum(1 for v in missing_by_stock.values() if v)
        for item in results:
            expected=expected_by_code.get(item["code"],set())
            item["missing_dates"]=missing_by_stock.get(item["code"],[])
            item["expected_sessions"]=len(expected)
            item["valid_sessions"]=len(expected)-len(item["missing_dates"])
        no_data=sum(1 for x in results if x["rows"]==0)
        zero_data_stocks=[{"code":x["code"],"name":x["name"]} for x in results if x["rows"]==0]
        duplicate=sum(1 for x in results if x["duplicate_dates"])
        daily=Path("data/boards")/BOARD/"daily"; daily.mkdir(parents=True,exist_ok=True)
        by_date={d:[] for d in dates}
        for r in valid_rows: by_date[r["date"]].append(r)
        header=["date","code","name","open","high","low","close","volume","amount","tradestatus"]
        expected_all_keys={(stock["code"],d) for stock in universe for d in dates}
        # Build the complete candidate dataset in memory first. Nothing is written
        # to the repository until every strict quality gate has passed.
        merged_by_key={}
        for d in dates:
            p=daily/(d+".csv")
            if p.exists():
                with p.open(newline="",encoding="utf-8-sig") as rf:
                    for oldrow in csv.DictReader(rf):
                        key=(oldrow.get("code",""),oldrow.get("date",""))
                        if key in expected_all_keys: merged_by_key[key]=oldrow
        for row in valid_rows:
            key=(row["code"],row["date"])
            if key in merged_by_key:
                oldrow=merged_by_key[key]
                if any(str(oldrow.get(k,""))!=str(row.get(k,"")) for k in ("open","high","low","close","volume","amount","tradestatus")):
                    storage_conflicts.append({"code":key[0],"date":key[1],"kept":"existing_valid_row"})
                    continue
            else: merged_by_key[key]=row
        merged_by_date={d:[] for d in dates}
        for (_,dt),row in merged_by_key.items():
            if dt in merged_by_date:
                merged_by_date[dt].append(row)
        persisted_count=0
        success=sum(1 for item in results
                    if item.get("valid_sessions",0)==item.get("expected_sessions",-1)
                    and item.get("invalid_rows",0)==0
                    and not item.get("duplicate_dates")
                    and not item.get("unexpected_dates"))
        rate=success/len(universe) if universe else 0.0
        coverage=(valid/expected_sessions) if expected_sessions else 0.0
        passed=(coverage==1.0 and missing_total==0 and invalid==0 and
                duplicate_rows==0 and not errors and not storage_conflicts and
                len(valid_expected_keys)==expected_sessions and
                set(merged_by_key)==expected_all_keys and len(merged_by_key)==expected_sessions)
        report.update({"processed_stocks":len(universe),"successful_stocks":success,
          "api_or_processing_errors":len(errors),"success_rate":round(rate,4),"expected_stock_session_records":expected_sessions,"valid_expected_stock_session_records":len(valid_expected_keys),"stock_session_coverage":round(coverage,6),
          "rows_received":received,"actual_valid_rows":valid-placeholder_count,
          "pre_ipo_placeholder_rows":placeholder_count,"valid_rows_including_placeholders":valid,
          "invalid_rows":invalid,"duplicate_rows":duplicate_rows,"storage_conflicts":storage_conflicts[:100],
          "empty_fields":empty_fields,"invalid_examples":invalid_examples,
          "no_data_stocks":no_data,"incomplete_stocks":incomplete,"missing_sessions_total":missing_total,"zero_data_stocks":zero_data_stocks,
          "duplicate_date_stocks":duplicate,"rows_per_date":{d:len(by_date[d]) for d in dates},
          "persisted_valid_rows":persisted_count,"errors_sample":errors[:100],
          "request_timeouts":timeout_count,"request_retries":retry_count,
          "slowest_request_seconds":round(slowest_request,2),
          "elapsed_request_seconds":round(req_elapsed,1),
          "seconds_per_stock":round(req_elapsed/len(universe),3),
          "estimated_full_universe_minutes":round(req_elapsed/60,1),
          "verdict":"PASS_100_PERCENT_COVERAGE" if passed else "NEEDS_REVIEW",
          "history_days_requested":len(dates),"board":BOARD,
          "note":"Universe is frozen from BaoStock query_all_stock on AS_OF_DATE (2026-12-02), excluding ST and delisting-tagged names. The complete grid contains every selected stock on every requested trading date. Dates before the independently verified ipoDate are explicit -1 placeholders; dates on/after ipoDate require real BaoStock daily bars. Post-IPO gaps, invalid rows, duplicates, API errors, and storage key mismatches fail the 100% gate."})
        if passed:
            with (Path("data/boards")/BOARD/"universe.csv").open("w",newline="",encoding="utf-8-sig") as uf:
                writer=csv.DictWriter(uf,fieldnames=["code","name","board","ipo_date"])
                writer.writeheader()
                writer.writerows({k:stock[k] for k in ("code","name","board","ipo_date")} for stock in universe)
            for d in dates:
                with (daily/(d+".csv")).open("w",newline="",encoding="utf-8-sig") as wf:
                    writer=csv.DictWriter(wf,fieldnames=header)
                    writer.writeheader()
                    writer.writerows(sorted(merged_by_date[d],key=lambda x:x["code"]))
            persisted_count=len(merged_by_key)
            report["persisted_valid_rows"]=persisted_count
            print("Persistence complete: %d valid rows across %d sessions" % (persisted_count,len(dates)),flush=True)
        else:
            print("Strict quality gate failed; candidate rows were NOT persisted.",flush=True)
    except Exception as e:
        report["fatal_error"]=repr(e)
    finally:
        if logged:
            try: bs.logout()
            except Exception as e: report["logout_error"]=repr(e)
        report["elapsed_seconds"]=round(time.monotonic()-t0,1)
        write_report(report)
    if report.get("fatal_error") is not None or report.get("verdict") != "PASS_100_PERCENT_COVERAGE":
        raise SystemExit("Data collection quality gate failed: "+str(report.get("verdict")))

if __name__=="__main__": main()
