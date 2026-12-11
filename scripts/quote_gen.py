#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成对外正式 Excel 报价单（Quotation）或形式发票（PI），纯 Python 标准库，带实时公式、箱规、CBM 与毛重计算。

用法示例：
  python3 quote_gen.py --domain example.com --buyer-name "Acme Ltd" --buyer-country UK \
    --sku PD-01 --product "Custom Rigid Gift Box" --spec "20x15x8cm, 1200gsm" \
    --qty 1000 --unit pcs --unit-price 1.85 --pcs-per-ctn 50 --ctn-cbm 0.048 --ctn-gw-kg 12.5 \
    --incoterm "FOB Ningbo" --valid-days 30

  python3 quote_gen.py --type pi --domain example.com --items-json items.json --markup-pct 10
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


def clean(s) -> str:
    return escape(BAD.sub("", str(s if s is not None else "")))[:32000]


def col_name(i: int) -> str:
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def c_str(ref: str, val, style: int = 0) -> str:
    if val is None or val == "":
        return f'<c r="{ref}" s="{style}"/>'
    return f'<c r="{ref}" t="inlineStr" s="{style}"><is><t xml:space="preserve">{clean(val)}</t></is></c>'


def c_num(ref: str, val, style: int = 0) -> str:
    if val is None or val == "":
        return f'<c r="{ref}" s="{style}"/>'
    return f'<c r="{ref}" s="{style}"><v>{val}</v></c>'


def c_formula(ref: str, formula: str, style: int = 0) -> str:
    return f'<c r="{ref}" s="{style}"><f>{escape(formula)}</f></c>'


def read_seller_defaults() -> dict:
    p = db.data_dir() / "profile" / "company.md"
    info = {"name": "", "website": "", "contact": ""}
    if not p.exists():
        return info
    txt = p.read_text(encoding="utf-8")
    for key, pat in (
        ("name", r"公司名\s*/\s*品牌[:：]\s*(.+)"),
        ("website", r"官网[:：]\s*(.+)"),
        ("contact", r"发件人姓名[^:：]*[:：]\s*(.+)"),
    ):
        m = re.search(pat, txt)
        if m:
            info[key] = m.group(1).strip()
    return info


STYLES_XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <numFmts count="3">
    <numFmt numFmtId="164" formatCode="#,##0.00"/>
    <numFmt numFmtId="165" formatCode="#,##0.000"/>
    <numFmt numFmtId="166" formatCode="#,##0"/>
  </numFmts>
  <fonts count="5">
    <font><sz val="10"/><name val="Calibri"/></font>
    <font><b/><sz val="16"/><color rgb="FF1B365D"/><name val="Calibri"/></font>
    <font><b/><sz val="10"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font>
    <font><b/><sz val="10"/><color rgb="FF1B365D"/><name val="Calibri"/></font>
    <font><sz val="9"/><color rgb="FF555555"/><name val="Calibri"/></font>
  </fonts>
  <fills count="4">
    <fill><patternFill patternType="none"/></fill>
    <fill><patternFill patternType="gray125"/></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FF1B365D"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFEDF2F7"/></patternFill></fill>
  </fills>
  <borders count="2">
    <border><left/><right/><top/><bottom/><diagonal/></border>
    <border>
      <left style="thin"><color rgb="FFCBD5E0"/></left>
      <right style="thin"><color rgb="FFCBD5E0"/></right>
      <top style="thin"><color rgb="FFCBD5E0"/></top>
      <bottom style="thin"><color rgb="FFCBD5E0"/></bottom>
    </border>
  </borders>
  <cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
  <cellXfs count="11">
    <xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>
    <xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0"/>
    <xf numFmtId="0" fontId="2" fillId="2" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>
    <xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyBorder="1" applyAlignment="1"><alignment vertical="center" wrapText="1"/></xf>
    <xf numFmtId="166" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="164" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="165" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="0" fontId="3" fillId="3" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment vertical="center"/></xf>
    <xf numFmtId="164" fontId="3" fillId="3" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="165" fontId="3" fillId="3" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="0" fontId="4" fillId="0" borderId="0" xfId="0" applyFont="1"/>
  </cellXfs>
