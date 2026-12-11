#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""每批生成一份 Excel 报告（六张表），只用标准库，不需要安装任何东西。

用法：
  python3 report.py --campaign UK-宠物批发 [--batch 3]        某个活动的某一批（默认当前批）
  python3 report.py --since 2026-11-01                       某天之后入库的全部公司
  python3 report.py --since 2026-11-01 --html                同时生成可在浏览器打开的 HTML 行动视图
  python3 report.py --today                                  生成今日队列视图（读 trade-data 真实行动状态）
  python3 report.py --demo                                   用内置样例数据出示例行动视图（不读真实库，供预览/截图）
输出到数据目录 reports/ 下（--demo 输出到当前目录的行动视图-示例.html）。
--today 生成今日队列：复用 db.today_queue() 的九大分区+漏斗+额度+交易提醒，打开就知道今天做什么，与 db.py today 数据一致。
--html 生成客户行动视图：按客户聚合成卡片，可发送优先、支持搜索筛选，点开看档案和开发信。
--demo 无数据时预览用。Excel 六张表与所有视图都基于同一批库数据。

Excel 六张表：1 客户汇总  2 评分明细  3 客户档案  4 开发信  5 待核实与排除  6 工具与额度
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

sys.path.insert(0, str(Path(__file__).resolve().parent))
import db  # noqa: E402

BAD = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")

# HTML 行动视图：样式与交互（纯字符串，零依赖）
PANEL_CSS = r"""
:root{--bg:#f3f4f6;--card:#fff;--ink:#111827;--muted:#6b7280;--line:#e5e7eb;--accent:#2563eb;--accent-soft:#eff6ff;--green:#059669;--green-soft:#ecfdf5;--amber:#d97706;--amber-soft:#fffbeb;--red:#dc2626;--red-soft:#fef2f2;--gray-soft:#f9fafb}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.6 -apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft YaHei",Segoe UI,Roboto,sans-serif}
.head{position:sticky;top:0;z-index:5;background:#fff;border-bottom:1px solid var(--line);box-shadow:0 1px 3px rgba(0,0,0,.04)}
.inner{max-width:1100px;margin:0 auto;padding:18px 24px 12px}
h1{margin:0 0 4px;font-size:20px}
.hint{color:var(--muted);font-size:13px;margin:0 0 14px}
.stats{display:flex;flex-wrap:wrap;gap:10px}
.stat{background:var(--gray-soft);border:1px solid var(--line);border-radius:10px;padding:8px 14px;display:flex;align-items:baseline;gap:8px}
.stat .v{font-size:18px;font-weight:700;color:var(--accent)}
.stat .k{font-size:12px;color:var(--muted)}
.tools{display:flex;gap:10px;flex-wrap:wrap;padding-top:12px;margin-top:12px;border-top:1px solid var(--line)}
input[type=search]{border:1px solid var(--line);border-radius:8px;padding:7px 12px;font-size:13px;width:260px;outline:none}
input[type=search]:focus{border-color:var(--accent)}
.filter{border:1px solid var(--line);background:#fff;border-radius:8px;padding:6px 14px;font-size:13px;cursor:pointer;color:var(--muted)}
.filter.on{background:var(--accent);border-color:var(--accent);color:#fff}
main{max-width:1100px;margin:0 auto;padding:18px 24px 20px}
.lead{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px 18px;margin-bottom:12px;box-shadow:0 1px 2px rgba(0,0,0,.03)}
.lead-top{display:flex;justify-content:space-between;gap:12px;align-items:flex-start;flex-wrap:wrap}
.lead-name{font-size:16px;font-weight:650}
.lead-name a{color:var(--ink);text-decoration:none}
.lead-name a:hover{color:var(--accent)}
.chips{display:flex;gap:6px;flex-wrap:wrap}
.chip{font-size:12px;background:var(--gray-soft);border:1px solid var(--line);border-radius:999px;padding:2px 9px;color:var(--muted)}
.grade{font-size:12px;font-weight:700;border-radius:6px;padding:2px 8px;background:var(--gray-soft);color:var(--muted)}
.g-A{background:var(--green-soft);color:var(--green)}
.g-B{background:var(--accent-soft);color:var(--accent)}
.g-C{background:var(--amber-soft);color:var(--amber)}
.action{margin:12px 0;background:var(--accent-soft);border-left:3px solid var(--accent);border-radius:0 8px 8px 0;padding:9px 12px}
.stage{display:inline-block;font-size:11px;color:var(--accent);font-weight:600;margin-right:8px}
.action-text{color:#1e3a8a}
.contact{display:flex;gap:10px;align-items:center;flex-wrap:wrap;font-size:13px}
.contact .who{font-weight:600}
.contact .role{font-weight:400;color:var(--muted);font-size:12px}
.contact .mail a{color:var(--accent);text-decoration:none}
.copy{border:1px solid var(--line);background:#fff;border-radius:6px;padding:1px 8px;font-size:11px;cursor:pointer;color:var(--muted);margin-left:4px}
.conflict{margin-top:8px;font-size:12px;color:var(--red);background:var(--red-soft);border-radius:6px;padding:5px 9px}
details.detail{margin-top:12px;border-top:1px dashed var(--line);padding-top:8px}
details.detail summary{cursor:pointer;color:var(--muted);font-size:12px;list-style:none}
details.detail summary::-webkit-details-marker{display:none}
details.detail summary::before{content:"▸ ";}
details.detail[open] summary::before{content:"▾ ";}
.dl{display:grid;grid-template-columns:96px 1fr;gap:4px 10px;font-size:12.5px;margin:10px 0 0}
.dl dt{color:var(--muted)}
.dl dd{margin:0;white-space:pre-wrap;word-break:break-word}
.mail-preview{background:var(--gray-soft);border-radius:8px;padding:8px 10px;margin-top:8px;font-size:12.5px;white-space:pre-wrap;word-break:break-word}
.mail-preview .subj{font-weight:600;margin-bottom:4px}
.empty{padding:40px;text-align:center;color:var(--muted)}
.foot{max-width:1100px;margin:0 auto;padding:0 24px 60px}
.sec{background:#fff;border:1px solid var(--line);border-radius:12px;padding:14px 18px;margin-top:14px}
.sec summary{cursor:pointer;font-weight:600;font-size:14px}
.mini{width:100%;border-collapse:collapse;font-size:12.5px;margin-top:10px}
.mini th,.mini td{border-bottom:1px solid var(--line);padding:6px 8px;text-align:left;word-break:break-word;vertical-align:top}
.mini th{color:var(--muted);font-weight:600}
"""

