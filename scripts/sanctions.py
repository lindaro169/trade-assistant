#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""制裁名单筛查。只用标准库。

用法：python3 sanctions.py --name "Company Name" [--country DE] [--domain x.com]
按顺序尝试：
  1. 美国商务部合并筛查清单 CSL 接口（免费 key：环境变量 TRADE_CSL_KEY，在 developer.trade.gov 申请）
  2. OpenSanctions 接口（环境变量 OPENSANCTIONS_KEY；非商业用途免费，商业用途需授权，用前确认）
  3. 本地名单文件（--file 或环境变量 TRADE_SANCTIONS_CSV）
  4. 都没有 key 时：自动下载美国合并筛查清单 CSV（免费、无需 key，约 17MB，含 OFAC SDN、实体清单等），
     存到 数据目录/cache/csl.csv，7 天内不重复下载
下载也失败时给出人工核对链接，结果为 not_checked，不假装查过。
注意：美国清单不含欧盟、英国、联合国独有的名单；高风险国家或大额订单仍要人工查 manual_check 里的链接。

疑似命中只是"名字相近"，必须用地址、国家、注册号人工确认；确认命中就停止所有交易环节。
"""
from __future__ import annotations

import argparse
import csv
import os
import re
import sys
import time
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import db  # noqa: E402
from net import NetError, get, get_json  # noqa: E402

MANUAL = [
    "美国合并筛查清单：https://www.trade.gov/data-visualization/csl-search",
    "欧盟制裁地图：https://www.sanctionsmap.eu",
    "英国制裁名单：https://search-uk-sanctions-list.service.gov.uk",
    "联合国安理会综合名单：https://main.un.org/securitycouncil/en/content/un-sc-consolidated-list",
    "中国商务部不可靠实体清单：在商务部官网搜索最新公告",
]
STOP = {"ltd", "limited", "llc", "inc", "corp", "corporation", "co", "company", "gmbh", "ag", "sa", "sas", "sarl", "srl",
        "spa", "bv", "nv", "plc", "pty", "the", "and", "group", "holding", "holdings", "trading", "international"}


def norm(s: str) -> set:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return {w for w in re.findall(r"[a-z0-9]+", s) if w not in STOP and len(w) > 1}


def similar(a: str, b: str) -> float:
    x, y = norm(a), norm(b)
    if not x or not y:
        return 0.0
    return len(x & y) / len(x | y)


def csl(name, country):
    key = os.environ.get("TRADE_CSL_KEY")
    if not key:
        return None
    params = {"name": name, "fuzzy_name": "true", "size": 10}
    if country:
        params["countries"] = country.upper()
    d = get_json("https://data.trade.gov/consolidated_screening_list/v1/search", params, {"subscription-key": key})
    return {"source": "US CSL", "hits": [{"name": r.get("name"), "list": r.get("source"), "country": (r.get("addresses") or [{}])[0].get("country"),
                                          "score": r.get("score"), "url": r.get("source_list_url")} for r in d.get("results", [])]}


def opensanctions(name, country):
    key = os.environ.get("OPENSANCTIONS_KEY")
    if not key:
        return None
    params = {"q": name, "limit": 10}
    if country:
        params["countries"] = country.lower()
    d = get_json("https://api.opensanctions.org/search/default", params, {"Authorization": f"ApiKey {key}"})
    return {"source": "OpenSanctions", "hits": [{"name": r.get("caption"), "list": ",".join(r.get("datasets", [])[:3]),
                                                 "score": r.get("score"), "url": f"https://www.opensanctions.org/entities/{r.get('id')}/"}
                                                for r in d.get("results", [])]}


CSL_CSV = "https://data.trade.gov/downloadable_consolidated_screening_list/v1/consolidated.csv"


def csl_download():
    """无 key 时用：下载美国合并筛查清单 CSV 到缓存，7 天刷新一次。"""
    cache = db.data_dir() / "cache"
    cache.mkdir(parents=True, exist_ok=True)
    p = cache / "csl.csv"
    if p.exists() and time.time() - p.stat().st_mtime < 7 * 86400:
        return p
    try:
        _, txt, _ = get(CSL_CSV, timeout=120)
    except NetError:
        if p.exists():  # 旧名单总比没有好，结果里会写明日期
            return p
        raise
    if "name" not in txt[:2000]:
        raise NetError("下载到的不是名单 CSV")
    p.write_text(txt, encoding="utf-8")
    return p


def local(name, path, country=None):
    p = Path(path).expanduser()
    if not p.exists():
        return None
    hits = []
    with p.open(newline="", encoding="utf-8-sig", errors="replace") as f:
        reader = csv.DictReader(f)
        col = next((h for h in (reader.fieldnames or []) if h.lower() in ("name", "caption", "entity_name")), None)
        if not col:
            return {"source": f"本地名单 {p.name}", "error": "找不到 name 列"}
        for r in reader:
            names = [r.get(col, "")] + [x.strip() for x in (r.get("alt_names") or "").split(";") if x.strip()]
            s = max(similar(name, n) for n in names)
            if s >= 0.5:
                where = " ".join(r.get(k) or "" for k in ("addresses", "nationalities", "citizenships"))
                hits.append({"name": r.get(col), "list": r.get("source") or r.get("datasets") or p.name, "score": round(s, 2),
                             "address": (r.get("addresses") or "")[:200],
                             "same_country": bool(country) and country.upper() in where.upper()})
    hits.sort(key=lambda x: (-x["score"], not x.get("same_country")))
    date = time.strftime("%Y-%m-%d", time.localtime(p.stat().st_mtime))
    return {"source": f"本地名单 {p.name}（{date}）", "hits": hits[:10]}


def main():
    ap = argparse.ArgumentParser(description="制裁名单筛查")
    ap.add_argument("--name", required=True)
    ap.add_argument("--country")
    ap.add_argument("--file", default=os.environ.get("TRADE_SANCTIONS_CSV"))
    ap.add_argument("--domain")
    a = ap.parse_args()
    checked, errors, hits = [], [], []
    def fallback():
        if checked or a.file:
            return None
        return local(a.name, csl_download(), a.country)

    for fn in (lambda: csl(a.name, a.country), lambda: opensanctions(a.name, a.country),
               lambda: local(a.name, a.file, a.country) if a.file else None, fallback):
        try:
            r = fn()
        except NetError as e:
            errors.append(str(e))
            continue
        if r is None:
            continue
        checked.append(r["source"])
        for h in r.get("hits", []):
            sim = similar(a.name, h.get("name") or "")
            if sim >= 0.5 or (h.get("score") and float(h["score"]) >= 0.9):
                hits.append({**h, "name_similarity": round(sim, 2), "via": r["source"]})
    if not checked:
        res = {"status": "not_checked", "reason": "没有可用的接口或名单" + (f"；错误：{errors}" if errors else ""),
               "manual_check": MANUAL}
    else:
        res = {"status": "possible_match" if hits else "clear", "checked": checked, "hits": hits, "errors": errors,
               "note": "疑似命中要用地址、国家、注册号人工确认；clear 只代表这几份名单里没查到相近名字"
                       + ("；只查了美国清单，欧盟/英国/联合国名单要人工查" if all(x.startswith("本地名单 csl") for x in checked) else ""),
               "manual_check": MANUAL if hits else None}
    if a.domain:
        c = db.connect()
        db.log_attempt_quiet(c, "sanctions", ",".join(checked) or "none",
                             {"clear": "miss", "possible_match": "hit"}.get(res["status"], "skipped"), domain=a.domain,
                             note=res["status"])
        c.close()
    db.out(res)


if __name__ == "__main__":
    main()
