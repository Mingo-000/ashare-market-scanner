"""Independent OOS evaluation after all A/B/AB selections are frozen."""
from __future__ import annotations
import json, os, time
from pathlib import Path
from ashare.research.optimization.staged_ab_optimizer import _load_partition, _mask, _metrics

def main():
    started=time.time()
    root=Path(os.environ["ASHARE_PREPARED_DATASET_ROOT"])
    out=Path(os.environ["ASHARE_R001_OUTPUT_ROOT"])
    oos=_load_partition(root,"oos")
    report={"evaluation":"independent_out_of_sample","entry":"signal_day_close","models":{}}
    for model in ("A","B","AB"):
        p=out/f"{model}_selected.json"
        result=json.loads(p.read_text(encoding="utf-8"))
        chosen=result.get("selected")
        if not chosen:
            report["models"][model]={"status":"NO_TRAIN_VIABLE_CANDIDATE"}
            continue
        cfg=chosen["config"]
        report["models"][model]={
            "selected_parameters":cfg,
            "train":chosen["train"],
            "validation":chosen["validation"],
            "oos":_metrics(oos,_mask(oos,cfg)),
        }
    report["elapsed_seconds"]=round(time.time()-started,2)
    target=out/"R001_FINAL_OOS_REPORT.json"
    target.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(report,ensure_ascii=False),flush=True)

if __name__=="__main__": main()