PANEL_JS = r"""
var _f='all';
function setFilter(f,btn){_f=f;document.querySelectorAll('.filter').forEach(function(b){b.classList.remove('on')});btn.classList.add('on');apply();}
function apply(){
  var q=(document.getElementById('q').value||'').trim().toLowerCase(),visible=0;
  document.querySelectorAll('.lead').forEach(function(el){
    var okq=!q||el.getAttribute('data-search').indexOf(q)>=0;
    var okf=_f==='all'||(_f==='sendable'&&el.getAttribute('data-sendable')==='1');
    var show=okq&&okf;el.style.display=show?'':'none';if(show)visible++;
  });
  document.getElementById('empty').style.display=visible?'none':'block';
}
function copyMail(btn){
  var ta=document.createElement('textarea');ta.value=btn.getAttribute('data-v')||'';
  document.body.appendChild(ta);ta.select();
  try{document.execCommand('copy');var o=btn.textContent;btn.textContent='已复制';setTimeout(function(){btn.textContent=o},1200);}catch(e){}
  document.body.removeChild(ta);
}
"""

TODAY_CSS = r"""
.funnel{display:flex;flex-wrap:wrap;gap:0;align-items:stretch;margin:14px 0}
.fstep{background:var(--accent-soft);border:1px solid #dbeafe;padding:10px 16px;display:flex;flex-direction:column;min-width:96px}
.fstep:first-child{border-radius:10px 0 0 10px}.fstep:last-child{border-radius:0 10px 10px 0}
.fstep .n{font-size:20px;font-weight:700;color:var(--accent)}.fstep .l{font-size:11px;color:var(--muted)}
.farrow{display:flex;align-items:center;padding:0 6px;color:#9ca3af;font-size:18px}
.alert{background:var(--amber-soft);border:1px solid #fde68a;border-radius:8px;padding:9px 13px;margin:8px 0;font-size:13px;color:#92400e}
.alert.red{background:var(--red-soft);border-color:#fecaca;color:var(--red)}
.alert.info{background:var(--accent-soft);border-color:#dbeafe;color:#1e3a8a}
.budget{background:#fff;border:1px solid var(--line);border-radius:10px;padding:10px 14px;margin:12px 0;font-size:13px;color:var(--muted)}
.budget b{color:var(--ink)}
.sec2{margin:0 0 16px}
.sec2>h2{font-size:15px;margin:0 0 8px;display:flex;align-items:center;gap:8px}
.sec2>h2 .cnt{font-size:12px;font-weight:600;color:#fff;background:var(--accent);border-radius:999px;padding:1px 9px}
.sec2>h2 .cnt.zero{background:#cbd5e1}
.row{background:#fff;border:1px solid var(--line);border-radius:10px;padding:12px 14px;margin-bottom:8px}
.row .rt{font-weight:650;font-size:14px}
.row .rt a{color:var(--ink);text-decoration:none}.row .rt a:hover{color:var(--accent)}
.row .rsug{color:#1e3a8a;font-size:13px;margin-top:6px;background:var(--accent-soft);border-radius:6px;padding:6px 9px}
.row .rmeta{display:flex;gap:6px;flex-wrap:wrap;margin-top:7px}
.row .rmeta .chip{font-size:11px}
.tag{font-size:11px;border-radius:5px;padding:2px 7px;font-weight:600}
.tag.due{background:var(--red-soft);color:var(--red)}
.tag.signal{background:var(--amber-soft);color:var(--amber)}
.tag.reply{background:var(--green-soft);color:var(--green)}
.due-date{font-size:12px;color:var(--red);font-weight:600}
.nav-toc{display:flex;gap:8px;flex-wrap:wrap;margin:14px 0 4px}
.nav-toc a{font-size:12px;text-decoration:none;color:var(--accent);background:var(--accent-soft);border-radius:999px;padding:4px 11px}
"""


