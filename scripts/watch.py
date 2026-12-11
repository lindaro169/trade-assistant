#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""监控竞品和客户：比对指定网页的变化、抓新闻，把有用的变化记成信号。只用标准库。

用法：
  python3 watch.py run [--limit 30]      检查监控名单里的所有目标（先用 db.py watch-add 加入）
  python3 watch.py run --dry-run         只看结果，不写回客户库
规则：
  - 只盯指定的几个页面（产品页、新品页、新闻页、招聘页），不盯整站。
  - 网页第一次检查只存快照，不报信号；之后只报新增的、和产品/采购/扩张有关的文字。
  - 新闻用 Google News RSS 按公司名搜，只报上次检查之后的新条目。
  - 只盯公司，不盯个人。
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import re
import sys
import urllib.parse
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import db  # noqa: E402
from net import NetError, get, visible_text  # noqa: E402

KEYWORDS = re.compile(
    r"new|launch|introduc|collection|range|product|catalog|price|sale|discount|wholesale|distribut|stockist|retailer|"
    r"open|store|shop|expan|partner|acqui|hiring|career|job|vacanc|buyer|purchas|procure|sourcing|category manager|"
    r"certif|award|trade show|exhibit|booth|neu|nouveau|nuevo|novit|einkauf|achat|compras|acquisti", re.I)


# 国家 -> (hl, gl, ceid)；按客户所在国家抓当地语言的新闻
NEWS_REGION = {
    "US": ("en-US", "US", "US:en"), "UK": ("en-GB", "GB", "GB:en"), "GB": ("en-GB", "GB", "GB:en"),
    "AU": ("en-AU", "AU", "AU:en"), "CA": ("en-CA", "CA", "CA:en"), "IE": ("en-IE", "IE", "IE:en"),
    "NZ": ("en-NZ", "NZ", "NZ:en"), "DE": ("de", "DE", "DE:de"), "AT": ("de", "AT", "AT:de"), "CH": ("de", "CH", "CH:de"),
    "FR": ("fr", "FR", "FR:fr"), "BE": ("fr", "BE", "BE:fr"), "ES": ("es", "ES", "ES:es"), "MX": ("es-419", "MX", "MX:es-419"),
    "AR": ("es-419", "AR", "AR:es-419"), "CL": ("es-419", "CL", "CL:es-419"), "CO": ("es-419", "CO", "CO:es-419"),
    "IT": ("it", "IT", "IT:it"), "NL": ("nl", "NL", "NL:nl"), "PT": ("pt-PT", "PT", "PT:pt-150"), "BR": ("pt-BR", "BR", "BR:pt-419"),
    "PL": ("pl", "PL", "PL:pl"), "SE": ("sv", "SE", "SE:sv"), "NO": ("no", "NO", "NO:no"), "DK": ("da", "DK", "DK:da"),
    "JP": ("ja", "JP", "JP:ja"), "KR": ("ko", "KR", "KR:ko"), "AE": ("en", "AE", "AE:en"), "SA": ("ar", "SA", "SA:ar"),
}
COUNTRY_ALIASES = {"united states": "US", "usa": "US", "美国": "US", "united kingdom": "UK", "england": "UK", "英国": "UK",
                   "germany": "DE", "deutschland": "DE", "德国": "DE", "france": "FR", "法国": "FR", "spain": "ES", "españa": "ES",
                   "西班牙": "ES", "italy": "IT", "italia": "IT", "意大利": "IT", "netherlands": "NL", "荷兰": "NL",
                   "australia": "AU", "澳大利亚": "AU", "canada": "CA", "加拿大": "CA", "mexico": "MX", "墨西哥": "MX",
                   "brazil": "BR", "巴西": "BR", "japan": "JP", "日本": "JP", "poland": "PL", "波兰": "PL", "austria": "AT",
                   "奥地利": "AT", "switzerland": "CH", "瑞士": "CH", "belgium": "BE", "比利时": "BE", "sweden": "SE", "瑞典": "SE"}
MIN_TEXT = 200   # 正文少于这么多字，多半是被拦截或要执行 JS，改用浏览器看


def region_of(country):
    c = (country or "").strip()
    code = COUNTRY_ALIASES.get(c.lower(), c.upper())
    return NEWS_REGION.get(code, NEWS_REGION["US"])


LEGAL = re.compile(r"[,.]?\s+(ltd|limited|llc|inc|corp|gmbh|ag|kg|sa|sas|sarl|srl|spa|s\.p\.a\.|bv|b\.v\.|nv|plc|pty|as|asa|ab|oy|aps|a/s|"
                   r"sp\. z o\.o\.|co\.?,? ltd\.?|& co\.? kg)\.?$", re.I)


