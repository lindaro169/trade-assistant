#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""看一个公司网站的"年龄"和活跃度：域名注册时间（RDAP）、网页存档最早和最近一次（Wayback）。只用标准库。

用法：python3 footprint.py petsupply.co.uk [--domain-log]
用途：判断是不是最近才改做这一行、网站是不是早就停更、是不是刚注册的可疑域名。
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import db  # noqa: E402
from net import NetError, get_json  # noqa: E402


def rdap(domain):
    d = get_json(f"https://rdap.org/domain/{domain}")
    ev = {e.get("eventAction"): (e.get("eventDate") or "")[:10] for e in d.get("events", [])}
    reg = next((e.get("vcardArray", [None, []])[1] for e in d.get("entities", []) if "registrar" in (e.get("roles") or [])), [])
    registrar = next((v[3] for v in reg if v and v[0] == "fn"), None) if reg else None
    return {"registered": ev.get("registration"), "expires": ev.get("expiration"), "updated": ev.get("last changed"),
            "registrar": registrar}


def wayback(domain):
    first = get_json("https://web.archive.org/cdx/search/cdx", {"url": domain, "output": "json", "fl": "timestamp", "limit": "1"})
    last = get_json("https://web.archive.org/cdx/search/cdx", {"url": domain, "output": "json", "fl": "timestamp", "limit": "-1"})
    f = first[1][0] if len(first) > 1 else None
    l = last[1][0] if len(last) > 1 else None
    fmt = lambda t: f"{t[:4]}-{t[4:6]}-{t[6:8]}" if t else None
    return {"first_capture": fmt(f), "last_capture": fmt(l)}


def main():
    ap = argparse.ArgumentParser(description="域名注册时间和网页存档")
    ap.add_argument("domain")
    a = ap.parse_args()
    dom = db.registrable(db.host_of(a.domain))
    res = {"domain": dom, "flags": []}
    for k, fn in (("rdap", rdap), ("wayback", wayback)):
        try:
            res[k] = fn(dom)
        except NetError as e:
            res[k] = {"error": str(e)}
    t = dt.date.today()
    reg = (res.get("rdap") or {}).get("registered")
    if reg:
        age = (t - dt.date.fromisoformat(reg)).days / 365
        res["domain_age_years"] = round(age, 1)
        if age < 1:
            res["flags"].append("域名注册不到一年：背调时要多看几项")
    last = (res.get("wayback") or {}).get("last_capture")
    if last and (t - dt.date.fromisoformat(last)).days > 365:
        res["flags"].append("网页存档最近一次在一年以前：网站可能已停更，核实是否还在经营")
    res["note"] = "存档时间只说明网站存在过，不说明经营内容；要配合存档页面内容一起看"
    db.out(res)


if __name__ == "__main__":
    main()