def cell_xml(ref, v, style):
    if v is None or v == "":
        return f'<c r="{ref}" s="{style}"/>'
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return f'<c r="{ref}" s="{style}"><v>{v}</v></c>'
    t = escape(BAD.sub("", str(v)))[:32000]
    return f'<c r="{ref}" t="inlineStr" s="{style}"><is><t xml:space="preserve">{t}</t></is></c>'


def col_name(i):
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def sheet_xml(headers, data, widths):
    cols = "".join(f'<col min="{i+1}" max="{i+1}" width="{w}" customWidth="1"/>' for i, w in enumerate(widths))
    out = [f'<row r="1">' + "".join(cell_xml(f"{col_name(i)}1", h, 1) for i, h in enumerate(headers)) + "</row>"]
    for r, row in enumerate(data, start=2):
        out.append(f'<row r="{r}">' + "".join(cell_xml(f"{col_name(i)}{r}", v, 2) for i, v in enumerate(row)) + "</row>")
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>'
            f'<cols>{cols}</cols><sheetData>{"".join(out)}</sheetData></worksheet>')


def write_xlsx(path: Path, sheets):
    ct = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">',
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>',
          '<Default Extension="xml" ContentType="application/xml"/>',
          '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>',
          '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>']
    wb = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
          'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>']
    rels = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">']
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for i, (name, headers, data, widths) in enumerate(sheets, start=1):
            z.writestr(f"xl/worksheets/sheet{i}.xml", sheet_xml(headers, data, widths))
            ct.append(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>')
            safe = re.sub(r"[\[\]:*?/\\]", " ", name)[:31]
            wb.append(f'<sheet name="{escape(safe)}" sheetId="{i}" r:id="rId{i}"/>')
            rels.append(f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i}.xml"/>')
        n = len(sheets) + 1
        rels.append(f'<Relationship Id="rId{n}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>')
        z.writestr("[Content_Types].xml", "".join(ct) + "</Types>")
        z.writestr("_rels/.rels", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        z.writestr("xl/workbook.xml", "".join(wb) + "</sheets></workbook>")
        z.writestr("xl/_rels/workbook.xml.rels", "".join(rels) + "</Relationships>")
        z.writestr("xl/styles.xml", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                   '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
                   '<fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>'
                   '<fill><patternFill patternType="solid"><fgColor rgb="FFEFEFEF"/></patternFill></fill></fills>'
                   '<borders count="1"><border/></borders><cellStyleXfs count="1"><xf/></cellStyleXfs>'
                   '<cellXfs count="3"><xf xfId="0"/><xf xfId="0" fontId="1" fillId="2" applyFont="1" applyFill="1"><alignment wrapText="1" vertical="top"/></xf>'
                   '<xf xfId="0" applyAlignment="1"><alignment wrapText="1" vertical="top"/></xf></cellXfs>'
                   '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>')


def write_html(path: Path, sheets, label: str, overview: dict):
    """行动视图：按客户聚合成卡片，打开就知道联系谁。自包含、零外部依赖、双击即开。"""
    def t(v):
        return escape(BAD.sub("", str(v))) if v is not None and v != "" else ""

    # sheets: 0客户汇总 1评分明细 2客户档案 3开发信 4待核实/排除 5工具与额度
    hdr0, rows0 = sheets[0][1], sheets[0][2]
    idx = {h: i for i, h in enumerate(hdr0)}

    def col(row, key):
        i = idx.get(key)
        return row[i] if i is not None and i < len(row) else ""

    def indexed(sheet_i):
        h, rows = sheets[sheet_i][1], sheets[sheet_i][2]
        j = {name: i for i, name in enumerate(h)}
        return h, rows, j

    h2, r2, j2 = indexed(1)  # 评分明细
    h3, r3, j3 = indexed(2)  # 客户档案
    h4, r4, j4 = indexed(3)  # 开发信

    def find(rows, jmap, header, name):
        i = jmap.get(header)
        return rows[jmap[name]] if i is not None and name in jmap else None

    def by_company(rows, jmap):
        """开发信按公司名分组（一家可能多封）。"""
        i = jmap.get("公司")
        out = {}
        if i is None:
            return out
        for row in rows:
            out.setdefault(row[i], []).append(row)
        return out

    letters = by_company(r4, j4)

    # 优先级排序：可发送在前，其次触达优先分高的在前
    def sendable(row):
        return col(row, "能否发送") == "可用"

    def reach(row):
        v = col(row, "触达优先分")
        try:
            return float(v)
        except (TypeError, ValueError):
            return -1.0

    ordered = sorted(rows0, key=lambda r: (not sendable(r), -reach(r)))

    cards = []
    for row in ordered:
        name = col(row, "公司")
        website = col(row, "官网")
        country = col(row, "国家")
        ctype = col(row, "类型")
        grade = col(row, "等级")
        fit = col(row, "匹配分")
        stage = col(row, "状态")
        cname = col(row, "联系人")
        title = col(row, "职位")
        email = col(row, "邮箱")
        verify = col(row, "验证结果")
        nextstep = col(row, "下一步")
        conflict = col(row, "渠道冲突")
        can = sendable(row)

        # 可展开详情：档案要点 + 开发信
        detail = []
        prof = find(r3, j3, "公司", name)
        if prof:
            keymap = {"摘要": "摘要", "现在从哪进货": "现在从哪进货", "痛点": "痛点",
                      "与我们的匹配": "与我们的匹配", "切入角度": "切入角度", "待确认的问题": "待确认的问题"}
            kv = []
            for label, key in keymap.items():
                i = j3.get(key)
                val = prof[i] if i is not None and i < len(prof) else None
                if val not in (None, ""):
                    kv.append(f"<dt>{t(label)}</dt><dd>{t(val)}</dd>")
            if kv:
                detail.append(f'<dl class="dl">{"".join(kv)}</dl>')
        for letter in letters.get(name, []):
            subj_i = j4.get("主题")
            body_i = j4.get("正文")
            subj = letter[subj_i] if subj_i is not None and subj_i < len(letter) else ""
            body = letter[body_i] if body_i is not None and body_i < len(letter) else ""
            detail.append(f'<div class="mail-preview"><div class="subj">主题：{t(subj) or "（无）"}</div>{t(body)}</div>')
        detail_html = (f'<details class="detail"><summary>展开档案与开发信</summary>{"".join(detail)}</details>'
                       if detail else "")

        chips = []
        if country:
            chips.append(f'<span class="chip">{t(country)}</span>')
        if ctype:
            chips.append(f'<span class="chip">{t(ctype)}</span>')
        if fit not in (None, ""):
            chips.append(f'<span class="chip">匹配 {t(fit)}</span>')
        chips_html = f'<div class="chips">{"".join(chips)}</div>' if chips else ""

        who = t(cname) or "未找到联系人"
        if title:
            who += f' <span class="role">· {t(title)}</span>'
        if email:
            mail = f'<a href="mailto:{t(email)}">{t(email)}</a><button class="copy" data-v="{t(email)}" onclick="copyMail(this)">复制</button>'
        else:
            mail = '<span class="role">无可用邮箱</span>'
        conflict_html = f'<div class="conflict">渠道冲突：{t(conflict)}</div>' if conflict else ""
        search_blob = t(" ".join(str(x or "") for x in (name, cname, email, country, ctype, nextstep))).lower()

        cards.append(f'''<article class="lead" data-sendable="{'1' if can else '0'}" data-search="{search_blob}">
<div class="lead-top"><div class="lead-name"><a href="{t(website)}" target="_blank" rel="noopener">{t(name)}</a> <span class="grade g-{t(grade)}">{t(grade)}</span></div>{chips_html}</div>
<div class="action"><span class="stage">{t(stage) or '待处理'}</span>{t(nextstep) or '待定下一步'}</div>
<div class="contact"><span class="who">{who}</span><span class="mail">{mail}</span><span class="chip">{t(verify) or '未验证'}</span></div>
{conflict_html}{detail_html}</article>''')

    cards_html = "".join(cards) if cards else '<div class="empty">这个范围里没有客户</div>'
    stats_html = "".join(f'<div class="stat"><span class="v">{t(v)}</span><span class="k">{t(k)}</span></div>'
                         for k, v in overview.items())

    # 折叠区：待核实/排除、工具与额度（用通用表格渲染）
    def plain_table(sheet_i):
        h, rows = sheets[sheet_i][1], sheets[sheet_i][2]
        head = "<tr>" + "".join(f"<th>{t(x)}</th>" for x in h) + "</tr>"
        body = "".join("<tr>" + "".join(f"<td>{t(v)}</td>" for v in row) + "</tr>" for row in rows)
        return head, body or f'<tr><td colspan="{len(h)}">无</td></tr>'

    h5, b5 = plain_table(4)
    h6, b6 = plain_table(5)
    html = f'''<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{t(label)} · 行动视图</title>
<style>{PANEL_CSS}</style></head><body>
<div class="head"><div class="inner">
<h1>{t(label)} · 行动视图</h1>
<p class="hint">按优先级从上到下联系，绿色「可发送」的可以直接发信。点卡片展开档案与开发信。</p>
<div class="stats">{stats_html}</div>
<div class="tools"><input type="search" id="q" placeholder="搜索公司 / 联系人 / 邮箱 / 国家" oninput="apply()">
<button class="filter on" onclick="setFilter('all',this)">全部</button>
<button class="filter" onclick="setFilter('sendable',this)">只看可发送</button></div>
</div></div>
<main>{cards_html}<div class="empty" id="empty" style="display:none">没有匹配的客户</div></main>
<div class="foot">
<details class="sec"><summary>待核实与排除（{len(sheets[4][2])}）</summary><table class="mini">{h5}{b5}</table></details>
<details class="sec"><summary>工具与额度</summary><table class="mini">{h6}{b6}</table></details>
</div>
<script>{PANEL_JS}</script></body></html>'''
    path.write_text(html, encoding="utf-8")


def write_today_html(path: Path, d: dict, label: str = ""):
    """把 db.today_queue() 的结果渲染成'今日队列'行动视图。自包含、零依赖。"""
    def t(v):
        return escape(BAD.sub("", str(v))) if v is not None and v != "" else ""

    f = d.get("funnel") or {}
    funnel_steps = [("目标客户", "targets"), ("有邮箱", "with_email"), ("已联系", "contacted"),
                    ("已回复", "replied"), ("成交", "won")]
    steps = []
    for i, (lbl, key) in enumerate(funnel_steps):
        steps.append(f'<div class="fstep"><span class="n">{t(f.get(key, 0))}</span><span class="l">{lbl}</span></div>')
        if i < len(funnel_steps) - 1:
            steps.append('<div class="farrow">›</div>')
    funnel_html = '<div class="funnel">' + "".join(steps) + "</div>"

    budget = d.get("budget") or {}
    budget_html = ('<div class="budget">今日发信额度：上限 <b>' + t(budget.get("limit", "—")) +
                   '</b> 封｜今天已发 <b>' + t(budget.get("sent_today", 0)) +
                   '</b>｜到期跟进 <b>' + t(budget.get("due_followups", 0)) +
                   '</b>｜待发草稿 <b>' + t(budget.get("drafts_waiting", 0)) +
                   '</b>｜还能写新首封 <b>' + t(budget.get("new_first_slots", 0)) + "</b></div>")

    alerts = []
    for x in d.get("trade_alerts") or []:
        alerts.append(f'<div class="alert red">{t(x)}</div>')
    for x in d.get("claims_alert") or []:
        alerts.append(f'<div class="alert">{t(x)}</div>')
    for x in d.get("quota_low") or []:
        alerts.append(f'<div class="alert">额度偏低：{t(x)}</div>')
    if d.get("warning"):
        alerts.append(f'<div class="alert">{t(d["warning"])}</div>')
    if budget.get("note"):
        alerts.append(f'<div class="alert info">{t(budget["note"])}</div>')
    alerts_html = "".join(alerts)

    # 九大分区
    titles = [("signals", "监控新信号", "signal"), ("replies", "新回复 · 24 小时内处理", "reply"),
              ("due", "今天到期的跟进", "due"), ("stale", "停留太久的客户", ""),
              ("drafts", "待核对和发送的草稿", ""), ("to_write", "可以写首封", ""),
              ("to_research", "待调研", ""), ("need_contacts", "待找联系人", ""), ("unjudged", "导入后待判断", "")]
    sections = d.get("sections") or {}
    toc, blocks = [], []
    for key, title, tagcls in titles:
        items = sections.get(key) or []
        toc.append(f'<a href="#{key}">{t(title)} {len(items)}</a>')
        rows_html = []
        for r in items:
            name = t(r.get("name") or r.get("title") or r.get("subject") or r.get("domain") or "（无标题）")
            domain = t(r.get("domain") or "")
            suggest = t(r.get("suggest") or r.get("detail") or "")
            due_date = t(r.get("next_action_date") or "")
            grade = t(r.get("grade") or "")
            tags = []
            if tagcls:
                tags.append(f'<span class="tag {tagcls}">{t({"signal":"新信号","reply":"新回复","due":"到期"}.get(tagcls, tagcls))}</span>')
            if grade:
                tags.append(f'<span class="chip">{grade}</span>')
            if due_date:
                tags.append(f'<span class="due-date">跟进 {due_date}</span>')
            tags_html = f'<div class="rmeta">{"".join(tags)}</div>' if tags else ""
            suggest_html = f'<div class="rsug">{suggest}</div>' if suggest else ""
            link = (f'<a href="https://{domain}" target="_blank" rel="noopener">{name}</a>'
                    if domain and domain.startswith(("http", "www")) else name)
            if domain and not domain.startswith("http"):
                link = f'<a href="https://{domain}" target="_blank" rel="noopener">{name}</a>'
            rows_html.append(f'<div class="row"><div class="rt">{link}</div>{suggest_html}{tags_html}</div>')
        cnt_cls = "" if items else " zero"
        body = "".join(rows_html) if rows_html else '<div class="row" style="color:var(--muted)">暂无</div>'
        blocks.append(f'<section class="sec2" id="{key}"><h2>{t(title)} <span class="cnt{cnt_cls}">{len(items)}</span></h2>{body}</section>')

    toc_html = '<div class="nav-toc">' + "".join(toc) + "</div>"
    html = f'''<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{t(d.get("date", ""))} · 今日队列</title>
<style>{PANEL_CSS}{TODAY_CSS}</style></head><body>
<div class="head"><div class="inner">
<h1>今日队列 · {t(d.get("date", ""))}</h1>
<p class="hint">按"今天该做什么"从上到下处理。这是你 trade-data 里真实的行动状态，不是静态客户列表。</p>
{funnel_html}{budget_html}{alerts_html}{toc_html}
</div></div>
<main>{"".join(blocks)}</main>
</body></html>'''
    path.write_text(html, encoding="utf-8")


def demo_payload():
    """内置样例数据，用于 --demo 预览行动视图。不读写任何真实客户库。"""
    s1_h = ["公司", "官网", "国家", "类型", "等级", "匹配分", "触达优先分", "状态", "联系人", "职位",
            "角色匹配", "邮箱", "邮箱来源", "验证结果", "能否发送", "下一步", "渠道冲突"]
    s1 = [
        ["Pet World UK Ltd", "https://petworlduk.com", "UK", "批发商", "A", 88, 88, "新客户",
         "Sarah Mitchell", "Purchasing Manager", "决策人", "sarah@petworlduk.com", "公开页面", "已验证", "可用",
         "发首封开发信", ""],
        ["Dog Supplies Deutschland GmbH", "https://dogsuppliesde.com", "DE", "进口商", "B", 76, 76, "新客户",
         "Thomas Weber", "Head of Sourcing", "决策人", "thomas@dogsuppliesde.com", "工具查询", "未验证", "可用",
         "发首封开发信", ""],
        ["Equestrian France SARL", "https://equestrianfr.com", "FR", "零售连锁", "C", 54, 54, "待核实",
         "", "", "", "", "", "未验证", "不可用", "核实品类与定位", ""],
    ]
    s2_h = ["公司", "判断", "判断理由", "产品匹配", "能力匹配", "可联系性", "触发信号", "匹配分", "触达优先分",
            "等级", "加分理由", "证据网址", "来自哪个 Pass"]
    s3_h = ["公司", "深度", "摘要", "现在从哪进货", "痛点", "与我们的匹配", "切入角度", "待确认的问题",
            "已证实（带来源）", "推断（带依据）"]
    s3 = [
        ["Pet World UK Ltd", "deep", "英国领先宠物用品批发商，覆盖 2000+ 零售点", "本地批发商",
         "现有供应商交期长、旺季缺货", "汽车香片与马鞍垫品类互补，可补其空白线", "旺季备货前切入",
         "是否接受贴牌？最小起订量多少？", "", ""],
    ]
    s4_h = ["公司", "收件邮箱", "类型", "主题", "正文", "切入角度", "证据", "发送前检查", "状态", "发出时间"]
    s4 = [
        ["Pet World UK Ltd", "sarah@petworlduk.com", "首封", "Saddle pads & car air fresheners for Pet World",
         "Hi Sarah,\n\nWe manufacture pet car accessories and horse saddle pads, and would love to supply Pet World.\n\nBest regards",
         "产品线匹配", "官网产品页", "已通过", "草稿", ""],
    ]
    s5_h = ["公司", "官网", "类别", "原因", "证据网址"]
    s5 = [
        ["Equestrian France SARL", "https://equestrianfr.com", "待核实", "品类与定位需进一步确认，暂无法判断是否匹配",
         "https://equestrianfr.com"],
    ]
    s6_h = ["工具", "用途", "调用次数", "命中", "用掉的额度 / 说明"]
    s6 = [
        ["Hunter.io", "找邮箱", 12, 8, "示例数据"],
        ["Google Maps", "找客户", 5, 3, "示例数据"],
    ]
    sheets = [
        ("1-客户汇总", s1_h, s1, []),
        ("2-评分明细", s2_h, [], []),
        ("3-客户档案", s3_h, s3, []),
        ("4-开发信", s4_h, s4, []),
        ("5-待核实与排除", s5_h, s5, []),
        ("6-工具与额度", s6_h, s6, []),
    ]
    overview = {"公司总数": 3, "可联系": 2, "有邮箱": 2, "开发信": 1, "排除/待核实": 1}
    return sheets, overview


def main():
    ap = argparse.ArgumentParser(description="每批生成 Excel 报告")
    ap.add_argument("--campaign")
    ap.add_argument("--batch", type=int)
    ap.add_argument("--since")
    ap.add_argument("--out")
    ap.add_argument("--html", action="store_true", help="同时生成可在浏览器打开的 HTML 面板")
    ap.add_argument("--demo", action="store_true", help="用内置样例数据生成示例行动视图（不读真实客户库，供预览/截图）")
    ap.add_argument("--today", action="store_true", help="生成今日队列行动视图（读取 trade-data 的真实行动状态）")
    ap.add_argument("--limit", type=int, default=20, help="今日队列每节最多显示几条（默认 20）")
    a = ap.parse_args()

    if a.today:
        c = db.connect()
        d = db.today_queue(c, None, a.limit)
        path = Path(a.out).expanduser() if a.out else db.data_dir() / "reports" / f"今日队列-{d['date']}.html"
        path.parent.mkdir(parents=True, exist_ok=True)
        write_today_html(path, d)
        db.out({"ok": True, "today": True, "html": str(path),
                "sections": {k: len(v) for k, v in (d.get("sections") or {}).items()}})
        return

    if a.demo:
        sheets, overview = demo_payload()
        path = Path(a.out).expanduser() if a.out else Path.cwd() / "行动视图-示例.html"
        if path.suffix != ".html":
            path = path.with_suffix(".html")
        write_html(path, sheets, "示例数据 · 行动视图", overview)
        db.out({"ok": True, "demo": True, "html": str(path)})
        return

    c = db.connect()
    where, vals, label = ["co.relation='prospect'"], [], ""
    if a.campaign:
        camp = db.get_campaign(c, a.campaign)
        batch = a.batch if a.batch is not None else camp["current_batch"]
        where += ["co.campaign_id=?", "co.batch=?"]
        vals += [camp["id"], batch]
        label = f"{a.campaign}-第{batch}批"
    if a.since:
        where.append("co.created_at>=?")
        vals.append(a.since)
        label = label or f"{a.since}起"
    if not (a.campaign or a.since):
        db.die("需要 --campaign（可加 --batch）或 --since")
    comps = db.rows(c.execute(f"SELECT co.* FROM companies co WHERE {' AND '.join(where)} ORDER BY COALESCE(co.score,-1) DESC", vals))
    ids = [x["id"] for x in comps]
    if not ids:
        db.die("这个范围里没有公司", scope=label)
    q = ",".join("?" * len(ids))
    contacts = {}
    for ct in db.rows(c.execute(f"SELECT * FROM contacts WHERE company_id IN ({q}) ORDER BY id", ids)):
        contacts.setdefault(ct["company_id"], []).append(ct)
    research = {r["company_id"]: r for r in db.rows(c.execute(f"SELECT * FROM research WHERE company_id IN ({q})", ids))}
    facts = {}
    for f in db.rows(c.execute(f"SELECT * FROM facts WHERE company_id IN ({q}) ORDER BY id", ids)):
        facts.setdefault(f["company_id"], []).append(f)
    letters = db.rows(c.execute(f"SELECT o.*, ct.email FROM outreach o LEFT JOIN contacts ct ON ct.id=o.contact_id "
                                f"WHERE o.company_id IN ({q}) ORDER BY o.id", ids))
    byid = {x["id"]: x for x in comps}

    def best_contact(cid):
        cs = contacts.get(cid, [])
        rank = {"decision": 0, "influencer": 1, "referral": 2, "generic": 3, None: 4}
        cs = sorted(cs, key=lambda ct: (not db.email_usable(ct), rank.get(ct.get("role_fit"), 4)))
        return cs[0] if cs else {}

    s1 = []
    for co in comps:
        if co["verdict"] == "no":
            continue
        ct = best_contact(co["id"])
        s1.append([co["name"], co["website"], co["country"], co["company_type"], co["grade"], co.get("fit_score"), co["score"],
                   db.STAGES.get(co["stage"], ("",))[0], ct.get("name"), ct.get("title"), db.ROLE_FIT.get(ct.get("role_fit"), ""),
                   ct.get("email"), db.SOURCE_TYPES.get(ct.get("email_source_type"), ""), db.EMAIL_STATUS.get(ct.get("email_status"), ""),
                   "可用" if ct and db.email_usable(ct) else "不可用", co["next_action"] or db.STAGES.get(co["stage"], ("", ""))[1],
                   co["conflict_note"]])
    s2 = []
    for co in comps:
        dtl = json.loads(co["score_detail"]) if co["score_detail"] else {}
        s2.append([co["name"], co["verdict"], co["verdict_reason"], dtl.get("product_fit"), dtl.get("capability_fit"),
                   dtl.get("contactability"), dtl.get("trigger_signal"), co.get("fit_score"), co["score"], co["grade"], co["score_reasons"],
                   co["evidence_url"], co["found_by_pass"]])
    s3 = []
    for co in comps:
        if co["verdict"] == "no":
            continue
        r = research.get(co["id"], {})
        fs = facts.get(co["id"], [])
        s3.append([co["name"], r.get("depth"), r.get("summary"), r.get("current_supply"), r.get("pain_points"), r.get("match"),
                   r.get("angles"), r.get("questions"),
                   "\n".join(f"[{f['id']}] {f['field']}：{f['value']}（{f['source_url']}）" for f in fs if f["kind"] == "fact"),
                   "\n".join(f"[{f['id']}] {f['field']}：{f['value']}（依据：{f['basis'] or f['source_url']}）" for f in fs if f["kind"] == "inference")])
    s4 = [[byid[o["company_id"]]["name"], o["email"], o["kind"], o["subject"], o["body"], o["angle"], o["evidence"],
           {"pass": "已通过", "fail": "未通过", "pending": "未检查"}.get(o["check_status"], o["check_status"]), o["status"], o["sent_at"]]
          for o in letters]
    s5 = []
    for co in comps:
        if co["verdict"] in ("no", "maybe"):
            s5.append([co["name"], co["website"], "排除" if co["verdict"] == "no" else "待核实", co["verdict_reason"], co["evidence_url"]])
        elif not any(db.email_usable(ct) for ct in contacts.get(co["id"], [])):
            s5.append([co["name"], co["website"], "缺可用邮箱", "试过的来源见工具记录；可改用电话、WhatsApp、联系表单", ""])
        if co["conflict_note"]:
            s5.append([co["name"], co["website"], "渠道冲突", co["conflict_note"], ""])
    since = min(x["created_at"] for x in comps)
    s6 = [[r["provider"], r["kind"], r["calls"], r["hits"], r["credits"]] for r in db.rows(c.execute(
        "SELECT provider, kind, COUNT(*) calls, SUM(outcome='hit') hits, ROUND(SUM(credits),2) credits FROM attempts "
        "WHERE ts>=? GROUP BY provider, kind ORDER BY provider", (since,)))]
    s6 += [[f"额度：{qr['provider']}", "本期", None, None, f"已用 {qr['used']} / {qr['monthly_limit']}，剩 {qr['remaining']}"]
           for qr in db.quota_rows(c)]
    sheets = [
        ("1-客户汇总", ["公司", "官网", "国家", "类型", "等级", "匹配分", "触达优先分", "状态", "联系人", "职位", "角色匹配", "邮箱", "邮箱来源",
                    "验证结果", "能否发送", "下一步", "渠道冲突"], s1, [22, 28, 8, 14, 6, 7, 9, 10, 16, 18, 10, 28, 12, 18, 8, 30, 24]),
        ("2-评分明细", ["公司", "判断", "判断理由", "产品匹配", "能力匹配", "可联系性", "触发信号", "匹配分", "触达优先分", "等级", "加分理由",
                    "证据网址", "来自哪个 Pass"], s2, [22, 6, 36, 8, 8, 8, 8, 7, 9, 6, 36, 30, 10]),
        ("3-客户档案", ["公司", "深度", "摘要", "现在从哪进货", "痛点", "与我们的匹配", "切入角度", "待确认的问题", "已证实（带来源）",
                    "推断（带依据）"], s3, [20, 6, 40, 28, 32, 28, 28, 28, 50, 40]),
        ("4-开发信", ["公司", "收件邮箱", "类型", "主题", "正文", "切入角度", "证据", "发送前检查", "状态", "发出时间"], s4,
         [20, 26, 8, 30, 70, 20, 20, 10, 8, 18]),
        ("5-待核实与排除", ["公司", "官网", "类别", "原因", "证据网址"], s5, [22, 28, 10, 50, 30]),
        ("6-工具与额度", ["工具", "用途", "调用次数", "命中", "用掉的额度 / 说明"], s6, [18, 10, 10, 8, 36]),
    ]
    name = re.sub(r"[^\w\-一-鿿]+", "_", label)
    path = Path(a.out).expanduser() if a.out else db.data_dir() / "reports" / f"{name}-{dt.date.today()}.xlsx"
    write_xlsx(path, sheets)
    result = {"ok": True, "file": str(path), "scope": label, "rows": {s[0]: len(s[2]) for s in sheets}}
    if a.html:
        # 概览卡片：让用户一眼看到这批的关键数字
        stages = {}
        usable = 0
        for co in comps:
            if co["verdict"] == "no":
                continue
            stages[co["stage"]] = stages.get(co["stage"], 0) + 1
            if any(db.email_usable(ct) for ct in contacts.get(co["id"], [])):
                usable += 1
        overview = {
            "公司总数": len(comps),
            "可联系": usable,
            "有邮箱": sum(1 for co in comps if any(db.email_usable(ct) for ct in contacts.get(co["id"], []))),
            "开发信": len(s4),
            "排除/待核实": len(s5),
        }
        html_path = path.with_suffix(".html")
        write_html(html_path, sheets, label, overview)
        result["html"] = str(html_path)
    db.out(result)


if __name__ == "__main__":
    main()
