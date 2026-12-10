"""Shared mobile-first email layout based on the accepted 14:40 template."""
from html import escape
from typing import Any, Mapping, Sequence

def _table_style(compact=False):
    return "width:100%;border-collapse:separate;border-spacing:0;margin:5px 0 12px;font-size:11px;line-height:1.3;border:1px solid #dbe4ee;border-radius:7px;overflow:hidden;" if compact else "width:100%;border-collapse:separate;border-spacing:0;margin:7px 0 14px;font-size:12px;line-height:1.4;border:1px solid #dbe4ee;border-radius:7px;overflow:hidden;"
def _cell_style(header=False,right=False,compact=False,shade=False):
    base=f"padding:{'4px 5px' if compact else '6px 7px'};border-bottom:1px solid #e5ebf2;text-align:{'right' if right else 'left'};white-space:nowrap;vertical-align:top;"
    return base+("background:#294766;color:#fff;font-weight:600;" if header else f"background:{'#f3f7fb' if shade else '#fff'};color:#263445;")
def _v(v): return "—" if v is None or v=="" else escape(str(v))
def render_email_document(*,title:str,trade_date:str,status:str,data_quality:str,overview_rows:Sequence[tuple[str,Any]],sections:Sequence[tuple[str,str]],failures:Sequence[Mapping[str,Any]]=(),footer:str="",subtitle:str="")->str:
    out=["<html><body style='margin:0;padding:12px;font-family:-apple-system,BlinkMacSystemFont,Arial,sans-serif;font-size:14px;line-height:1.5;color:#263445;background:#fff'>",f"<h2 style='font-size:20px;margin:0 0 4px'>{_v(title)}｜{_v(trade_date)}</h2>",f"<p style='margin:0 0 8px;color:#64748b'>总体状态：<b>{_v(status)}</b>　数据质量：<b>{_v(data_quality)}</b></p>"]
    if subtitle: out.append(f"<p style='margin:0 0 10px;color:#526173'>{_v(subtitle)}</p>")
    out += ["<h3 style='font-size:15px;margin:12px 0 5px;color:#294766;border-left:3px solid #4b83b5;padding-left:8px'>运行概况</h3>",f"<table style='{_table_style(True)}'><tbody>"]
    for i,(k,v) in enumerate(overview_rows): out.append(f"<tr><td style='{_cell_style(compact=True,shade=i%2==0)}'><b>{_v(k)}</b></td><td style='{_cell_style(compact=True,shade=i%2==0)}'>{_v(v)}</td></tr>")
    out.append("</tbody></table>")
    for i,(h,content) in enumerate(sections,1): out.append(f"<h3 style='font-size:15px;margin:14px 0 5px;color:#294766;border-left:3px solid #4b83b5;padding-left:8px'>{i}、{_v(h)}</h3>{content}")
    out.append("<h3 style='font-size:15px;margin:14px 0 5px;color:#294766;border-left:3px solid #4b83b5;padding-left:8px'>数据异常</h3>")
    if failures:
        out.append(f"<table style='{_table_style(True)}'><thead><tr><th style='{_cell_style(True,True)}'>异常项目</th><th style='{_cell_style(True,True)}'>状态</th><th style='{_cell_style(True,True)}'>异常详情</th></tr></thead><tbody>")
        for i,x in enumerate(failures):
            shade=i%2==0; detail=x.get("detail",x.get("missing_sources",x.get("missing_files","—")))
            out.append(f"<tr><td style='{_cell_style(compact=True,shade=shade)}'>{_v(x.get('type','未分类'))}</td><td style='{_cell_style(compact=True,shade=shade)}'>{_v(x.get('status','UNKNOWN'))}</td><td style='{_cell_style(compact=True,shade=shade)}'>{_v(detail)}</td></tr>")
        out.append("</tbody></table>")
    else: out.append("<p style='margin:5px 0 12px;padding:8px;background:#f3f7fb;border-radius:6px;color:#526173'>本次未发现数据异常。</p>")
    if footer: out.append(f"<p style='margin:16px 0 0;padding-top:10px;border-top:1px solid #e6eaf0;color:#64748b;font-size:12px'>{footer}</p>")
    out.append("</body></html>")
    return "\n".join(out)
