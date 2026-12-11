#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""发送前检查：信里的硬事实是否都在 claims.md 里有依据。只用标准库。

用法：
  python3 check_claims.py --file draft.txt            检查一封草稿
  python3 check_claims.py --text "We offer MOQ 300..."
  python3 check_claims.py --outreach-id 12            直接检查客户库里的草稿，并把结果写回（outreach-check）
默认读数据目录 profile/claims.md 和 profile/company.md 的"不能承诺"部分，可用 --claims 指定。

claims.md 的有效期可以写日期（2027-06），也可以写相对期限（报价有效 30 天），相对期限从同一行里的日期算起。

这是初筛：只抓数字、认证、贸易术语、付款方式、绝对化用语、"我们是工厂"这类说法。
结果为 fail 必须改；结果为 pass 也只说明这些说法有依据，语气和个性化内容仍由模型复查、由用户最后读一遍。
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import db  # noqa: E402

CERTS = ["GPSR", "EU Responsible Person", "EU representative", "responsible person", "LUCID", "test report", "test reports", "CE", "UKCA", "FCC", "FDA", "ISO 9001", "ISO 14001", "ISO", "RoHS", "REACH", "BSCI", "amfori", "SEDEX",
         "SMETA", "FSC", "GRS", "RCS", "OEKO-TEX", "GOTS", "LFGB", "CPSIA", "CPC", "EN71", "EN 71", "ASTM", "UL", "ETL",
         "SGS", "Intertek", "TÜV", "TUV", "BRC", "GMP", "HACCP", "Halal", "Kosher", "Prop 65", "EPR", "WEEE", "Energy Star",
         "IP65", "IP67", "IP68", "BPA free", "BPA-free", "food grade", "FDA approved", "certified"]
INCOTERMS = ["EXW", "FCA", "FAS", "FOB", "CFR", "CIF", "CPT", "CIP", "DAP", "DPU", "DDP"]
PAYMENT = ["T/T", "TT", "L/C", "LC", "D/P", "D/A", "PayPal", "Western Union", "deposit", "Net 30", "Net 60", "net 90",
           "open account", "OA", "credit terms", "Alibaba Trade Assurance"]
ABSOLUTES = ["best", "lowest", "cheapest", "guarantee", "guaranteed", "100%", "no.1", "no. 1", "number one", "#1",
             "leading", "top quality", "perfect", "unbeatable", "never fail", "zero defect", "world-class", "premium quality",
             "最好", "最低", "保证", "第一"]
URL_RE = re.compile(r"(?:https?://|www\.)[^\s<>()\"']+", re.I)
SHORTENERS = ("bit.ly", "tinyurl.", "t.co/", "goo.gl", "ow.ly", "is.gd", "buff.ly", "rebrand.ly", "cutt.ly", "shorturl.",
              "rb.gy", "s.id/", "t.ly/", "lnkd.in", "dwz.cn", "url.cn")
FILE_HOSTS = ("drive.google.", "docs.google.", "dropbox.", "wetransfer.", "we.tl", "onedrive.", "1drv.ms", "sharepoint.",
              "mega.nz", "box.com", "icloud.com", "pan.baidu.", "weiyun.", "jianguoyun.", "feishu.", "larksuite.")
FILE_EXT = re.compile(r"\.(pdf|zip|rar|7z|exe|docx?|xlsx?|pptx?)(?:$|[?#])", re.I)


def check_links(text: str, kind=None):
    """链接规则：首封不放可点击链接（签名里写不带 http 的网址可以）；其余每封最多 1 个，只能链到自己网站的页面。"""
    issues = []
    urls = [u.rstrip(".,;:!?)") for u in URL_RE.findall(text)]
    if not urls:
        return issues
    if kind == "first":
        issues.append({"type": "链接", "token": urls[0],
                       "fix": "首封默认不放可点击链接：改成一句提问（如 Shall I send photos and a price range for 3 designs?），"
                              "对方回复后再发图片、价格和产品页链接。签名里可以写不带 http 的网址，如 yourbrand.com"})
    if len(urls) > 1:
        issues.append({"type": "链接", "token": "、".join(urls[:4]), "fix": "一封信最多 1 个链接，链接多了容易进垃圾箱"})
    for u in urls:
        low = u.lower()
        if any(x in low for x in SHORTENERS):
            issues.append({"type": "链接", "token": u, "fix": "不用短链接，垃圾邮件过滤会扣分；写出自己网站的完整网址"})
        elif any(x in low for x in FILE_HOSTS) or FILE_EXT.search(low):
            issues.append({"type": "链接", "token": u, "fix": "不用网盘或文件下载链接（像钓鱼邮件）；把产品放到自己网站的产品页，链到那一页"})
        elif low.startswith("http://"):
            issues.append({"type": "链接", "token": u, "fix": "网站要开 https，http 链接容易被拦"})
        elif "utm_" in low or "?ref=" in low:
            issues.append({"type": "链接", "token": u, "fix": "去掉追踪参数，只留干净的网址"})
    return issues


