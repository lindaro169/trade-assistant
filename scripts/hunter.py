#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Hunter 接口（可选增强）。需要环境变量 HUNTER_API_KEY；没有就退出并提示改用其他来源。只用标准库。

用法：
  python3 hunter.py domain --domain petsupply.co.uk [--limit 10]     一次拿到这家公司 Hunter 有记录的人和职位
  python3 hunter.py find --domain petsupply.co.uk --first Jane --last Doe
  python3 hunter.py verify --email jane@petsupply.co.uk
每次调用自动记进客户库的查询账本（provider=hunter），并按积分记用量：搜索 1，验证 0.5。
注意：Hunter 返回的邮箱若 type/来源显示为推断（无公开出处），入库时 --email-source-type 用 tool_derived，必须验证为 valid 才能用。
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import db  # noqa: E402
from net import NetError, get_json  # noqa: E402

API = "https://api.hunter.io/v2/"


def main():
    ap = argparse.ArgumentParser(description="Hunter 查邮箱和验证")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("domain")
    s.add_argument("--domain", required=True)
    s.add_argument("--limit", type=int, default=10)
    s = sub.add_parser("find")
    s.add_argument("--domain", required=True)
    s.add_argument("--first", required=True)
    s.add_argument("--last", required=True)
    s = sub.add_parser("verify")
    s.add_argument("--email", required=True)
    a = ap.parse_args()
    key = os.environ.get("HUNTER_API_KEY")
    if not key:
        db.out({"status": "skipped", "reason": "没有设置 HUNTER_API_KEY；按工具降级规则改用下一个来源或官网公开邮箱"})
        return
    c = db.connect()
    try:
        if a.cmd == "domain":
            d = get_json(API + "domain-search", {"domain": a.domain, "limit": a.limit, "api_key": key})["data"]
            people = [{"email": e.get("value"), "name": " ".join(filter(None, [e.get("first_name"), e.get("last_name")])),
                       "title": e.get("position"), "department": e.get("department"), "seniority": e.get("seniority"),
                       "confidence": e.get("confidence"), "public_sources": len(e.get("sources") or []),
                       "verification": (e.get("verification") or {}).get("status"),
                       "source_type": "tool_found" if e.get("sources") else "tool_derived"} for e in d.get("emails", [])]
            res = {"status": "ok", "pattern": d.get("pattern"), "accept_all": d.get("accept_all"), "people": people,
                   "note": "按职位优先级从里面挑：采购/品类/产品 > 老板（小公司）> 能转介的销售或市场负责人"}
            db.log_attempt_quiet(c, "email", "hunter", "hit" if people else "miss", domain=a.domain, credits=1,
                                 note="domain-search")
        elif a.cmd == "find":
            d = get_json(API + "email-finder", {"domain": a.domain, "first_name": a.first, "last_name": a.last, "api_key": key})["data"]
            email = d.get("email")
            ver = (d.get("verification") or {}).get("status")
            res = {"status": "ok" if email else "not_found", "email": email, "score": d.get("score"), "verification": ver,
                   "public_sources": len(d.get("sources") or []), "source_type": "tool_found" if d.get("sources") else "tool_derived"}
            db.log_attempt_quiet(c, "email", "hunter", "hit" if email else "miss", domain=a.domain, name=f"{a.first} {a.last}",
                                 value=email, verified=(ver == "valid"), credits=1 if email else 0, note="email-finder")
        else:
            d = get_json(API + "email-verifier", {"email": a.email, "api_key": key})["data"]
            st = d.get("status")
            mapped = {"valid": "valid", "invalid": "invalid", "accept_all": "accept_all", "webmail": "valid",
                      "disposable": "invalid", "unknown": "unknown"}.get(st, "unknown")
            res = {"status": "ok", "hunter_status": st, "db_status": mapped, "score": d.get("score"),
                   "next": f"db.py set-email-status --email {a.email} --status {mapped} --checked-by hunter"}
            db.log_attempt_quiet(c, "verify", "hunter", "hit", domain=a.email, value=st, credits=0.5, note="email-verifier")
    except NetError as e:
        res = {"status": "error", "reason": str(e), "advice": "额度用完或网络问题：按工具降级规则换下一个来源"}
        db.log_attempt_quiet(c, "email", "hunter", "error", note=str(e)[:200])
    c.close()
    db.out(res)


if __name__ == "__main__":
    main()