</styleSheet>"""


def build_xlsx(out_path: Path, meta: dict, items: list[dict]) -> dict:
    doc_title = "PROFORMA INVOICE" if meta["doc_type"] == "pi" else "QUOTATION"
    rows_xml = []

    def add_row(r_idx: int, cells: list[str], height: float | None = None):
        ht = f' ht="{height}" customHeight="1"' if height else ""
        rows_xml.append(f'<row r="{r_idx}"{ht}>' + "".join(cells) + "</row>")

    add_row(1, [c_str("A1", f"{meta['seller_name'] or 'SUPPLIER'} — {doc_title}", 1)], 28)
    add_row(2, [c_str("A2", f"Doc No.: {meta['quote_no']}", 7), c_str("E2", f"Date: {meta['date']}", 7),
                c_str("I2", f"Valid Until: {meta['valid_until']}", 7)], 20)
    add_row(3, [c_str("A3", f"Buyer: {meta['buyer_name'] or '—'} ({meta['buyer_country'] or '—'})", 0),
                c_str("E3", f"Contact: {meta['buyer_contact'] or '—'}", 0),
                c_str("I3", f"Trade Term: {meta['incoterm']} ({meta['currency']})", 0)], 18)
    add_row(4, [c_str("A4", f"Seller Contact: {meta['seller_contact'] or '—'} {meta['seller_email'] or ''}".strip(), 10),
                c_str("E4", f"Website: {meta['seller_website'] or '—'}", 10)], 16)

    headers = [
        "No.", "SKU / Item", "Product Description", "Specification",
        "Qty", "Unit", f"Unit Price ({meta['currency']})", f"Amount ({meta['currency']})",
        "Pcs/Ctn", "Cartons", "CBM/Ctn", "Total CBM", "GW/Ctn (kg)", "Total GW (kg)",
    ]
    add_row(6, [c_str(f"{col_name(i)}6", h, 2) for i, h in enumerate(headers)], 26)

    first_row = 7
    cur = first_row
    total_qty = 0.0
    total_amt = 0.0
    for idx, it in enumerate(items, 1):
        qty = float(it.get("qty") or 0)
        up = round(float(it.get("unit_price") or 0), 4)
        pcs_ctn = float(it.get("pcs_per_ctn") or 0)
        cbm_ctn = float(it.get("ctn_cbm") or 0)
        gw_ctn = float(it.get("ctn_gw_kg") or 0)
        total_qty += qty
        total_amt += qty * up
        add_row(cur, [
            c_num(f"A{cur}", idx, 4),
            c_str(f"B{cur}", it.get("sku") or f"ITEM-{idx:02d}", 3),
            c_str(f"C{cur}", it.get("name") or "", 3),
            c_str(f"D{cur}", it.get("spec") or "", 3),
            c_num(f"E{cur}", qty, 4),
            c_str(f"F{cur}", it.get("unit") or "pcs", 3),
            c_num(f"G{cur}", up, 5),
            c_formula(f"H{cur}", f"ROUND(E{cur}*G{cur},2)", 5),
            c_num(f"I{cur}", pcs_ctn if pcs_ctn else "", 4),
            c_formula(f"J{cur}", f"IF(I{cur}>0,ROUNDUP(E{cur}/I{cur},0),0)", 4),
            c_num(f"K{cur}", cbm_ctn if cbm_ctn else "", 6),
            c_formula(f"L{cur}", f"ROUND(J{cur}*K{cur},3)", 6),
            c_num(f"M{cur}", gw_ctn if gw_ctn else "", 5),
            c_formula(f"N{cur}", f"ROUND(J{cur}*M{cur},2)", 5),
        ], 22)
        cur += 1

    last_item_row = cur - 1
    if meta.get("freight"):
        add_row(cur, [
            c_str(f"A{cur}", "", 3), c_str(f"B{cur}", "FREIGHT", 3),
            c_str(f"C{cur}", f"Shipping / Freight ({meta['incoterm']})", 3),
            c_str(f"D{cur}", "", 3), c_num(f"E{cur}", 1, 4), c_str(f"F{cur}", "lot", 3),
            c_num(f"G{cur}", meta["freight"], 5), c_formula(f"H{cur}", f"ROUND(E{cur}*G{cur},2)", 5),
            c_str(f"I{cur}", "", 3), c_str(f"J{cur}", "", 3), c_str(f"K{cur}", "", 3),
            c_str(f"L{cur}", "", 3), c_str(f"M{cur}", "", 3), c_str(f"N{cur}", "", 3),
        ], 20)
        total_amt += float(meta["freight"])
        last_amt_row = cur
        cur += 1
    else:
        last_amt_row = last_item_row

    add_row(cur, [
        c_str(f"A{cur}", "TOTAL", 7), c_str(f"B{cur}", "", 7), c_str(f"C{cur}", "", 7), c_str(f"D{cur}", "", 7),
        c_formula(f"E{cur}", f"SUM(E{first_row}:E{last_item_row})", 8),
        c_str(f"F{cur}", "", 7), c_str(f"G{cur}", "", 7),
        c_formula(f"H{cur}", f"SUM(H{first_row}:H{last_amt_row})", 8),
        c_str(f"I{cur}", "", 7),
        c_formula(f"J{cur}", f"SUM(J{first_row}:J{last_item_row})", 8),
        c_str(f"K{cur}", "", 7),
        c_formula(f"L{cur}", f"SUM(L{first_row}:L{last_item_row})", 9),
        c_str(f"M{cur}", "", 7),
        c_formula(f"N{cur}", f"SUM(N{first_row}:N{last_item_row})", 8),
    ], 24)
    cur += 2

    terms = [
        f"1. Trade Terms: {meta['incoterm']} ({meta['currency']})",
        f"2. Payment Terms: {meta['payment']}",
        f"3. Production Lead Time: {meta['lead_time']}",
        f"4. Quotation Validity: Valid until {meta['valid_until']} (subject to raw material and FX fluctuations).",
    ]
    if meta["doc_type"] == "pi":
        terms.append("5. Title & Release: Goods remain Seller's property until full payment is received in Seller's bank account.")
    if meta.get("note"):
        terms.append(f"Note: {meta['note']}")
    for t in terms:
        add_row(cur, [c_str(f"A{cur}", t, 10)], 16)
        cur += 1

    widths = [6, 14, 28, 28, 10, 8, 14, 15, 10, 10, 11, 12, 13, 14]
    cols_xml = "<cols>" + "".join(
        f'<col min="{i}" max="{i}" width="{w}" customWidth="1"/>' for i, w in enumerate(widths, 1)
    ) + "</cols>"
    sheet_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'{cols_xml}<sheetData>{"".join(rows_xml)}</sheetData>'
        '<mergeCells count="1"><mergeCell ref="A1:N1"/></mergeCells>'
        "</worksheet>"
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="xml" ContentType="application/xml"/>'
                   '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                   '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                   '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
                   "</Types>")
        z.writestr("_rels/.rels",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
                   "</Relationships>")
        z.writestr("xl/workbook.xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                   'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                   f'<sheets><sheet name="{doc_title}" sheetId="1" r:id="rId1"/></sheets>'
                   '<calcPr fullCalcOnLoad="1"/></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
                   '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
                   "</Relationships>")
        z.writestr("xl/styles.xml", STYLES_XML)
        z.writestr("xl/worksheets/sheet1.xml", sheet_xml)

    return {"total_qty": round(total_qty, 2), "total_amount": round(total_amt, 2)}


def main():
    ap = argparse.ArgumentParser(description="生成对外 Excel 报价单或 PI（带公式、箱规、CBM 与毛重）")
    ap.add_argument("--type", dest="doc_type", choices=["quote", "pi"], default="quote")
    ap.add_argument("--domain", help="客户域名或无官网标识（填写则自动关联并写入 quotes 表）")
    ap.add_argument("--quote-no", help="报价单号或 PI 号，默认自动生成")
    ap.add_argument("--buyer-name")
    ap.add_argument("--buyer-country")
    ap.add_argument("--buyer-contact")
    ap.add_argument("--seller-name")
    ap.add_argument("--seller-contact")
    ap.add_argument("--seller-email")
    ap.add_argument("--seller-website")
    ap.add_argument("--incoterm", default="FOB")
    ap.add_argument("--currency", default="USD")
    ap.add_argument("--payment", default="30% deposit by T/T, 70% balance before shipment")
    ap.add_argument("--lead-time", default="25-30 days after deposit & sample approval")
    ap.add_argument("--valid-days", type=int, default=30)
    ap.add_argument("--markup-pct", type=float, default=0.0, help="在输入单价基础上统一加价百分比（例如 10 表示 +10%%）")
    ap.add_argument("--freight", type=float, default=0.0, help="可选运费金额")
    ap.add_argument("--note")
    ap.add_argument("--items-json", help="产品明细 JSON 文件路径或 JSON 字符串")
    ap.add_argument("--sku")
    ap.add_argument("--product")
    ap.add_argument("--spec", default="")
    ap.add_argument("--qty", type=float)
    ap.add_argument("--unit", default="pcs")
    ap.add_argument("--unit-price", type=float)
    ap.add_argument("--pcs-per-ctn", type=float, default=0)
    ap.add_argument("--ctn-cbm", type=float, default=0)
    ap.add_argument("--ctn-gw-kg", type=float, default=0)
    ap.add_argument("--out", help="输出 .xlsx 路径")
    ap.add_argument("--no-db", action="store_true", help="只生成文件，不写入 customers.db")
    a = ap.parse_args()

    items = []
    if a.items_json:
        p = Path(a.items_json).expanduser()
        raw = p.read_text(encoding="utf-8") if p.exists() else a.items_json
        items = json.loads(raw)
    elif a.product and a.qty is not None and a.unit_price is not None:
        items = [{"sku": a.sku or "ITEM-01", "name": a.product, "spec": a.spec, "qty": a.qty,
                  "unit": a.unit, "unit_price": a.unit_price, "pcs_per_ctn": a.pcs_per_ctn,
                  "ctn_cbm": a.ctn_cbm, "ctn_gw_kg": a.ctn_gw_kg}]
    else:
        db.die("请提供 --items-json，或至少提供 --product、--qty、--unit-price")

    if a.markup_pct:
        factor = 1.0 + a.markup_pct / 100.0
        for it in items:
            it["unit_price"] = round(float(it["unit_price"]) * factor, 4)

    seller = read_seller_defaults()
    conn = None
    co = None
    if a.domain and not a.no_db:
        conn = db.connect()
        co = db.find_company(conn, a.domain)

    today_str = db.today()
    valid_until = (dt.date.today() + dt.timedelta(days=a.valid_days)).isoformat()
    prefix = "PI" if a.doc_type == "pi" else "QT"
    qno = a.quote_no or f"{prefix}-{today_str.replace('-', '')}-{dt.datetime.now().strftime('%H%M')}"
    safe_dom = re.sub(r"[^a-zA-Z0-9_-]+", "_", (a.domain or a.buyer_name or "customer"))[:30]
    out_path = Path(a.out).expanduser() if a.out else (db.data_dir() / "reports" / f"{qno}-{safe_dom}.xlsx")

    meta = {
        "doc_type": a.doc_type,
        "quote_no": qno,
        "date": today_str,
        "valid_until": valid_until,
        "buyer_name": a.buyer_name or (co["name"] if co else ""),
        "buyer_country": a.buyer_country or (co["country"] if co else ""),
        "buyer_contact": a.buyer_contact or "",
        "seller_name": a.seller_name or seller["name"],
        "seller_contact": a.seller_contact or seller["contact"],
        "seller_email": a.seller_email or "",
        "seller_website": a.seller_website or seller["website"],
        "incoterm": a.incoterm,
        "currency": a.currency,
        "payment": a.payment,
        "lead_time": a.lead_time,
        "freight": a.freight,
        "note": a.note,
    }
    totals = build_xlsx(out_path, meta, items)

    quote_id = None
    if conn and co:
        prod_summary = ", ".join(str(x.get("name") or x.get("sku")) for x in items)[:120]
        up0 = items[0]["unit_price"] if len(items) == 1 else None
        cur = conn.execute(
            """INSERT INTO quotes(company_id,quote_no,product,quantity,unit,unit_price,currency,incoterm,
               total_amount,valid_until,file_path,status,note,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (co["id"], qno, prod_summary, totals["total_qty"], items[0].get("unit") or "pcs", up0,
             a.currency, a.incoterm, totals["total_amount"], valid_until, str(out_path), "draft", a.note, db.now()))
        conn.commit()
        quote_id = cur.lastrowid
        conn.close()

    db.out({"ok": True, "type": a.doc_type, "quote_no": qno, "file": str(out_path),
            "items": len(items), "total_qty": totals["total_qty"], "total_amount": totals["total_amount"],
            "currency": a.currency, "valid_until": valid_until, "quote_id": quote_id,
            "note": "文件已生成（带实时公式），请本人核对价格与条款后发给客户"})


if __name__ == "__main__":
    main()