SUBJECT_SPAM = ["free", "discount", "cheap", "guarantee", "guaranteed", "best price", "lowest price", "urgent", "100%", "$$",
                "promotion", "special offer", "act now", "limited time"]
SUBJECT_SELF = ["introduction", "introduce", "manufacturer from china", "supplier from china", "chinese supplier",
                "professional manufacturer", "best supplier", "cooperation", "business opportunity", "co., ltd", "co.,ltd"]


def check_subject(subject: str, kind=None):
    """标题规则见 outreach 的 references/subject-lines.md"""
    issues = []
    sub = (subject or "").strip()
    if not sub:
        return issues
    low = sub.lower()
    def add(token, fix):
        issues.append({"type": "标题", "token": token, "fix": fix})
    if kind == "first" and re.match(r"^(re|fw|fwd|aw|wg|tr)\s*:", low):
        add(sub, "首封不能假装是回复或转发，去掉 Re:/Fwd:")
    if len(sub) > 60:
        add(sub, "标题太长（手机上显示不全），控制在 40 个字符、2–6 个词左右")
    if "!" in sub or re.search(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]", sub):
        add(sub, "不加感叹号和表情符号")
    if re.search(r"\b[A-Z]{5,}\b", sub):
        add(sub, "不要全大写的词")
    for w in SUBJECT_SPAM:
        if re.search(rf"(?<![\w]){re.escape(w)}(?![\w])", low):
            add(w, "垃圾邮件常用词，换成具体说法")
    for w in SUBJECT_SELF:
        if w in low:
            add(w, "标题说对方的事（对方品类、产品线、门店），不做自我介绍；写法见 subject-lines.md")
            break
    if low in ("hello", "hi", "quotation", "new products", "inquiry", "price list", "catalog", "catalogue"):
        add(sub, "标题太空泛，换成和对方业务有关的具体说法")
    return issues


SIGNOFF_RE = re.compile(
    r"\b(?:best\s+(?:regards|wishes|fit|way|time|option|sellers?|selling)|all\s+the\s+best|best\s+of\s+luck|"
    r"works?\s+best|do\s+our\s+best|best-selling|best-seller)\b|\bbest\s*[,!]", re.I)
TRACK_RECORD = re.compile(r"\bwe(?:'ve| have)?\s+(?:already\s+)?(?:supplied|worked with|served|sold to|shipped to)\b"
                          r"|\b(?:our\s+)?(?:clients|customers)\s+in\b", re.I)
IDENTITY = ["factory", "manufacturer", "our own factory", "we produce", "we manufacture", "factory direct", "OEM factory",
            "工厂", "源头"]
BENIGN_COUNTS = re.compile(r"\b(?:\d+\s*(?:-|–|to)?\s*\d*\s*(?:designs?|styles?|options?|samples?|models?|colors?|colours?|photos?|pictures?|hours?|hrs?))\b", re.I)
NUM_RE = re.compile(r"(?<![\w.])(\d{1,3}(?:[,，]\d{3})+|\d+(?:\.\d+)?)\s*(?:-|~|to|–)?\s*(\d+(?:\.\d+)?)?\s*"
                    r"(pcs|pieces|units|sets|pairs|cartons|ctns|days|working days|weeks|months|%|usd|us\$|\$|eur|€|"
                    r"gbp|£|kg|tons|containers|20gp|40hq|件|天|周|个|套)", re.I)
MOQ_RE = re.compile(r"(?:\bmoq\b|minimum order(?: quantity)?|min\.? order|起订量?)\D{0,15}?(\d{1,3}(?:[,，]\d{3})+|\d+(?:\.\d+)?)", re.I)
UNIT_CLASS = {"pcs": "qty", "pieces": "qty", "units": "qty", "sets": "qty", "pairs": "qty", "cartons": "qty", "ctns": "qty",
              "件": "qty", "个": "qty", "套": "qty", "days": "days", "working days": "days", "天": "days", "weeks": "weeks",
              "周": "weeks", "months": "months", "%": "pct", "usd": "money", "us$": "money", "$": "money", "eur": "money",
              "€": "money", "gbp": "money", "£": "money", "kg": "weight", "tons": "weight", "containers": "container",
              "20gp": "container", "40hq": "container"}
