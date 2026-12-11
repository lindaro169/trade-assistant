#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""检查邮箱：格式、域名能不能收信（MX 记录）、是否角色邮箱、免费邮箱、一次性邮箱。只用 Python 标准库。

不连接对方的邮件服务器，所以最好的结果是 mx_ok（域名能收信），不能证明这个具体邮箱存在。
要做到邮箱级验证，用你自己账号的验证服务，再把结果用 db.py set-email-status --status valid（或 accept_all、invalid） 记下来。

用法：
  python3 verify_email.py a@b.com c@d.com
  python3 verify_email.py --company-domain abc.com a@abc.com    额外检查邮箱是否属于这家公司
DNS 默认走 DNS-over-HTTPS（Google，失败再试 Cloudflare），都不通时用本机 nslookup。
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from db import host_of, registrable  # noqa: E402

SYNTAX = re.compile(r"^[a-z0-9!#$%&'*+/=?^_`{|}~-]+(?:\.[a-z0-9!#$%&'*+/=?^_`{|}~-]+)*@"
                    r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}$", re.I)
ROLE = {
    "info", "sales", "contact", "contacts", "hello", "hi", "admin", "office", "support", "service", "services",
    "enquiries", "enquiry", "inquiries", "inquiry", "export", "import", "purchasing", "purchase", "procurement",
    "buying", "orders", "order", "marketing", "team", "mail", "post", "kontakt", "vertrieb", "einkauf",
    "bestellung", "contacto", "ventas", "compras", "commercial", "commerciale", "vendite", "acquisti", "ventes",
    "achats", "accueil", "bonjour", "welcome", "wholesale", "b2b", "trade", "customerservice", "care", "help",
    "noreply", "no-reply", "press", "media", "jobs", "careers", "hr", "privacy", "legal", "accounts", "billing",
}
FREE = {
    "gmail.com", "googlemail.com", "outlook.com", "hotmail.com", "hotmail.co.uk", "hotmail.fr", "hotmail.it",
    "hotmail.es", "live.com", "live.fr", "live.co.uk", "msn.com", "yahoo.com", "yahoo.co.uk", "yahoo.fr",
    "yahoo.es", "yahoo.it", "yahoo.de", "ymail.com", "icloud.com", "me.com", "mac.com", "aol.com", "proton.me",
    "protonmail.com", "gmx.de", "gmx.net", "gmx.com", "gmx.at", "web.de", "t-online.de", "orange.fr",
    "wanadoo.fr", "free.fr", "laposte.net", "sfr.fr", "libero.it", "virgilio.it", "tiscali.it", "alice.it",
    "mail.ru", "yandex.ru", "yandex.com", "qq.com", "163.com", "126.com", "sina.com", "naver.com", "daum.net",
    "hanmail.net", "rediffmail.com", "uol.com.br", "bol.com.br", "terra.com.br", "seznam.cz", "wp.pl", "o2.pl",
    "interia.pl", "bigpond.com", "optusnet.com.au", "shaw.ca", "rogers.com", "comcast.net", "att.net",
    "verizon.net", "sbcglobal.net", "zoho.com",
}
DISPOSABLE = {"mailinator.com", "guerrillamail.com", "10minutemail.com", "tempmail.com", "temp-mail.org",
              "yopmail.com", "trashmail.com", "getnada.com", "sharklasers.com", "dispostable.com", "maildrop.cc"}
DOH = ["https://dns.google/resolve?name={n}&type={t}", "https://cloudflare-dns.com/dns-query?name={n}&type={t}"]


class DNSFail(Exception):
    pass


def doh(name: str, rtype: str):
    """返回 (记录列表, 域名是否不存在)。"""
    last = None
    for tpl in DOH:
        url = tpl.format(n=urllib.parse.quote(name), t=rtype)
        try:
            req = urllib.request.Request(url, headers={"accept": "application/dns-json"})
            with urllib.request.urlopen(req, timeout=8) as r:
                d = json.loads(r.read().decode())
            if d.get("Status") == 3:
                return [], True
            return [a["data"] for a in d.get("Answer", []) if a.get("type") in (15, 1, 28)], False
        except Exception as e:  # 换下一个
            last = e
    raise DNSFail(str(last))


def nslookup_mx(name: str):
    if not shutil.which("nslookup"):
        raise DNSFail("本机没有 nslookup")
    try:
        p = subprocess.run(["nslookup", "-type=mx", name], capture_output=True, text=True, timeout=10)
    except Exception as e:
        raise DNSFail(str(e))
    txt = p.stdout + p.stderr
    if re.search(r"NXDOMAIN|can't find|Non-existent domain", txt, re.I):
        return [], True
    mx = re.findall(r"mail exchanger = (?:\d+ )?(\S+)", txt)
    if not mx and re.search(r"timed out|no servers could be reached|connection refused", txt, re.I):
        raise DNSFail("本机 DNS 无法访问")
    return mx, False


def lookup(domain: str):
    try:
        mx, nx = doh(domain, "MX")
        if nx or mx:
            return mx, nx, [], "doh"
        a, _ = doh(domain, "A")
        return [], False, a, "doh"
    except DNSFail:
        mx, nx = nslookup_mx(domain)
        return mx, nx, [], "nslookup"


def check(email: str, company_domain: str | None):
    e = email.strip().lower()
    r = {"email": e}
    if not SYNTAX.match(e):
        r.update(status="invalid", reason="格式不对")
        return r
    local, dom = e.split("@", 1)
    r["role"] = local in ROLE
    r["free_provider"] = dom in FREE
    r["disposable"] = dom in DISPOSABLE
    if company_domain:
        try:
            r["matches_company"] = registrable(dom) == registrable(host_of(company_domain))
        except ValueError:
            r["matches_company"] = None
    if r["disposable"]:
        r.update(status="invalid", reason="一次性邮箱")
        return r
    try:
        mx, nx, a, via = lookup(dom)
    except DNSFail as ex:
        r.update(status="unknown", reason=f"DNS 查询失败，网络可能受限：{ex}")
        return r
    r["dns_via"] = via
    if nx:
        r.update(status="invalid", reason="域名不存在")
    elif mx:
        r.update(status="mx_ok", mx=sorted((m.rstrip(".") for m in mx), key=lambda m: int(m.split()[0]) if m.split()[0].isdigit() else 99)[:3],
                 reason="域名能收信；没有连接邮件服务器，不能证明这个具体邮箱存在")
    elif a:
        r.update(status="risky", reason="没有 MX 记录，只有网站解析，收信可能不稳定")
    else:
        r.update(status="invalid", reason="域名没有收信记录")
    if r.get("free_provider") and company_domain and r.get("matches_company") is False:
        r["note"] = "免费邮箱：小公司老板常用，可以保留，但要确认确实是这家公司的人"
    return r


def main():
    ap = argparse.ArgumentParser(description="检查邮箱能不能用（不发信）")
    ap.add_argument("emails", nargs="+")
    ap.add_argument("--company-domain")
    a = ap.parse_args()
    res = [check(x, a.company_domain) for x in a.emails]
    print(json.dumps({"results": res,
                      "next": "把 status 用 db.py set-email-status 记下来。mx_ok 只说明域名能收信：官网/公开页上找到的邮箱可以直接用；查询工具找到或推出来的邮箱，要用验证服务查到 valid（或 accept_all）才能发"},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
