#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""查英国哪些公司在进口某类商品：英国海关 UK Trade Info 公开的进口商名单。只用标准库。

用法：python3 uk_traders.py --hs 420100 [--months 12] [--limit 50] [--csv 输出文件]
数据说明：
  - 英国海关按月公布进口商的名称、地址和进口过的 8 位商品编码（不公布金额和供应商）。
  - 某个编码当月进口商少于 3 家时，名单会被隐去，所以查不到不代表没人进口。
  - 名单里有个体户，个体户属于个人：像个人姓名的条目（2-4 个纯字母词、没有任何公司或经营用词）不收。
  - 名单里也有在英国清关的外国公司（如 B.V.、GmbH、SE），照样保留，看地址判断。
接口地址：https://api.uktradeinfo.com （2026-12 实测可用，免费、不用 key）。
接口出错时，AI 用浏览器打开 https://www.uktradeinfo.com/find-uk-traders/ ，按商品编码查询并下载 CSV（步骤见 lead-scout 的 customs-sources.md）。
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import db  # noqa: E402
from net import NetError, get_json  # noqa: E402

# 看得出是公司的词：各国公司形式 + 常见经营用词
ORG = re.compile(
    r"\b(ltd|limited|unlimited|plc|llp|llc|inc|corp|corporation|co|company|group|trading|traders?|holdings?|international|uk|"
    r"gmbh|ug|ag|kg|bv|b\.v|bvba|nv|sa|s\.a|sas|sarl|srl|s\.r\.l|spa|sl|slu|se|oy|ab|as|aps|a/s|ehf|sia|uab|mb|ou|kft|sro|"
    r"sp|z\s?o\.?o|spolka|gongsi|youxian|enterprises?|industries|products?|supplies|supply|wholesale|distribution|"
    r"distributors?|imports?|exports?|foods?|petfood|pets?|shop|store|stores|services?|solutions?|systems?|logistics|"
    r"farm|farms|veterinary|vets?|university|college|council|trust|club|centre|center|partners|associates|brothers|"
    r"bros|sons|&)\b\.?", re.I)
SPLIT_FIX = [(re.compile(r"\b(UN)?LIMI\s?T\s?E\s?D\b|\b(UN)?LIMITE D\b|\b(UN)?LIMIT ED\b", re.I), lambda m: (m.group(1) or m.group(2) or m.group(3) or "") + "LIMITED"),
             (re.compile(r"\bL\s?T\s?D\b", re.I), lambda m: "LTD")]


def clean_name(name: str) -> str:
    """英国海关名单把长名字按固定宽度截断再拼起来，常出现 LIMITE D、LT D 这种断字"""
    n = re.sub(r"\s+", " ", name).strip()
    for rx, rep in SPLIT_FIX:
        n = rx.sub(rep, n)
    return n


def looks_like_person(name: str) -> bool:
    """个体户（个人名字）不收：2-3 个纯字母的词、没有任何公司或经营用词"""
    if ORG.search(name) or re.search(r"\d", name):
        return False
    words = name.replace(",", " ").split()
    return 2 <= len(words) <= 4 and all(re.fullmatch(r"[A-Za-z][A-Za-z'\-]*\.?", w) for w in words)


def month_id(d: dt.date) -> int:
    return d.year * 100 + d.month


def main():
    ap = argparse.ArgumentParser(description="英国进口商名单")
    ap.add_argument("--hs", required=True, help="4/6/8 位商品编码")
    ap.add_argument("--months", type=int, default=12)
    ap.add_argument("--limit", type=int, default=50)
    ap.add_argument("--csv")
    a = ap.parse_args()
    code = re.sub(r"\D", "", a.hs)
    start = dt.date.today().replace(day=1) - dt.timedelta(days=31 * a.months)
    field = {4: "Hs4Code", 6: "Hs6Code", 8: "Cn8Code"}.get(len(code))
    if not field:
        db.die("商品编码要 4、6 或 8 位")
    url = "https://api.uktradeinfo.com/Commodity"
    params = {"$filter": f"{field} eq '{code}'",
              "$expand": f"Imports($filter=MonthId ge {month_id(start)};$expand=Trader)"}
    try:
        d = get_json(url, params, timeout=40)
    except NetError as e:
        db.out({"status": "error", "reason": str(e),
                "fallback": "用浏览器打开 https://www.uktradeinfo.com/find-uk-traders/ ，按商品编码查询最近 12 个月，下载 CSV 存到数据目录 imports/；名单没有官网，逐家找官网后再入库"})
        return
    traders, people = {}, set()
    for com in d.get("value", []):
        for imp in com.get("Imports") or []:
            t = imp.get("Trader") or {}
            name = next((t[k] for k in t if "name" in k.lower() and t[k]), None)
            if not name:
                continue
            name = clean_name(name)
            if looks_like_person(name):
                people.add(name.upper())
                continue
            post = next((t[k] for k in t if "post" in k.lower() and t[k]), "")
            addr = ", ".join(str(t[k]) for k in sorted(t) if k.lower().startswith("address") and t[k])
            key = (name.upper(), post)
            rec = traders.setdefault(key, {"name": name, "postcode": post, "address": addr, "months": set(), "codes": set()})
            rec["months"].add(imp.get("MonthId"))
            rec["codes"].add(com.get("Cn8Code") or com.get(field))
    res = sorted(traders.values(), key=lambda r: -len(r["months"]))[: a.limit]
    for r in res:
        r["months_active"] = len(r.pop("months"))
        r["codes"] = sorted(x for x in r["codes"] if x)
    if a.csv:
        with open(a.csv, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["name", "country", "postcode", "address", "months_active", "codes"])
            for r in res:
                w.writerow([r["name"], "UK", r["postcode"], r["address"], r["months_active"], " ".join(r["codes"])])
    db.out({"status": "ok" if res else "not_found", "hs": code, "since": str(start), "traders": res,
            "skipped_probable_individuals": len(people),
            "note": "名单没有官网。下一步：lead-scout 逐家找官网、判断、入库；进货月份多的优先",
            "csv": a.csv})


if __name__ == "__main__":
    main()