HARD_WORDS = re.compile(r"\bmoq\b|minimum|min\.? order|lead[- ]?time|deliver|shipping|ship within|production|capacity|"
                        r"\bprices?\b|pricing|quote|quotation|\bcost|sample|deposit|payment|balance|warranty|certif|"
                        r"\bfob\b|\bcif\b|\bexw\b|\bddp\b|起订|交期|价格|报价|样品|付款|产能|质保", re.I)
WE_WORDS = re.compile(r"\b(we|we're|we've|our|ours|us)\b|我们|我司", re.I)
YOU_WORDS = re.compile(r"\b(you|your|yours|you're)\b|贵司|您", re.I)


def norm_num(n: str) -> str:
    n = n.replace(",", "").replace("，", "")
    return n[:-2] if n.endswith(".0") else n


def numbers_in(text: str) -> set:
    """一段文字里出现的 (数字, 单位类别)；MOQ 后面的裸数字算件数，其余裸数字单位记为 None。"""
    found = set()
    for m in NUM_RE.finditer(text):
        cls = UNIT_CLASS.get(m.group(3).lower(), m.group(3).lower())
        for n in (m.group(1), m.group(2)):
            if n:
                found.add((norm_num(n), cls))
    for m in MOQ_RE.finditer(text):
        found.add((norm_num(m.group(1)), "qty"))
    for m in re.finditer(r"(?<![\w.])(\d{1,3}(?:[,，]\d{3})+|\d+(?:\.\d+)?)(?![\w.])", text):
        found.add((norm_num(m.group(1)), None))
    return found


def about_customer(s: str) -> bool:
    """只在说对方的句子（有 you/your，没有 we/our，也没有起订量、交期、价格这类硬事实词）不按我方承诺检查。"""
    return bool(YOU_WORDS.search(s)) and not WE_WORDS.search(s) and not HARD_WORDS.search(s)


def load_claims(path: Path):
    rows, expired = [], []
    if not path.exists():
        return rows, expired, False
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip().startswith("|") or re.match(r"^\|\s*-", line.strip()) or "说法" in line:
            continue
        cells = [x.strip() for x in line.strip().strip("|").split("|")]
        if not cells or not cells[0] or cells[0].startswith("示例"):
            continue
        claim = {"text": cells[0], "evidence": cells[1] if len(cells) > 1 else "", "valid": cells[2] if len(cells) > 2 else ""}
        end = None
        rel = re.search(r"(\d+)\s*(天|日|days?|个月|months?)", claim["valid"], re.I)
        if rel:
            base = re.search(r"(\d{4})-(\d{1,2})-(\d{1,2})", claim["valid"]) or re.search(r"(\d{4})-(\d{1,2})-(\d{1,2})", claim["evidence"])
            if base:
                try:
                    start = dt.date(int(base.group(1)), int(base.group(2)), int(base.group(3)))
                    n = int(rel.group(1))
                    end = start + dt.timedelta(days=n * (30 if rel.group(2).lower().startswith(("个月", "month")) else 1))
                except ValueError:
                    end = None
            else:
                claim["validity_unknown"] = True
        else:
            m = re.search(r"(\d{4})-(\d{1,2})(?:-(\d{1,2}))?", claim["valid"])
            if m:
                try:
                    end = dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3) or 28))
                except ValueError:
                    end = None
        if end:
            claim["end"] = end.isoformat()
        if end and end < dt.date.today():
            expired.append(claim["text"])
            claim["expired"] = True
        claim["nums"] = numbers_in(claim["text"])
        if not claim["evidence"] or claim["evidence"] in ("—", "-"):
            claim["no_evidence"] = True
        rows.append(claim)
    return rows, expired, True


NAMES_HEAD = re.compile(r"对外不能出现|供应商名字|工厂名字|工厂名称")


def load_hidden_names(*paths):
    """claims.md 或 company.md 里"对外不能出现的名字"一节：工厂、供应商的名字，对外的信里出现就报警（防跳单）。"""
    names = []
    for p in paths:
        if not p.exists():
            continue
        on = False
        for line in p.read_text(encoding="utf-8").splitlines():
            if line.startswith("#"):
                on = bool(NAMES_HEAD.search(line))
                continue
            if on and line.strip().startswith("-"):
                t = re.sub(r"^示?例[:：]", "", line.strip("- ").strip()).strip()
                if len(t) >= 2:
                    names.append(t)
    return names


