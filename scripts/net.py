# -*- coding: utf-8 -*-
"""共用的联网小工具：GET/POST JSON 和网页，失败时返回清楚的错误，不编结果。只用标准库。"""
from __future__ import annotations

import gzip
import json
import time
import re
import urllib.error
import urllib.parse
import urllib.request
import zlib

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"


class NetError(Exception):
    pass


def _read(r, max_bytes=8_000_000):
    raw = r.read(max_bytes)
    enc = (r.headers.get("Content-Encoding") or "").lower()
    if enc == "gzip":
        raw = gzip.decompress(raw)
    elif enc == "deflate":
        try:
            raw = zlib.decompress(raw)
        except zlib.error:
            raw = zlib.decompress(raw, -zlib.MAX_WBITS)
    charset = r.headers.get_content_charset() or "utf-8"
    try:
        return raw.decode(charset, errors="replace")
    except LookupError:
        return raw.decode("utf-8", errors="replace")


def get(url, params=None, headers=None, timeout=20, data=None):
    if params:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    h = {"User-Agent": UA, "Accept": "application/json, text/html;q=0.9, */*;q=0.5", "Accept-Encoding": "gzip, deflate"}
    h.update(headers or {})
    body = json.dumps(data).encode() if isinstance(data, (dict, list)) else data
    if isinstance(data, (dict, list)):
        h["Content-Type"] = "application/json"
    last = None
    for attempt in range(2):  # 连接被重置、超时、429/5xx 这类偶发错误自动重试一次
        if attempt:
            time.sleep(3)
        req = urllib.request.Request(url, headers=h, data=body)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.status, _read(r), r.geturl()
        except urllib.error.HTTPError as e:
            try:
                txt = _read(e)
            except Exception:
                txt = ""
            last = NetError(f"HTTP {e.code}：{txt[:200]}")
            if e.code not in (429, 500, 502, 503, 504):
                raise last
        except Exception as e:  # 网络、证书、超时
            last = NetError(f"{type(e).__name__}: {e}")
    raise last


def get_json(url, params=None, headers=None, timeout=20, data=None):
    status, txt, final = get(url, params, headers, timeout, data)
    txt = txt.strip()
    m = re.match(r"^[\w$]+\((.*)\)\s*;?$", txt, re.S)  # JSONP
    if m:
        txt = m.group(1)
    try:
        return json.loads(txt)
    except json.JSONDecodeError:
        raise NetError(f"返回的不是 JSON：{txt[:150]}")


def visible_text(html: str) -> str:
    html = re.sub(r"(?is)<(script|style|noscript|svg|template)[^>]*>.*?</\1>", " ", html)
    html = re.sub(r"(?is)<!--.*?-->", " ", html)
    html = re.sub(r"(?i)<br\s*/?>|</(p|div|li|h\d|tr|section|article)>", "\n", html)
    txt = re.sub(r"<[^>]+>", " ", html)
    import html as _h
    txt = _h.unescape(txt)
    lines = [re.sub(r"\s+", " ", x).strip() for x in txt.splitlines()]
    return "\n".join(x for x in lines if len(x) > 1)
