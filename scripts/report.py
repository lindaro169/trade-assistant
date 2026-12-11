#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""每批生成一份 Excel 报告（六张表），只用标准库，不需要安装任何东西。

用法：
  python3 report.py --campaign UK-宠物批发 [--batch 3]        某个活动的某一批（默认当前批）
  python3 report.py --since 2026-11-01                       某天之后入库的全部公司
  python3 report.py --since 2026-11-01 --html                同时生成可在浏览器打开的 HTML 面板
输出到数据目录 reports/ 下。HTML 面板带顶部概览卡片和六张可切换的表，双击即可打开。

六张表：1 客户汇总  2 评分明细  3 客户档案  4 开发信  5 待核实与排除  6 工具与额度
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
    """把同样的六张表渲染成一个自包含的 HTML 面板，双击即可在浏览器打开，零外部依赖。"""
    def t(v):
        return escape(BAD.sub("", str(v))) if v is not None and v != "" else ""

    def table(headers, data):
        head = "<tr>" + "".join(f"<th>{t(h)}</th>" for h in headers) + "</tr>"
        body = "".join("<tr>" + "".join(f"<td>{t(v)}</td>" for v in row) + "</tr>" for row in data)
        return f"<table>{head}<tbody>{body}</tbody></table>"

    tabs = "".join(
        f'<button class="tab{" active" if i == 0 else ""}" onclick="show({i})">{t(s[0])} <span class="n">{len(s[2])}</span></button>'
        for i, s in enumerate(sheets))
    panels = "".join(
        f'<div class="panel{" show" if i == 0 else ""}" id="p{i}">{table(s[1], s[2])}</div>'
        for i, s in enumerate(sheets))
    cards = "".join(f'<div class="card"><div class="v">{t(v)}</div><div class="k">{t(k)}</div></div>'
                    for k, v in overview.items())
    html = f'''<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{t(label)} · 外贸报告</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;font:14px/1.5 -apple-system,"PingFang SC","Microsoft YaHei",sans-serif;background:#f5f6f8;color:#1f2430}}
header{{background:#fff;border-bottom:1px solid #e5e7eb;padding:18px 24px}}h1{{margin:0 0 12px;font-size:19px}}
.cards{{display:flex;flex-wrap:wrap;gap:10px}}.card{{background:#f0f3f8;border-radius:8px;padding:10px 16px;min-width:96px}}
.card .v{{font-size:20px;font-weight:700;color:#2563eb}}.card .k{{font-size:12px;color:#667}}
nav{{display:flex;gap:4px;flex-wrap:wrap;padding:12px 24px 0}}
.tab{{border:0;background:none;padding:9px 14px;cursor:pointer;font-size:14px;color:#667;border-bottom:2px solid transparent}}
.tab.active{{color:#2563eb;border-bottom-color:#2563eb;font-weight:600}}.tab .n{{font-size:11px;color:#99a;background:#eef1f6;border-radius:9px;padding:1px 6px;margin-left:3px}}
.panel{{display:none;padding:16px 24px 40px}}.panel.show{{display:block}}
table{{border-collapse:collapse;width:100%;background:#fff;font-size:13px;box-shadow:0 1px 3px #0000000d}}
th,td{{border:1px solid #e5e7eb;padding:7px 9px;text-align:left;vertical-align:top;white-space:pre-wrap;word-break:break-word;max-width:420px}}
th{{background:#f0f3f8;position:sticky;top:0;font-weight:600}}tr:nth-child(even) td{{background:#fafbfc}}
</style></head><body>
<header><h1>{t(label)}</h1><div class="cards">{cards}</div></header>
<nav>{tabs}</nav>{panels}
<script>function show(i){{document.querySelectorAll('.panel').forEach((p,j)=>p.classList.toggle('show',j===i));document.querySelectorAll('.tab').forEach((b,j)=>b.classList.toggle('active',j===i));window.scrollTo(0,0)}}</script>
</body></html>'''
    path.write_text(html, encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description="每批生成 Excel 报告")
    ap.add_argument("--campaign")
    ap.add_argument("--batch", type=int)
    ap.add_argument("--since")
    ap.add_argument("--out")
    ap.add_argument("--html", action="store_true", help="同时生成可在浏览器打开的 HTML 面板")
    a = ap.parse_args()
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