def load_forbidden(*paths):
    items = []
    for p in paths:
        if not p.exists():
            continue
        on = False
        for line in p.read_text(encoding="utf-8").splitlines():
            if line.startswith("#"):
                on = bool(re.search(r"不能|禁止|不要说|不承诺", line)) and not NAMES_HEAD.search(line)
                continue
            if on and line.strip().startswith("-"):
                t = line.strip("- ").strip()
                t = re.sub(r"^例[:：]", "", t).strip()
                if t:
                    items.append(t)
    return items


def sentences(text: str):
    parts = re.split(r"(?<=[.!?。！？])\s+|\n+", text)
    return [p.strip() for p in parts if p.strip()]


def word_in(token: str, text: str) -> bool:
    if re.search(r"[一-鿿]", token) or not re.match(r"^[\w/ .-]+$", token):
        return token.lower() in text.lower()
    return re.search(rf"(?<![\w]){re.escape(token)}(?![\w])", text, re.I) is not None


def supported(token: str, claims) -> dict | None:
    for cl in claims:
        if not cl.get("expired") and word_in(token, cl["text"]):
            return cl
    return None


def check(text: str, claims, forbidden, trader: bool):
    issues, ok, customer = [], [], []
    for s in sentences(text):
        if about_customer(s):
            for n, u in sorted(numbers_in(s), key=str):
                if u is not None:
                    customer.append({"sentence": s, "token": n})
            continue
        hit_certs = [t for t in CERTS if word_in(t, s)]
        hit_certs = [t for t in hit_certs if not any(t != u and word_in(t, u) for u in hit_certs)]
        if len(hit_certs) > 1 and "certified" in hit_certs:
            hit_certs.remove("certified")
        for t in hit_certs:
            cl = supported(t, claims)
            (ok if cl else issues).append({"sentence": s, "type": "认证", "token": t,
                                           **({"claim": cl["text"]} if cl else {"fix": "claims.md 里没有这项有效的认证，删掉或改成待确认"})})
        for t in INCOTERMS:
            if re.search(rf"\b{t}\b", s):
                cl = supported(t, claims)
                (ok if cl else issues).append({"sentence": s, "type": "贸易术语", "token": t,
                                               **({"claim": cl["text"]} if cl else {"fix": "claims.md 没写支持这个贸易术语"})})
        for t in PAYMENT:
            if word_in(t, s):
                cl = supported(t, claims)
                (ok if cl else issues).append({"sentence": s, "type": "付款方式", "token": t,
                                               **({"claim": cl["text"]} if cl else {"fix": "claims.md 没写这个付款方式"})})
                break
        s_num = BENIGN_COUNTS.sub(" ", s)
        moq_floors = []
        claim_ranges = []
        for cl_item in claims:
            if cl_item.get("expired"):
                continue
            for mm in MOQ_RE.finditer(cl_item["text"]):
                try:
                    moq_floors.append((float(norm_num(mm.group(1))), cl_item))
                except ValueError:
                    pass
            for rm in NUM_RE.finditer(cl_item["text"]):
                if rm.group(1) and rm.group(2):
                    cls = UNIT_CLASS.get(rm.group(3).lower(), rm.group(3).lower())
                    try:
                        lo, hi = float(norm_num(rm.group(1))), float(norm_num(rm.group(2)))
                        claim_ranges.append((min(lo, hi), max(lo, hi), cls, cl_item))
                    except ValueError:
                        pass
        for n, u in sorted((x for x in numbers_in(s_num) if x[1] is not None), key=str):
            def match(c):
                return (not c.get("expired")) and ((n, u) in c["nums"] or (n, None) in c["nums"])
            cl = next((c for c in claims if match(c)), None)
            if not cl:
                try:
                    val = float(n)
                    if u == "qty" and moq_floors:
                        floor_hit = next((ci for fl, ci in moq_floors if val >= fl), None)
                        if floor_hit:
                            cl = floor_hit
                    if not cl:
                        rng_hit = next((ci for lo, hi, cls, ci in claim_ranges if cls == u and lo <= val <= hi), None)
                        if rng_hit:
                            cl = rng_hit
                except ValueError:
                    pass
            (ok if cl else issues).append({"sentence": s, "type": "数字", "token": f"{n} ({u})",
                                           **({"claim": cl["text"]} if cl else {"fix": "这个数字（连同单位）在 claims.md 里找不到出处；起订量、交期、价格、产能都要有依据"})})
        s_abs = SIGNOFF_RE.sub(" ", s)  # "Best regards""All the best" 是落款，不是绝对化用语
        for t in ABSOLUTES:
            if word_in(t, s_abs) and not supported(t, claims):
                issues.append({"sentence": s, "type": "绝对化用语", "token": t, "fix": "改成可证实的具体说法，或删掉"})
        m = TRACK_RECORD.search(s)
        if m and not any(re.search(r"客户|供货|supply|clients?|customers?", c["text"], re.I) for c in claims if not c.get("expired")):
            issues.append({"sentence": s, "type": "业绩说法", "token": m.group(0),
                           "fix": "claims 里没有写真实客户或供货记录，改成\"我们能做什么\"（We make / We can）"})
        if trader:
            for t in IDENTITY:
                if word_in(t, s) and not supported(t, claims):
                    issues.append({"sentence": s, "type": "身份", "token": t, "fix": "资料卡写的是贸易商，不能自称工厂"})
                    break
        for f in forbidden:
            core = re.sub(r"[，。,.；;]+$", "", f)
            if len(core) >= 4 and core.lower() in s.lower():
                issues.append({"sentence": s, "type": "不能承诺", "token": core, "fix": "这是资料卡里写明不能承诺的事"})
    # 去重
    seen, uniq = set(), []
    for i in issues:
        k = (i["sentence"], i["type"], i["token"])
        if k not in seen:
            seen.add(k)
            uniq.append(i)
    return uniq, ok, customer


