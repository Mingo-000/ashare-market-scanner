#!/usr/bin/env python3
"""Four-board point-in-time historical replay; sends one email per trading date."""
import json, os, time
from pathlib import Path
import pandas as pd

DATES=[x.strip() for x in os.getenv("HISTORICAL_DATES","2026-11-20,2026-11-23,2026-11-24,2026-11-25").split(",") if x.strip()]
TARGET=os.getenv("TARGET_TIME","14:40")
os.environ["ASHARE_SKIP_MARKET_CONTEXT_COLLECTION"]="true"
os.environ["ASHARE_DISABLE_NOTIFICATIONS"]="true"
ROOT=Path(__file__).resolve().parent
OUT_ROOT=ROOT/"output"/"historical_four_boards"

# Ensure the scanner uses the historical cutoff before it is imported.
os.environ["TARGET_TIME"]=TARGET
import ashare.orchestration.afternoon_1440_task as task

def add_forward_performance(report, histories, trade_date):
    all_candidates=[c for b in report["boards"] for c in b.get("candidates",[])]
    for c in all_candidates:
        board=c["board"]
        prefix="sh." if board in ("main_sh","star") else "sz."
        code=prefix+c["code"]
        g=histories[board].get(code)
        values={"next_1d_pct":None,"next_3d_pct":None,"next_5d_pct":None,
                "next5_max_gain_pct":None,"next5_max_drawdown_pct":None,"forward_sessions_available":0}
        if g is not None:
            future=g[g["date"]>pd.Timestamp(trade_date)].sort_values("date").head(5)
            values["forward_sessions_available"]=len(future)
            entry=float(c["session_close"])
            for n in (1,3,5):
                if len(future)>=n:
                    values[f"next_{n}d_pct"]=round((float(future.iloc[n-1]["close"])/entry-1)*100,3)
            if len(future):
                values["next5_max_gain_pct"]=round((float(future["high"].max())/entry-1)*100,3)
                values["next5_max_drawdown_pct"]=round((float(future["low"].min())/entry-1)*100,3)
        c.update(values)
    def stats(items,key):
        vals=[x[key] for x in items if x.get(key) is not None]
        return {"n":len(vals),"positive_rate_pct":round(sum(v>0 for v in vals)/len(vals)*100,2) if vals else None,
                "mean_return_pct":round(sum(vals)/len(vals),3) if vals else None}
    report["performance"]={"ALL":{},"by_board":{}}
    for key in ("next_1d_pct","next_3d_pct","next_5d_pct"):
        report["performance"]["ALL"][key]=stats(all_candidates,key)
    for b in report["boards"]:
        items=b.get("candidates",[])
        report["performance"]["by_board"][b["board"]]={key:stats(items,key) for key in ("next_1d_pct","next_3d_pct","next_5d_pct")}
    report["performance_note"]="Forward daily bars are used only for evaluation, never for selection. Samples may have fewer than five future sessions."

def run_date(trade_date, histories):
    outdir=OUT_ROOT/trade_date
    prior=outdir/"four_board_historical_report.json"
    if prior.exists():
        try:
            old=json.loads(prior.read_text(encoding="utf-8"))
            if str(old.get("email_status","")).startswith("SMTP_ACCEPTED"):
                print(f"{trade_date}: already emailed; skip duplicate",flush=True)
                return
        except Exception:
            pass
    outdir.mkdir(parents=True,exist_ok=True)
    task.OUT=outdir
    report={"trade_date":trade_date,"target_interval":"14:40-14:45","target_bar_end_time":TARGET,
            "data_source":"Tencent native m5 history (max 640 bars per symbol); repository four-board universe and daily history",
            "strategy_parameters":task.P,"boards":[]}
    for board in task.BOARDS:
        print(f"{trade_date}: START {board}",flush=True)
        try:
            result=task.scan_board(board,trade_date)
        except Exception as e:
            result={"board":board,"board_name":task.BOARDS[board],"status":"FAILED","error":repr(e),
                    "universe_count":0,"valid_target_bars":0,"coverage":0.0,"raw_5m_rows":0,
                    "parsed_5m_rows":0,"timestamp_parse_errors":0,"request_errors":0,"candidate_count":0,
                    "reason_counts":{},"filter_stages":[],"elapsed_seconds":0,"candidates":[],
                    "validation_rows":[],"all_stock_rows":[]}
        report["boards"].append(result)
        print(f"{trade_date}: DONE {board} status={result['status']} coverage={result['coverage']:.2%} candidates={result['candidate_count']}",flush=True)
    report["candidate_total"]=sum(b["candidate_count"] for b in report["boards"])
    report["overall_status"]="PASS" if all(b["status"]=="PASS" for b in report["boards"]) else "PARTIAL_OR_FAILED"
    add_forward_performance(report,histories,trade_date)
    csv_paths=task.save_screening_csvs(report)
    # Keep each date's deliverables isolated and clearly named.
    renamed_paths=[]
    for p in csv_paths:
        renamed=p.with_name(p.stem+"_"+trade_date+p.suffix)
        p.rename(renamed)
        renamed_paths.append(renamed)
    csv_paths=renamed_paths
    report["email_status"]="PENDING"
    task.write_reports(report)
    if os.getenv("ASHARE_DISABLE_NOTIFICATIONS", "").lower() in {"1", "true", "yes"}:
        report["email_status"]="NOT_SENT_SIMULATION"
    elif os.getenv("SEND_EMAIL","true").lower() in ("1","true","yes"):
        try:
            report["email_status"]=task.send_email(report,csv_paths)
        except Exception as e:
            report["email_status"]="ERROR: "+repr(e)
    else:
        report["email_status"]="SKIPPED_BY_CONFIG"
    # Save a complete machine-readable report including per-board diagnostics and email status.
    clean={k:v for k,v in report.items()}
    for b in clean["boards"]:
        b.pop("validation_rows",None)
        b.pop("all_stock_rows",None)
    prior.write_text(json.dumps(clean,ensure_ascii=False,indent=2,default=str),encoding="utf-8")
    print(json.dumps({"date":trade_date,"overall_status":report["overall_status"],"candidate_total":report["candidate_total"],
                      "email_status":report["email_status"],
                      "boards":[{"board":b["board"],"universe":b["universe_count"],"valid":b["valid_target_bars"],
                                 "coverage":b["coverage"],"candidates":b["candidate_count"],"status":b["status"]}
                                for b in report["boards"]],
                      "performance":report["performance"]},ensure_ascii=False),flush=True)
    if os.getenv("SEND_EMAIL","true").lower() in ("1","true","yes") and not report["email_status"].startswith("SMTP_ACCEPTED"):
        raise RuntimeError(f"{trade_date}: email not accepted: {report['email_status']}")

def main():
    histories={}
    for board in task.BOARDS:
        histories[board]=task.load_history(board)
        print(f"Loaded {board} daily history for {len(histories[board])} stocks",flush=True)
    for d in DATES:
        run_date(d,histories)

if __name__=="__main__":
    main()
