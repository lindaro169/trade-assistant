#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""抓取公司官网公开的联系方式，每一条都带来源页面。只用 Python 标准库。

用法：
  python3 fetch_contacts.py https://example.com             只读首页
  python3 fetch_contacts.py https://example.com --follow    再读联系、关于、法律声明、批发等页面（默认共 5 页）
  python3 fetch_contacts.py --file page.html --base https://example.com   读本地保存的网页

输出 JSON。网站拒绝访问或需要执行 JS 才有内容时会如实报错，这时改用浏览器或宿主自带的读网页工具。
"""
from __future__ import annotations

import argparse
import gzip
import html
import json
import re
import sys
import urllib.error
import urllib.request
import zlib
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, unquote, urljoin, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
from db import host_of, registrable  # noqa: E402

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
# 值得继续读的页面：联系、关于、法律声明（欧洲网站常有公司注册信息和邮箱）、批发与经销
PAGE_HINTS = re.compile(
    r"contact|kontakt|contacto|contato|contatti|nous-contacter|about|a-propos|qui-sommes|uber-uns|ueber-uns|"
    r"chi-siamo|sobre|quienes|our-story|team|equipe|impressum|imprint|legal|mentions|aviso-legal|note-legali|"
    r"wholesale|b2b|trade|distribut|dealer|reseller|stockist|retailer|partner|grossiste|revendeur|haendler|"
    r"h%c3%a4ndler|händler|mayorista|ingrosso|atacado|revenda|"
    r"supplier|vendor|lieferant|fournisseur|proveedor|fornitor|fornecedor|leverancier|leverant|"
    r"purchas|procure|einkauf|achat|compras|acquisti|inkoop|sourcing", re.I)
# 采购类邮箱前缀（开发信首选）
PURCHASE_LOCALS = re.compile(
    r"^(purchas\w*|procure\w*|buy\w*|sourcing|supplier\w*|vendor\w*|category|merchandis\w*|einkauf\w*|"
    r"lieferant\w*|beschaffung|achat\w*|approvisionnement|fournisseur\w*|compras?|proveedor\w*|acquist\w*|"
    r"fornitor\w*|inkoop|leverancier\w*|ink[oö]p|innkj[oø]p|indk[oø]b|hankinta|zakupy|zaopatrzenie|nakup)$", re.I)
GENERAL_LOCALS = {"info", "contact", "contacts", "hello", "hi", "office", "mail", "post", "kontakt", "contacto",
                  "accueil", "bonjour", "welcome", "enquiries", "enquiry", "inquiries", "inquiry", "admin", "reception",
                  "zentrale", "bureau", "wholesale", "b2b", "trade", "import"}
NO_OUTREACH_LOCALS = {"noreply", "no-reply", "press", "media", "jobs", "careers", "hr", "privacy", "dpo", "legal",
                      "accounts", "billing", "support", "customerservice", "kundenservice", "serviceclient", "care",
                      "help", "customercare", "atendimento", "contabilidad", "webshop", "shop", "store", "onlineshop"}


def email_kind(local: str) -> str:
    l = local.lower()
    base = re.split(r"[.\-_+]", l)[0]
    if PURCHASE_LOCALS.match(l) or PURCHASE_LOCALS.match(base):
        return "purchasing"
    if l in NO_OUTREACH_LOCALS or base in NO_OUTREACH_LOCALS:
        return "not_for_outreach"
    if l in GENERAL_LOCALS or base in GENERAL_LOCALS:
        return "general"
    if l in ROLE_LOCALS or base in ROLE_LOCALS:
        return "other_role"
    return "personal"
SKIP_EXT = re.compile(r"\.(png|jpe?g|gif|svg|webp|ico|css|js|pdf|zip|mp4|woff2?)$", re.I)
BAD_EMAIL_DOMAINS = {"example.com", "domain.com", "email.com", "yourdomain.com", "sentry.io", "wixpress.com",
                     "sentry-next.wixpress.com", "godaddy.com", "mysite.com", "company.com"}
ROLE_LOCALS = {
    "info", "sales", "contact", "contacts", "hello", "hi", "admin", "office", "support", "service", "services",
    "enquiries", "enquiry", "inquiries", "inquiry", "export", "import", "purchasing", "purchase", "procurement",
    "buying", "orders", "order", "marketing", "team", "mail", "post", "kontakt", "vertrieb", "einkauf",
    "bestellung", "contacto", "ventas", "compras", "commercial", "commerciale", "vendite", "acquisti", "ventes",
    "achats", "accueil", "bonjour", "welcome", "wholesale", "b2b", "trade", "customerservice", "care", "help",
    "noreply", "no-reply", "press", "media", "jobs", "careers", "hr", "privacy", "dpo", "legal", "accounts", "billing",
    "webshop", "shop", "store", "onlineshop", "online", "reception", "sekretariat", "zentrale", "verkauf", "bureau",
    "administration", "amministrazione", "contabilidad", "customercare", "kundenservice", "serviceclient", "atendimento",
}
EMAIL_RE = re.compile(r"[a-z0-9][a-z0-9._%+'-]*@[a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,24}", re.I)
PHONE_TEXT_RE = re.compile(r"\+\s?\d[\d\s().\-/]{6,}\d")
# 公司在这些平台上开店，是判断客户类型的信号（Faire、Ankorstore 是批发平台）
MARKETPLACES = {"faire": "faire.com", "ankorstore": "ankorstore.com", "etsy": "etsy.com", "amazon": "amazon.",
                "ebay": "ebay.", "notonthehighstreet": "notonthehighstreet.com", "wayfair": "wayfair.",
                "zalando": "zalando.", "bol": "bol.com", "cdiscount": "cdiscount.com", "otto": "otto.de",
                "mercadolibre": "mercadolibre.", "mercadolivre": "mercadolivre.", "allegro": "allegro.pl",
                "alibaba": "alibaba.com", "tiktokshop": "shop.tiktok.com"}
SOCIAL_HOSTS = {"linkedin": "linkedin.com", "facebook": "facebook.com", "instagram": "instagram.com",
                "x": ("twitter.com", "x.com"), "youtube": "youtube.com", "tiktok": "tiktok.com",
                "pinterest": "pinterest."}
PLATFORM_MARKERS = [("shopify", r"cdn\.shopify\.com|Shopify\.theme"), ("woocommerce", r"woocommerce"),
                    ("wordpress", r"wp-content|wp-includes"), ("wix", r"wixstatic\.com|wix\.com"),
                    ("squarespace", r"squarespace"), ("magento", r"Magento|/static/version\d+/frontend"),
                    ("prestashop", r"prestashop"), ("bigcommerce", r"bigcommerce"), ("webflow", r"webflow"),
                    ("shopware", r"shopware"), ("jimdo", r"jimdo")]


class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links: list[tuple[str, str]] = []
        self.text: list[str] = []
        self.cf: list[str] = []
        self.title = ""
        self.lang = None
        self.desc = None
        self._skip = 0
        self._in_title = False
        self._a_href = None
        self._a_text: list[str] = []
        self.ld: list[str] = []
        self._in_ld = False

    def handle_starttag(self, tag, attrs):
        d = dict(attrs)
        if tag == "script" and "ld+json" in (d.get("type") or "").lower():
            self._in_ld = True
        if tag in ("script", "style", "noscript", "svg"):
            self._skip += 1
        elif tag == "html" and d.get("lang"):
            self.lang = d["lang"]
        elif tag == "title":
            self._in_title = True
        elif tag == "meta" and (d.get("name") or "").lower() == "description":
            self.desc = d.get("content")
        elif tag == "a":
            self._a_href = d.get("href")
            self._a_text = []
        for k, v in d.items():
            if k == "data-cfemail" and v:
                self.cf.append(v)

    def handle_endtag(self, tag):
        if tag == "script":
            self._in_ld = False
        if tag in ("script", "style", "noscript", "svg") and self._skip:
            self._skip -= 1
        elif tag == "title":
            self._in_title = False
        elif tag == "a" and self._a_href is not None:
            self.links.append((self._a_href, " ".join(self._a_text).strip()))
            self._a_href = None

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        if self._in_ld:
            self.ld.append(data)
        if self._skip:
            return
        self.text.append(data)
        if self._a_href is not None:
            self._a_text.append(data.strip())


def decode_cfemail(h: str):
    try:
        key = int(h[:2], 16)
        return "".join(chr(int(h[i:i + 2], 16) ^ key) for i in range(2, len(h), 2))
    except ValueError:
        return None


def fetch(url: str, timeout: int = 20, max_bytes: int = 4_000_000):
    req = urllib.request.Request(url, headers={
        "User-Agent": UA, "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
        "Accept-Language": "en,*;q=0.5", "Accept-Encoding": "gzip, deflate"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read(max_bytes)
        enc = (r.headers.get("Content-Encoding") or "").lower()
        if enc == "gzip":
            raw = gzip.decompress(raw)
        elif enc == "deflate":
            try:
                raw = zlib.decompress(raw)
            except zlib.error:
                raw = zlib.decompress(raw, -zlib.MAX_WBITS)
        ctype = r.headers.get("Content-Type") or ""
        charset = r.headers.get_content_charset()
        if not charset:
            m = re.search(rb'<meta[^>]+charset=["\']?([\w-]+)', raw[:4000], re.I)
            charset = m.group(1).decode() if m else "utf-8"
        try:
            text = raw.decode(charset, errors="replace")
        except LookupError:
            text = raw.decode("utf-8", errors="replace")
        return r.geturl(), r.status, ctype, text


def deobfuscate(t: str) -> str:
    t = re.sub(r"\s*[\[\(\{]\s*(?:at|@)\s*[\]\)\}]\s*", "@", t, flags=re.I)
    t = re.sub(r"\s*[\[\(\{]\s*(?:dot|\.)\s*[\]\)\}]\s*", ".", t, flags=re.I)
    return t


TRUNK0_CC = ("353", "358", "234", "254", "971", "966", "44", "33", "49", "31", "32", "41", "43", "61", "64", "27",
             "46", "47", "45", "90", "91", "86", "81", "82", "62", "66", "84", "63", "60", "20")


def clean_phone(s: str):
    s = re.sub(r"\(\s*0\s*\)", "", s.strip())  # +33 (0)6 … 的 (0) 是国内拨号前缀，国际格式要去掉
    plus = s.startswith("+")
    digits = re.sub(r"\D", "", s)
    if not 7 <= len(digits) <= 15:
        return None
    if plus:  # "+44 01403…" 这类写法：国际格式里要去掉国内长途前缀 0（意大利 +39 等保留 0 的国家除外）
        for cc in TRUNK0_CC:
            if digits.startswith(cc + "0") and len(digits) - len(cc) >= 9:
                digits = cc + digits[len(cc) + 1:]
                break
    return ("+" if plus else "") + digits


class Result:
    def __init__(self, site_reg: str):
        self.reg = site_reg
        self.emails: dict[str, set] = {}
        self.phones: dict[str, set] = {}
        self.whatsapp: dict[str, set] = {}
        self.socials: dict[str, dict] = {}
        self.marketplaces: dict[str, dict] = {}
        self.candidates: dict[str, str] = {}

    def add(self, bucket, key, src):
        bucket.setdefault(key, set()).add(src)

    def email(self, e: str, src: str):
        e = unquote(e).strip().strip(".").lower()
        e = e.split("?")[0]
        if not EMAIL_RE.fullmatch(e) or SKIP_EXT.search(e):
            return
        dom = e.split("@", 1)[1]
        if dom in BAD_EMAIL_DOMAINS or re.search(r"\d+x\.", e):
            return
        self.add(self.emails, e, src)


def parse_page(res: Result, url: str, body: str, meta: dict):
    p = Page()
    try:
        p.feed(body)
    except Exception:  # 残缺的 HTML 也尽量读
        pass
    if not meta.get("title"):
        meta["title"] = re.sub(r"\s+", " ", p.title).strip() or None
        meta["description"] = p.desc
        meta["lang"] = p.lang
        meta["platform"] = [n for n, pat in PLATFORM_MARKERS if re.search(pat, body, re.I)]
    # 结构化数据（schema.org JSON-LD）里常写着公司邮箱和电话，页面上却不显示
    ld = " ".join(p.ld)
    for e in re.findall(r'"email"\s*:\s*"([^"]+)"', ld):
        res.email(e.replace("mailto:", ""), url)
    for t in re.findall(r'"telephone"\s*:\s*"([^"]+)"', ld):
        ph = clean_phone(t)
        if ph and ph.startswith("+"):
            res.add(res.phones, ph, url)
    for h in p.cf:
        e = decode_cfemail(h)
        if e:
            res.email(e, url)
    for href, text in p.links:
        if not href:
            continue
        h = href.strip()
        low = h.lower()
        if low.startswith("mailto:"):
            for e in re.split(r"[,;]", h[7:]):
                res.email(e, url)
            continue
        if low.startswith("tel:"):
            ph = clean_phone(unquote(h[4:]))
            if ph:
                res.add(res.phones, ph, url)
            continue
        absu = urljoin(url, h)
        pu = urlparse(absu)
        host = (pu.hostname or "").lower()
        if "wa.me" in host or "whatsapp.com" in host or low.startswith("whatsapp:"):
            num = None
            if "wa.me" in host:
                num = pu.path.strip("/").split("/")[0]
            else:
                num = (parse_qs(pu.query).get("phone") or [None])[0]
            ph = clean_phone("+" + re.sub(r"\D", "", num)) if num and re.sub(r"\D", "", num) else None
            res.add(res.whatsapp, ph or absu, url)
            continue
        if "wa.link" in host:
            res.add(res.whatsapp, absu, url)
            continue
        mk = next((n for n, d in MARKETPLACES.items()
                   if (d.endswith(".") and (host.startswith(d) or ("." + d) in host)) or host == d or host.endswith("." + d)), None)
        if mk:
            res.marketplaces.setdefault(mk, {}).setdefault(absu.split("?")[0].rstrip("/"), url)
            continue
        for net, hosts in SOCIAL_HOSTS.items():
            hs = hosts if isinstance(hosts, tuple) else (hosts,)
            if any(host == x or host.endswith("." + x) or (x.endswith(".") and x in host) for x in hs):
                if pu.path.strip("/") and not re.search(r"/(sharer|share|intent|plugins|dialog)", pu.path):
                    res.socials.setdefault(net, {}).setdefault(absu.split("?")[0].rstrip("/"), url)
                break
        else:
            if pu.scheme in ("http", "https") and host:
                try:
                    same = registrable(host_of(host)) == res.reg
                except ValueError:
                    same = False
                if same and not SKIP_EXT.search(pu.path) and (PAGE_HINTS.search(pu.path) or PAGE_HINTS.search(text or "")):
                    key = f"{pu.scheme}://{host}{pu.path}".rstrip("/")
                    if key not in res.candidates and key.rstrip("/") != url.rstrip("/"):
                        res.candidates[key] = (text or "")[:60]
    visible = deobfuscate(html.unescape(" ".join(p.text)))
    for e in EMAIL_RE.findall(visible):
        res.email(e, url)
    for m in PHONE_TEXT_RE.findall(visible):
        ph = clean_phone(m)
        if ph:
            res.add(res.phones, ph, url)


def main():
    ap = argparse.ArgumentParser(description="抓取公司官网公开的联系方式")
    ap.add_argument("url", nargs="?")
    ap.add_argument("--follow", action="store_true", help="继续读联系、关于、法律声明、批发等页面")
    ap.add_argument("--max-pages", type=int, default=5)
    ap.add_argument("--timeout", type=int, default=20)
    ap.add_argument("--file", help="本地 HTML 文件")
    ap.add_argument("--base", help="配合 --file：这个网页原本的网址")
    a = ap.parse_args()
    start = a.base or a.url
    if not start:
        ap.error("需要网址，或 --file 加 --base")
    if not re.match(r"^https?://", start, re.I):
        start = "https://" + start
    try:
        reg = registrable(host_of(start))
    except ValueError as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False))
        sys.exit(1)
    res = Result(reg)
    meta: dict = {}
    pages = []
    queue = [start]
    if a.file:
        body = Path(a.file).read_text(encoding="utf-8", errors="replace")
        parse_page(res, start, body, meta)
        pages.append({"url": start, "status": "file"})
        queue = []
    seen = set()
    while queue and len(pages) < a.max_pages:
        u = queue.pop(0)
        if u in seen:
            continue
        seen.add(u)
        try:
            final, status, ctype, body = fetch(u, a.timeout)
            if "html" not in ctype.lower() and "<html" not in body[:2000].lower():
                pages.append({"url": u, "status": status, "error": f"不是网页（{ctype}）"})
                continue
            parse_page(res, final, body, meta)
            pages.append({"url": final, "status": status})
        except urllib.error.HTTPError as e:
            pages.append({"url": u, "status": e.code, "error": "网站拒绝访问" if e.code in (401, 403, 429) else str(e)})
        except Exception as e:  # 网络、证书、超时
            pages.append({"url": u, "status": None, "error": f"{type(e).__name__}: {e}"})
        if a.follow and len(pages) == 1 and not queue:
            queue = list(res.candidates)[: a.max_pages - 1]
    if a.file and a.follow:
        pages.append({"note": "--file 模式不会继续抓取其他页面"})

    def pack(bucket):
        return [{"value": k, "sources": sorted(v)} for k, v in bucket.items()]

    emails = []
    for e, srcs in res.emails.items():
        local, dom = e.split("@", 1)
        try:
            same = registrable(dom) == reg
        except ValueError:
            same = False
        kind = email_kind(local)
        emails.append({"email": e, "same_domain": same, "role": local in ROLE_LOCALS, "kind": kind, "sources": sorted(srcs)})
    order = {"purchasing": 0, "personal": 1, "general": 2, "other_role": 3, "not_for_outreach": 4}
    emails.sort(key=lambda x: (not x["same_domain"], order[x["kind"]], x["email"]))
    usable = [x for x in emails if x["same_domain"] and x["kind"] != "not_for_outreach"]
    best = usable[0]["email"] if usable else None
    ok_pages = [p for p in pages if p.get("status") and not p.get("error")]
    notes = []
    if not ok_pages:
        notes.append("一个页面都没读到。网站可能拦截脚本访问或需要执行 JS，请改用浏览器或宿主的读网页工具。")
    elif not emails:
        notes.append("页面源代码里没有邮箱。很多网站的邮箱是 JS 加载的：用浏览器打开 candidate_pages 里的联系/法律声明页再看一次；"
                     "仍没有就按 contact-finder 的 email-ladder.md 往下走。" + ("" if a.follow else "也可以先加 --follow 再跑一次。"))
    if emails and not any(x["kind"] == "purchasing" for x in emails):
        notes.append("没读到采购类邮箱（purchasing@、einkauf@ 这类）。再试：看 candidate_pages 里的供应商/采购页；"
                     "搜索引擎搜 \"@域名\" 加 purchasing / buyer / einkauf / achats；都没有再用通用邮箱，信里请对方转交采购。")
    notes.append("kind 说明：purchasing 采购类（首选）、personal 个人邮箱（看页面上的职位再用）、general 通用邮箱、"
                 "other_role 其他部门、not_for_outreach 客服/招聘/财务等不要发开发信。")
    notes.append("入库时用 add-contact，--source-url 填该条的来源页；不要按姓名规则拼邮箱，也不要自己拼 purchasing@ 这类地址。")
    print(json.dumps({
        "site": start, "domain": reg, **meta, "pages": pages,
        "best_for_outreach": best, "emails": emails, "phones": pack(res.phones), "whatsapp": pack(res.whatsapp),
        "socials": {k: [{"url": u, "source": s} for u, s in v.items()] for k, v in res.socials.items()},
        "marketplaces": {k: [{"url": u, "source": s} for u, s in v.items()] for k, v in res.marketplaces.items()},
        "candidate_pages": [{"url": u, "text": t} for u, t in list(res.candidates.items())[:12]],
        "notes": notes,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