def main():
    ap = argparse.ArgumentParser(description="发送前检查：硬事实是否都有 claims.md 依据")
    ap.add_argument("--file")
    ap.add_argument("--text")
    ap.add_argument("--outreach-id", type=int)
    ap.add_argument("--claims")
    ap.add_argument("--subject", help="配合 --file/--text：信的标题（--file 第一行是 Subject: 时会自动读取）")
    ap.add_argument("--kind", choices=["first", "followup", "reply", "quote", "care"],
                    help="配合 --file/--text：信的类型，首封会检查有没有放链接")
    a = ap.parse_args()
    d = db.data_dir() / "profile"
    claims_path = Path(a.claims).expanduser() if a.claims else d / "claims.md"
    claims, expired, found = load_claims(claims_path)
    company = d / "company.md"
    forbidden = load_forbidden(claims_path, company)
    comp_txt = company.read_text(encoding="utf-8") if company.exists() else ""
    has_factory = bool(re.search(r"公司类型[:：]\s*(工厂|工贸一体|工厂\s*[+＋/／]\s*贸易|自有工厂)", comp_txt, re.I))
    trader = bool(comp_txt) and bool(re.search(r"(贸易公司|贸易商|trading company|SOHO)", comp_txt, re.I)) and not has_factory
    conn = None
    if a.outreach_id:
        conn = db.connect()
        o = db.one(conn.execute("SELECT * FROM outreach WHERE id=?", (a.outreach_id,)))
        if not o:
            db.die(f"没有这条触达记录：{a.outreach_id}")
        text = f"{o['subject'] or ''}\n{o['body'] or ''}"
        a.kind = o["kind"]
        a.subject = o["subject"]
    elif a.file:
        text = Path(a.file).read_text(encoding="utf-8")
        m = re.match(r"\s*subject\s*[:：]\s*(.+)", text, re.I)
        if m and not a.subject:
            a.subject = m.group(1).strip()
    elif a.text:
        text = a.text
    else:
        ap.error("需要 --file、--text 或 --outreach-id")
    if not found:
        db.out({"status": "fail", "issues": [{"type": "缺资料", "fix": f"找不到 {claims_path}，先做 business-profile 建资料卡"}]})
        sys.exit(0)
    issues, ok, customer = check(URL_RE.sub(" ", text), claims, forbidden, trader)
    issues += check_links(text, a.kind)
    for nm in load_hidden_names(claims_path, company):
        if nm.lower() in text.lower():
            issues.append({"type": "防跳单", "token": nm, "fix": "对外的信里出现了工厂或供应商的名字，删掉（见 supply-and-price 的 anti-bypass.md）"})
    if a.kind in ("first", "followup", None):
        issues += check_subject(a.subject, a.kind)
    status = "fail" if issues else "pass"
    res = {"status": status, "issues": issues, "supported": ok, "expired_claims": expired,
           "claims_without_evidence": [c["text"] for c in claims if c.get("no_evidence")],
           "validity_unknown": [c["text"] for c in claims if c.get("validity_unknown")],
           "customer_numbers": customer,
           "note": "脚本只查我方的硬事实。customer_numbers 是关于对方的数字，不在这里判对错，复查时对照客户档案的来源；语气和称呼由复查和用户最后把关"}
    if conn:
        conn.execute("UPDATE outreach SET check_status=?, check_note=? WHERE id=?",
                     (status, f"脚本检查：{len(issues)} 个问题", a.outreach_id))
        conn.commit()
        res["recorded"] = True
    db.out(res)


if __name__ == "__main__":
    main()