def news_name(name):
    """新闻里一般不写公司全称后缀：Kerbl UK Limited -> Kerbl UK"""
    n = (name or "").strip()
    for _ in range(2):
        n = LEGAL.sub("", n).strip()
    return n or name


def subject_of(rel):
    return {"competitor": "competitor", "existing_customer": "customer"}.get(rel or "", "prospect")


def check_page(t):
    status, html, final = get(t["url"], timeout=25)
    text = visible_text(html)
    if len(text) < MIN_TEXT:
        raise NetError(f"页面只读到 {len(text)} 个字（可能被拦截，或要执行 JS 才显示）：这个页面改用浏览器检查")
    h = hashlib.sha256(text.encode()).hexdigest()
    if not t["last_hash"]:
        return h, text, None
    if h == t["last_hash"]:
        return h, text, None
    old = (t["last_text"] or "").splitlines()
    added = [l[1:].strip() for l in difflib.unified_diff(old, text.splitlines(), lineterm="", n=0)
             if l.startswith("+") and not l.startswith("+++")]
    useful = [x for x in added if len(x) > 12 and KEYWORDS.search(x)][:6]
    return h, text, useful


def check_news(t, name, country=None):
    q = urllib.parse.quote(f'"{name}"')
    hl, gl, ceid = region_of(country)
    status, xml, _ = get(f"https://news.google.com/rss/search?q={q}&hl={hl}&gl={gl}&ceid={ceid}", timeout=20)
    root = ET.fromstring(xml)
    items = []
    since = t["last_checked_at"]
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip()
        try:
            pub = parsedate_to_datetime(it.findtext("pubDate") or "").date().isoformat()
        except (TypeError, ValueError):
            pub = None
        if since and pub and pub <= since[:10]:
            continue
        items.append({"title": title, "url": link, "date": pub})
    return items[:5] if since else []  # 第一次只记基线，不报旧新闻


def main():
    ap = argparse.ArgumentParser(description="监控竞品和客户")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--limit", type=int, default=30)
    r.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    c = db.connect()
    targets = db.rows(c.execute("SELECT w.*, co.relation, co.name co_name, co.domain, co.country FROM watch_targets w LEFT JOIN companies co "
                                "ON co.id=w.company_id WHERE w.active=1 ORDER BY COALESCE(w.last_checked_at,'') LIMIT ?", (a.limit,)))
    report = {"checked": 0, "baseline": 0, "signals": [], "errors": []}
    for t in targets:
        try:
            if t["kind"] == "news":
                name = t["label"] or news_name(t["co_name"]) or t["domain"]
                items = check_news(t, name, t.get("country"))
                if not t["last_checked_at"]:
                    report["baseline"] += 1
                for it in items:
                    report["signals"].append({"company": t["domain"], "kind": "news", "title": it["title"], "url": it["url"]})
                    if not a.dry_run:
                        db.add_signal(c, t["company_id"], subject_of(t["relation"]), "news", it["title"][:200], it.get("date"), it["url"])
                if not a.dry_run:
                    c.execute("UPDATE watch_targets SET last_checked_at=? WHERE id=?", (db.now(), t["id"]))
            else:
                h, text, useful = check_page(t)
                if useful is None and not t["last_hash"]:
                    report["baseline"] += 1
                for line in useful or []:
                    report["signals"].append({"company": t["domain"], "kind": "page_change", "title": line[:160], "url": t["url"]})
                    if not a.dry_run:
                        db.add_signal(c, t["company_id"], subject_of(t["relation"]), "page_change",
                                      f"{t['label'] or '页面'}更新：{line[:120]}", line, t["url"])
                if not a.dry_run:
                    c.execute("UPDATE watch_targets SET last_hash=?, last_text=?, last_checked_at=? WHERE id=?",
                              (h, text[:200000], db.now(), t["id"]))
            report["checked"] += 1
        except (NetError, ET.ParseError) as e:
            report["errors"].append({"url": t["url"], "error": str(e)[:200],
                                     "next": "用浏览器打开这个页面人工比对，有变化用 db.py signal-add 记下" if "浏览器" in str(e) else None})
    c.commit()
    report["note"] = ("第一次检查的页面只存快照、新闻只记时间点（baseline），下次起才报变化和新新闻。" if report["baseline"] else "") + \
                     "信号已写入客户库，会出现在今日队列。" if not a.dry_run else "dry-run：没有写入客户库"
    db.out(report)


if __name__ == "__main__":
    main()
