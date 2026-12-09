"""15:30 report artifact and chart generation; no notification or strategy logic."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from ashare.reporting.files import write_csv_rows
from ashare.reporting.charts import draw_candlesticks_and_volume
from ashare.reporting.templates.daily_close import render_email, render_markdown
from ashare.reporting.lifecycle import save_email_draft


def make_chart(rec, history, out_dir):
    d=history.tail(60).copy()
    fig,(ax,vax)=plt.subplots(2,1,figsize=(10,5.8),sharex=True,gridspec_kw={"height_ratios":[3,1]})
    xs=draw_candlesticks_and_volume(
        ax,vax,d.itertuples(index=False),
        up_color="#d00",down_color="#159447",
        candle_width=0.56,volume_width=0.6,
        wick_linewidth=0.9,body_linewidth=0.9,volume_linewidth=0.8,
    )
    ax.plot(xs,d.close.rolling(5).mean(),label="MA5",linewidth=1)
    ax.set_title(f'{rec["code"]} {rec["name"]}｜{" / ".join(rec["types"])}｜{rec["signal_date"]}')
    ax.legend(loc="upper left"); ax.grid(alpha=.18); vax.grid(axis="y",alpha=.18)
    vax.set_xticks(xs[::max(1,len(xs)//10)])
    vax.set_xticklabels([x.strftime("%m-%d") for x in d.date.iloc[::max(1,len(xs)//10)]])
    fig.tight_layout()
    path=out_dir/f'close_{rec["board"]}_{rec["code"]}.png'
    fig.savefig(path,dpi=130); plt.close(fig)
    return path

def save_csv(path,rows):
    write_csv_rows(
        path, rows, exclude_nested=True, list_delimiter="/",
        empty_fields=["message"],
    )

def build_email_draft(date, candidates, boards, all_rows, candidate_csv, all_csv,
                      board_names, main_boards, out_dir, market_context=None):
    draft = render_email(date, candidates, boards, board_names, main_boards, Path(out_dir),
        candidate_csv, all_csv, market_context=market_context,
        chart_builder=lambda rec, history: make_chart(rec, history, out_dir))
    failed_csv = Path(out_dir) / "failed_codes.csv"
    if failed_csv.is_file() and failed_csv.stat().st_size > 0:
        draft.setdefault("attachments", []).append((failed_csv.name, failed_csv.read_bytes(), "csv"))
    return save_email_draft(draft, out_dir)

def write_report_markdown(report, out_dir):
    path = Path(out_dir) / "report.md"
    path.write_text(render_markdown(report), encoding="utf-8")
    return path
