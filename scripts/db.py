#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""外贸技能包的共用客户库。只用 Python 标准库（3.8 及以上）。

数据目录：环境变量 TRADE_DATA_DIR；未设置时为 ~/trade-data。目录结构见 references/file-map.md。
用法：python3 db.py <命令> [参数]；python3 db.py -h 查看全部命令。
写入和查询命令输出 JSON；today、status、weekly 默认输出中文文本，加 --json 输出 JSON。
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os
import re
import sqlite3
import sys
import unicodedata
from pathlib import Path

CACHE_DAYS = 90       # 查到并验证过的邮箱/电话缓存天数
EXHAUSTED_BELOW = 3   # 一个 Search Pass 单次新增有效客户少于这个数，标记为枯竭

# 状态：代码 -> (中文, 下一步, 停留超过几天提醒)。与 references/states.md 保持一致
STAGES = {
    "new": ("新发现", "contact-finder 找采购决策人的邮箱，没有就用采购类公司邮箱", 7),
    "contact_found": ("已找到联系人", "写首封前的轻调研：记一条对方的具体事实做切入点", 3),
    "researched": ("已调研", "outreach 写首封开发信", 3),
    "drafted": ("草稿已写", "你核对后亲自发送，发完告诉我", 2),
    "contacted": ("已联系", "到期没回复：outreach 写跟进信", 4),
    "replied": ("已回复", "outreach 当天先回（图片、参考价、问要哪几款、多少量、发到哪国）→ company-research 深度调研 + deal-guard 背调，按回复分级", 1),
    "checked": ("已背调", "supply-and-price 按客户情况算价 → 你定价、正式报价", 2),
    "quoted": ("已报价", "outreach 跟进报价；寄样或开形式发票（PI）前，deal-guard 做收款核对", 5),
    "sample": ("样品已寄出", "outreach 跟进样品反馈", 10),
    "negotiating": ("谈判中", "outreach 议价 → deal-guard 收款核对 → 形式发票（PI）→ 你签字", 7),
    "won": ("已签单", "supply-and-price 跟单", 7),
    "production": ("生产中", "supply-and-price 验货", 7),
    "shipped": ("已发货", "deal-guard 单证、收尾款", 14),
    "closed": ("已收款", "customer-care 维护、问复购", 30),
    "repeat": ("复购客户", "customer-care 维护", 60),
    "nurture": ("培育中", "customer-care：约 90 天联系一次，每次要带新东西（新款、新一季价目表）", 90),
    "lost": ("丢失", "无。记下原因", None),
    "not_fit": ("不合适", "无", None),
}
MAIN_PATH = ["new", "contact_found", "researched", "drafted", "contacted", "replied", "checked", "quoted",
             "sample", "negotiating", "won", "production", "shipped", "closed", "repeat"]
DEAD = {"lost", "not_fit"}
VERDICTS = {"yes": "是", "no": "否", "maybe": "不确定"}
RELATIONS = {"prospect": "潜在客户", "existing_customer": "老客户", "agent": "代理/经销商",
             "competitor": "竞品", "do_not_contact": "勿联系"}
EMAIL_STATUS = {"valid": "邮箱级有效", "accept_all": "全收型（无法确认具体邮箱）", "mx_ok": "域名能收信（未做邮箱级验证）",
                "risky": "有风险", "invalid": "无效", "unknown": "未检查"}
SOURCE_TYPES = {"public_page": "网页公开", "tool_found": "工具查到", "tool_derived": "按格式推导",
                "generic_inbox": "公司通用邮箱"}
ROLE_FIT = {"decision": "决策人", "influencer": "可能影响", "referral": "转介", "generic": "通用邮箱"}
EMAIL_RE = re.compile(r"[a-z0-9._%+'-]+@[a-z0-9.-]+\.[a-z]{2,}", re.I)
DEFAULT_WEIGHTS = {"product_fit": 0.35, "capability_fit": 0.30, "contactability": 0.20, "trigger_signal": 0.15}
DEFAULT_GRADES = {"S": 80, "A": 65, "B": 50, "C": 0}

MULTI_SUFFIXES = {
    "co.uk", "org.uk", "me.uk", "ltd.uk", "plc.uk", "ac.uk", "gov.uk", "com.au", "net.au", "org.au", "co.nz",
    "org.nz", "co.za", "com.br", "net.br", "com.mx", "com.ar", "com.co", "com.pe", "com.ec", "com.uy", "com.ve",
    "co.jp", "ne.jp", "or.jp", "co.kr", "or.kr", "com.cn", "net.cn", "com.hk", "com.tw", "com.sg", "com.my",
    "com.ph", "com.vn", "co.th", "co.in", "net.in", "co.id", "com.pk", "com.bd", "com.tr", "com.sa", "com.eg",
    "co.il", "com.ng", "co.ke", "com.gh", "com.pl", "com.ua", "co.at", "or.at", "com.gr", "com.cy", "com.mt",
}
SUBDOMAIN_PLATFORMS = {
    "myshopify.com", "wixsite.com", "blogspot.com", "wordpress.com", "business.site", "square.site", "weebly.com",
    "webflow.io", "carrd.co", "github.io", "netlify.app", "vercel.app", "pages.dev", "godaddysites.com",
    "jimdosite.com", "mystrikingly.com",
}
PLATFORM_LABELS = {
    "amazon", "ebay", "etsy", "alibaba", "aliexpress", "1688", "made-in-china", "globalsources", "dhgate",
    "indiamart", "tradeindia", "tradekey", "ec21", "exporthub", "hktdc", "walmart", "temu", "shein", "wish",
    "rakuten", "mercadolibre", "mercadolivre", "allegro", "cdiscount", "zalando", "facebook", "instagram",
    "linkedin", "twitter", "youtube", "tiktok", "pinterest", "wikipedia", "reddit", "quora", "medium", "yelp",
    "yellowpages", "europages", "kompass", "thomasnet", "zoominfo", "crunchbase", "dnb", "opencorporates",
    "trustpilot", "google", "bing", "yahoo", "importyeti", "panjiva", "volza", "manta", "bbb", "pagesjaunes",
    "gelbeseiten", "paginasamarillas", "paginegialle", "societe", "pappers", "infogreffe", "northdata",
    "houzz", "thumbtack", "faire", "ankorstore",
}
PLATFORM_DOMAINS = {"x.com", "t.co", "bit.ly", "goo.gl", "wa.me", "linktr.ee", "company-information.service.gov.uk"}


# ---------------------------------------------------------------- 基础
CONFIG_PATH = Path.home() / ".trade-assistant.json"

HANDLE_ALIASES = {
    "whatsapp:": "wa:", "wa:": "wa:",
    "instagram:": "ig:", "ig:": "ig:",
    "facebook:": "fb:", "fb:": "fb:",
    "gmaps:": "gmaps:", "maps:": "gmaps:",
    "phone:": "phone:", "tel:": "phone:",
    "wechat:": "wechat:", "line:": "line:", "manual:": "manual:",
}

COUNTRY_TZ = {
    "uk": ("Europe/London", "北京时间 16:00–18:00"), "gb": ("Europe/London", "北京时间 16:00–18:00"),
    "united kingdom": ("Europe/London", "北京时间 16:00–18:00"), "英国": ("Europe/London", "北京时间 16:00–18:00"),
    "de": ("Europe/Berlin", "北京时间 15:00–17:00"), "germany": ("Europe/Berlin", "北京时间 15:00–17:00"), "德国": ("Europe/Berlin", "北京时间 15:00–17:00"),
    "fr": ("Europe/Paris", "北京时间 15:00–17:00"), "france": ("Europe/Paris", "北京时间 15:00–17:00"), "法国": ("Europe/Paris", "北京时间 15:00–17:00"),
    "nl": ("Europe/Amsterdam", "北京时间 15:00–17:00"), "netherlands": ("Europe/Amsterdam", "北京时间 15:00–17:00"), "荷兰": ("Europe/Amsterdam", "北京时间 15:00–17:00"),
    "it": ("Europe/Rome", "北京时间 15:00–17:00"), "italy": ("Europe/Rome", "北京时间 15:00–17:00"), "意大利": ("Europe/Rome", "北京时间 15:00–17:00"),
    "es": ("Europe/Madrid", "北京时间 15:00–17:00"), "spain": ("Europe/Madrid", "北京时间 15:00–17:00"), "西班牙": ("Europe/Madrid", "北京时间 15:00–17:00"),
    "pl": ("Europe/Warsaw", "北京时间 15:00–17:00"), "poland": ("Europe/Warsaw", "北京时间 15:00–17:00"), "波兰": ("Europe/Warsaw", "北京时间 15:00–17:00"),
    "us": ("America/New_York", "北京时间 21:00–23:00（美东）/ 次日 0:00–2:00（美西）"), "usa": ("America/New_York", "北京时间 21:00–23:00"), "美国": ("America/New_York", "北京时间 21:00–23:00"),
    "ca": ("America/Toronto", "北京时间 21:00–23:00"), "canada": ("America/Toronto", "北京时间 21:00–23:00"), "加拿大": ("America/Toronto", "北京时间 21:00–23:00"),
    "au": ("Australia/Sydney", "北京时间 07:30–09:30"), "australia": ("Australia/Sydney", "北京时间 07:30–09:30"), "澳大利亚": ("Australia/Sydney", "北京时间 07:30–09:30"), "澳洲": ("Australia/Sydney", "北京时间 07:30–09:30"),
    "nz": ("Pacific/Auckland", "北京时间 06:00–08:00"), "新西兰": ("Pacific/Auckland", "北京时间 06:00–08:00"),
    "ae": ("Asia/Dubai", "北京时间 13:00–15:00"), "uae": ("Asia/Dubai", "北京时间 13:00–15:00"), "阿联酋": ("Asia/Dubai", "北京时间 13:00–15:00"),
    "sa": ("Asia/Riyadh", "北京时间 14:00–16:00"), "沙特": ("Asia/Riyadh", "北京时间 14:00–16:00"),
    "sg": ("Asia/Singapore", "北京时间 09:00–11:00"), "新加坡": ("Asia/Singapore", "北京时间 09:00–11:00"),
    "jp": ("Asia/Tokyo", "北京时间 08:30–10:30"), "日本": ("Asia/Tokyo", "北京时间 08:30–10:30"),
    "br": ("America/Sao_Paulo", "北京时间 20:00–22:00"), "巴西": ("America/Sao_Paulo", "北京时间 20:00–22:00"),
    "mx": ("America/Mexico_City", "北京时间 22:00–24:00"), "墨西哥": ("America/Mexico_City", "北京时间 22:00–24:00"),
}


def infer_timezone(country: str | None) -> str | None:
    if not country:
        return None
    hit = COUNTRY_TZ.get(country.strip().lower())
    return hit[0] if hit else None


def send_window_for(country: str | None, timezone: str | None = None) -> str | None:
    if country:
        hit = COUNTRY_TZ.get(country.strip().lower())
        if hit:
            return f"{hit[0]}｜建议 {hit[1]}"
    return timezone


def normalize_handle(raw: str) -> str | None:
    s = (raw or "").strip()
    low = s.lower()
    for prefix, norm in HANDLE_ALIASES.items():
        if low.startswith(prefix):
            rest = s[len(prefix):].strip()
            if not rest:
                raise ValueError(f"无官网标识不能为空：{raw}")
            if norm in ("wa:", "phone:"):
                rest = re.sub(r"[\s().-]+", "", rest)
            else:
                rest = rest.lstrip("@").lower()
            return f"{norm}{rest}"
    return None


def load_config() -> dict:
    try:
        if CONFIG_PATH.exists():
            return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    return {}


def save_config(cfg: dict) -> None:
    CONFIG_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def resolve_data_dir() -> tuple:
    """4 级数据目录寻址：1. TRADE_DATA_DIR 环境变量 -> 2. ~/.trade-assistant.json 配置 -> 3. 同级便携 trade-data -> 4. ~/trade-data"""
    env = (os.environ.get("TRADE_DATA_DIR") or "").strip()
    if env:
        return Path(env).expanduser(), "env:TRADE_DATA_DIR", None
    cfg = load_config()
    active = cfg.get("active")
    wss = cfg.get("workspaces") or {}
    if active and active in wss:
        return Path(wss[active]).expanduser(), "config:workspace", active
    if cfg.get("data_dir"):
        return Path(cfg["data_dir"]).expanduser(), "config:data_dir", "default"
    sibling = Path(__file__).resolve().parent.parent.parent / "trade-data"
    if (sibling / "customers.db").exists() or (sibling / "profile").exists():
        return sibling, "portable_sibling", "portable"
    return Path.home() / "trade-data", "default", "default"


def data_dir() -> Path:
    d, _, _ = resolve_data_dir()
    for sub in ("", "profile", "search", "market", "suppliers", "reports", "runs", "imports", "backups"):
        (d / sub).mkdir(parents=True, exist_ok=True)
    return d


def auto_backup(keep_days: int = 14, force: bool = False) -> str | None:
    """每天自动做一份 SQLite 在线快照到 backups/customers-YYYY-MM-DD.db，默认保留最近 14 份。"""
    d = data_dir()
    src_path = d / "customers.db"
    if not src_path.exists() or src_path.stat().st_size == 0:
        return None
    bdir = d / "backups"
    bdir.mkdir(parents=True, exist_ok=True)
    dst_path = bdir / f"customers-{today()}.db"
    if not force and dst_path.exists():
        return str(dst_path)
    src = sqlite3.connect(src_path)
    dst = sqlite3.connect(dst_path)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    snaps = sorted(bdir.glob("customers-*.db"), key=lambda p: p.name, reverse=True)
    for old in snaps[max(1, keep_days):]:
        try:
            old.unlink()
        except OSError:
            pass
    return str(dst_path)


def out(obj) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=2, default=str))


def die(msg: str, **extra) -> None:
    out({"error": msg, **extra})
    sys.exit(1)


def now() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


def today() -> str:
    return dt.date.today().isoformat()


def parse_date(s):
    if s is None:
        return None
    s = s.strip().lower()
    if s in ("", "clear", "none"):
        return ""
    if s == "today":
        return today()
    m = re.fullmatch(r"\+(\d+)d?", s)
    if m:
        return (dt.date.today() + dt.timedelta(days=int(m.group(1)))).isoformat()
    try:
        return dt.date.fromisoformat(s).isoformat()
    except ValueError:
        die(f"日期格式不对：{s}（用 YYYY-MM-DD、today，或 +3 表示三天后）")


def host_of(raw: str) -> str:
    s = (raw or "").strip().lower()
    if "@" in s and "://" not in s and "/" not in s:
        s = s.rsplit("@", 1)[1]
    s = re.sub(r"^[a-z][a-z0-9+.-]*://", "", s)
    s = re.split(r"[/?#]", s, maxsplit=1)[0]
    s = s.rsplit("@", 1)[-1].split(":")[0].strip(".")
    return s[4:] if s.startswith("www.") else s


def registrable(host: str) -> str:
    labels = [x for x in host.split(".") if x]
    if len(labels) < 2 or " " in host:
        raise ValueError(f"不是有效的网址或域名：{host or '（空）'}")
    last2 = ".".join(labels[-2:])
    if (last2 in MULTI_SUFFIXES or last2 in SUBDOMAIN_PLATFORMS) and len(labels) >= 3:
        return ".".join(labels[-3:])
    return last2


def is_platform(reg: str) -> bool:
    if reg in PLATFORM_DOMAINS:
        return True
    labels = reg.split(".")
    if ".".join(labels[-2:]) in SUBDOMAIN_PLATFORMS:
        return False
    return labels[0] in PLATFORM_LABELS


def platform_key(raw: str) -> str:
    s = re.sub(r"^[a-z][a-z0-9+.-]*://", "", (raw or "").strip().lower())
    s = re.split(r"[?#]", s, maxsplit=1)[0].rstrip("/")
    return s[4:] if s.startswith("www.") else s


def resolve_key(raw: str, force: bool = False):
    h = normalize_handle(raw)
    if h:
        return h, False
    reg = registrable(host_of(raw))
    plat = is_platform(reg)
    if plat and force:
        return platform_key(raw), True
    return reg, plat


def make_key(kind: str, name, domain: str) -> str:
    n = re.sub(r"\s+", " ", (name or "").strip().lower())
    h = normalize_handle(domain)
    dkey = h if h else registrable(host_of(domain))
    return f"{kind}|{n}|{dkey}"


# ---------------------------------------------------------------- 评分规则（读 profile/scout-rules.yaml，读不到用默认）
def scout_rules():
    weights, grades = dict(DEFAULT_WEIGHTS), dict(DEFAULT_GRADES)
    p = data_dir() / "profile" / "scout-rules.yaml"
    if p.exists():
        txt = p.read_text(encoding="utf-8")
        for k in list(weights):
            m = re.search(rf"^\s*{k}:\s*([0-9.]+)", txt, re.M)
            if m:
                weights[k] = float(m.group(1))
        for g in list(grades):
            m = re.search(rf"^\s*{g}:\s*\{{\s*min:\s*(\d+)", txt, re.M)
            if m:
                grades[g] = int(m.group(1))
    return weights, grades


def grade_of(score):
    if score is None:
        return None
    _, grades = scout_rules()
    for g in ("S", "A", "B", "C"):
        if score >= grades[g]:
            return g
    return "C"


FIT_DIMS = ("product_fit", "capability_fit")


def fit_of(detail: dict):
    """匹配分：只看产品匹配和采购能力匹配，决定 S/A/B/C（要不要、先给谁找联系人）。"""
    weights, _ = scout_rules()
    if not any(k in detail for k in FIT_DIMS):
        return None
    tw = sum(weights[k] for k in FIT_DIMS)
    return int(round(sum(weights[k] * detail.get(k, 0) for k in FIT_DIMS) / tw)) if tw else None


def compute_score(scores: str, previous_detail=None):
    """scores 形如 product_fit=80,capability_fit=60,contactability=40,trigger_signal=20；可只给要改的几项。
    返回 (触达优先分, 明细)。触达优先分 = 四项加权，决定先给谁写信；匹配分用 fit_of() 算。"""
    weights, _ = scout_rules()
    detail = dict(previous_detail or {})
    for part in [p for p in re.split(r"[,，;；]", scores or "") if p.strip()]:
        if "=" not in part:
            die(f"--scores 格式不对：{part}（应为 维度=分数，用逗号分隔）")
        k, v = [x.strip() for x in part.split("=", 1)]
        if k not in weights:
            die(f"没有这个评分维度：{k}", dims=list(weights))
        try:
            v = int(float(v))
        except ValueError:
            die(f"分数要是数字：{part}")
        if not 0 <= v <= 100:
            die(f"分数要在 0 到 100 之间：{part}")
        detail[k] = v
    total = sum(weights[k] * detail.get(k, 0) for k in weights)  # 缺的维度按 0 分算，不按中间分
    return int(round(total)), detail


# ---------------------------------------------------------------- 数据库
SCHEMA = """
CREATE TABLE IF NOT EXISTS campaigns(id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, country TEXT,
  customer_type TEXT, product TEXT, current_batch INTEGER DEFAULT 0, status TEXT DEFAULT 'active', created_at TEXT);
CREATE TABLE IF NOT EXISTS passes(id INTEGER PRIMARY KEY, campaign_id INTEGER NOT NULL REFERENCES campaigns(id),
  code TEXT NOT NULL, kind TEXT, query TEXT NOT NULL, status TEXT DEFAULT 'new', runs INTEGER DEFAULT 0,
  total_new INTEGER DEFAULT 0, last_new INTEGER, last_run_at TEXT, UNIQUE(campaign_id, code));
CREATE TABLE IF NOT EXISTS companies(id INTEGER PRIMARY KEY, domain TEXT UNIQUE NOT NULL, name TEXT, country TEXT,
  city TEXT, website TEXT, company_type TEXT, relation TEXT DEFAULT 'prospect', exclusive INTEGER DEFAULT 0,
  verdict TEXT, verdict_reason TEXT, evidence_url TEXT, score INTEGER, grade TEXT, score_detail TEXT,
  score_reasons TEXT, channels TEXT, stage TEXT DEFAULT 'new', stage_changed_at TEXT, next_action TEXT,
  next_action_date TEXT, campaign_id INTEGER REFERENCES campaigns(id), found_by_pass TEXT, batch INTEGER,
  source TEXT, opted_out INTEGER DEFAULT 0, conflict_note TEXT, notes TEXT, created_at TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS contacts(id INTEGER PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id),
  name TEXT, title TEXT, role_fit TEXT, email TEXT, email_source_type TEXT, email_source TEXT,
  email_status TEXT DEFAULT 'unknown', email_checked_at TEXT, email_checked_by TEXT, phone TEXT, whatsapp TEXT,
  linkedin_url TEXT, source_url TEXT, opted_out INTEGER DEFAULT 0, created_at TEXT);
CREATE UNIQUE INDEX IF NOT EXISTS ux_contacts_email ON contacts(email) WHERE email IS NOT NULL;
CREATE TABLE IF NOT EXISTS facts(id INTEGER PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id),
  field TEXT NOT NULL, value TEXT NOT NULL, kind TEXT DEFAULT 'fact', source_url TEXT, basis TEXT, collected_at TEXT);
CREATE TABLE IF NOT EXISTS research(company_id INTEGER PRIMARY KEY REFERENCES companies(id), depth TEXT,
  summary TEXT, current_supply TEXT, pain_points TEXT, match TEXT, angles TEXT, questions TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS attempts(id INTEGER PRIMARY KEY, ts TEXT, company_id INTEGER REFERENCES companies(id),
  kind TEXT NOT NULL, provider TEXT NOT NULL, lookup_key TEXT, outcome TEXT NOT NULL, value TEXT,
  verified INTEGER DEFAULT 0, cost REAL DEFAULT 0, credits REAL DEFAULT 0, note TEXT);
CREATE INDEX IF NOT EXISTS ix_attempts_key ON attempts(kind, lookup_key);
CREATE TABLE IF NOT EXISTS quotas(provider TEXT PRIMARY KEY, monthly_limit REAL, unit TEXT, reset_day INTEGER DEFAULT 1,
  note TEXT);
CREATE TABLE IF NOT EXISTS outreach(id INTEGER PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id),
  contact_id INTEGER REFERENCES contacts(id), channel TEXT, kind TEXT, status TEXT DEFAULT 'draft', subject TEXT,
  body TEXT, evidence TEXT, angle TEXT, signal_id INTEGER, check_status TEXT DEFAULT 'pending', check_note TEXT,
  created_at TEXT, sent_at TEXT, replied_at TEXT, reply_summary TEXT);
CREATE TABLE IF NOT EXISTS decisions(id INTEGER PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id),
  verdict TEXT NOT NULL, reason TEXT, evidence_url TEXT, decided_by TEXT DEFAULT 'ai', ts TEXT);
CREATE TABLE IF NOT EXISTS stage_log(id INTEGER PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id),
  from_stage TEXT, to_stage TEXT, note TEXT, ts TEXT);
CREATE TABLE IF NOT EXISTS signals(id INTEGER PRIMARY KEY, company_id INTEGER REFERENCES companies(id),
  subject TEXT, kind TEXT, title TEXT, detail TEXT, source_url TEXT, detected_at TEXT, status TEXT DEFAULT 'new');
CREATE TABLE IF NOT EXISTS mailboxes(email TEXT PRIMARY KEY, started TEXT NOT NULL, main_domain INTEGER DEFAULT 0, note TEXT);
CREATE TABLE IF NOT EXISTS watch_targets(id INTEGER PRIMARY KEY, company_id INTEGER REFERENCES companies(id),
  url TEXT NOT NULL, kind TEXT DEFAULT 'page', label TEXT, last_hash TEXT, last_text TEXT, last_checked_at TEXT,
  active INTEGER DEFAULT 1, UNIQUE(url, kind));
CREATE TABLE IF NOT EXISTS quotes(id INTEGER PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id),
  quote_no TEXT, product TEXT NOT NULL, quantity REAL, unit TEXT DEFAULT 'pcs', unit_price REAL, currency TEXT DEFAULT 'USD',
  incoterm TEXT, total_amount REAL, valid_until TEXT, file_path TEXT, status TEXT DEFAULT 'draft', note TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS samples(id INTEGER PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id),
  product TEXT NOT NULL, qty INTEGER DEFAULT 1, fee REAL DEFAULT 0, currency TEXT DEFAULT 'USD', paid INTEGER DEFAULT 0,
  carrier TEXT, tracking_no TEXT, sent_at TEXT, delivered_at TEXT, feedback_items TEXT, status TEXT DEFAULT 'preparing',
  feedback TEXT, created_at TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id),
  pi_no TEXT, product TEXT NOT NULL, quantity REAL, total_amount REAL, currency TEXT DEFAULT 'USD', incoterm TEXT,
  deposit_amount REAL DEFAULT 0, deposit_paid_at TEXT, balance_amount REAL DEFAULT 0, balance_paid_at TEXT,
  etd TEXT, eta TEXT, reorder_date TEXT, status TEXT DEFAULT 'confirmed', note TEXT, created_at TEXT, updated_at TEXT);
"""


def connect() -> sqlite3.Connection:
    d = data_dir()
    conn = sqlite3.connect(d / "customers.db")
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.executescript(SCHEMA)
    co_cols = {r[1] for r in conn.execute("PRAGMA table_info(companies)")}
    if "fit_score" not in co_cols:
        conn.execute("ALTER TABLE companies ADD COLUMN fit_score INTEGER")
    if "priority_after_reply" not in co_cols:
        conn.execute("ALTER TABLE companies ADD COLUMN priority_after_reply TEXT")
    if "timezone" not in co_cols:
        conn.execute("ALTER TABLE companies ADD COLUMN timezone TEXT")
    out_cols = {r[1] for r in conn.execute("PRAGMA table_info(outreach)")}
    if "message_id" not in out_cols:
        conn.execute("ALTER TABLE outreach ADD COLUMN message_id TEXT")
    lessons = d / "lessons.md"
    if not lessons.exists():
        lessons.write_text("# 经验沉淀\n\n由 lessons 技能维护。每条带日期、证据和适用范围；只记数据支持或用户确认过的结论。\n\n",
                           encoding="utf-8")
    return conn


def rows(cur) -> list:
    return [dict(r) for r in cur.fetchall()]


def one(cur):
    r = cur.fetchone()
    return dict(r) if r else None


def get_campaign(c, name: str) -> dict:
    camp = one(c.execute("SELECT * FROM campaigns WHERE name=?", (name,)))
    if not camp:
        die(f"没有这个活动：{name}", existing=[r["name"] for r in rows(c.execute("SELECT name FROM campaigns"))])
    return camp


def find_company(c, raw: str):
    h = normalize_handle(raw)
    if h:
        return one(c.execute("SELECT * FROM companies WHERE domain=?", (h,)))
    try:
        reg = registrable(host_of(raw))
    except ValueError:
        return one(c.execute("SELECT * FROM companies WHERE domain=?", ((raw or "").strip().lower(),)))
    hit = one(c.execute("SELECT * FROM companies WHERE domain=?", (reg,)))
    if hit or not is_platform(reg):
        return hit
    return one(c.execute("SELECT * FROM companies WHERE domain=?", (platform_key(raw),)))


def need_company(c, raw: str) -> dict:
    co = find_company(c, raw)
    if not co:
        die(f"客户库里没有这家公司：{raw}")
    return co


def brief(co: dict) -> dict:
    return {k: co.get(k) for k in ("id", "domain", "name", "country", "relation", "verdict", "stage", "fit_score", "score",
                                    "grade", "next_action", "next_action_date", "opted_out", "conflict_note")}


def set_stage(c, company_id: int, to: str, note=None) -> str:
    cur = one(c.execute("SELECT stage FROM companies WHERE id=?", (company_id,)))["stage"]
    if cur == to:
        return cur
    c.execute("UPDATE companies SET stage=?, stage_changed_at=?, updated_at=? WHERE id=?", (to, now(), now(), company_id))
    c.execute("INSERT INTO stage_log(company_id,from_stage,to_stage,note,ts) VALUES(?,?,?,?,?)", (company_id, cur, to, note, now()))
    return to


def advance(c, company_id: int, target: str, note=None) -> None:
    """只沿主线往前推；已丢失、不合适、培育中的不动。"""
    cur = one(c.execute("SELECT stage FROM companies WHERE id=?", (company_id,)))["stage"] or "new"
    if cur in DEAD or cur == "nurture" or cur not in MAIN_PATH:
        return
    if MAIN_PATH.index(target) > MAIN_PATH.index(cur):
        set_stage(c, company_id, target, note)


def record_decision(c, company_id, verdict, reason, evidence_url, by="ai") -> None:
    c.execute("INSERT INTO decisions(company_id,verdict,reason,evidence_url,decided_by,ts) VALUES(?,?,?,?,?,?)",
              (company_id, verdict, reason, evidence_url, by, now()))


def email_usable(ct: dict) -> bool:
    if not ct.get("email") or ct.get("opted_out"):
        return False
    st = ct.get("email_status") or "unknown"
    src = ct.get("email_source_type")
    if src == "tool_derived":          # 按格式推导：必须邮箱级验证为有效
        return st == "valid"
    if src == "tool_found":            # 数据库里查到的：可能是离职旧邮箱，至少要做过邮箱级验证
        return st in ("valid", "accept_all")
    return st in ("valid", "mx_ok", "accept_all")   # 官网现在公开的、公司通用邮箱


LEGAL_WORDS = {"ltd", "limited", "llc", "llp", "inc", "incorporated", "corp", "corporation", "co", "company", "gmbh", "ug",
               "ag", "kg", "sarl", "sas", "sasu", "eurl", "sa", "snc", "srl", "srls", "spa", "sl", "slu", "bv", "nv", "plc",
               "pty", "ltda", "ab", "as", "aps", "oy", "the", "and", "group", "holding", "holdings", "trading",
               "international", "intl"}


def name_key(name) -> str:
    """公司名的比对键：去掉重音、大小写、标点和法律后缀。"""
    s = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode().lower().replace("&", " ")
    return " ".join(w for w in re.findall(r"[a-z0-9]+", s) if w not in LEGAL_WORDS)


def same_name(c, name, exclude_domain=None) -> list:
    """库里同名（不同域名）的公司，用来提示"可能是同一家公司的另一个网站"。"""
    k = name_key(name)
    if len(k) < 4:
        return []
    hits = [r for r in rows(c.execute("SELECT domain, name, country, relation FROM companies WHERE name IS NOT NULL"))
            if r["domain"] != exclude_domain and name_key(r["name"]) == k]
    return hits[:5]


def conflict_check(c, country, domain=None):
    """同一国家有独家代理时提示；返回提示文字或 None。"""
    if not country:
        return None
    ag = rows(c.execute("SELECT name, domain FROM companies WHERE relation='agent' AND exclusive=1 AND "
                        "lower(country)=lower(?)", (country,)))
    if ag:
        names = "、".join((x["name"] or x["domain"]) for x in ag)
        return f"渠道冲突：{country} 有独家代理（{names}），联系前先确认会不会撞代理"
    return None


# ---------------------------------------------------------------- 命令：基础、工作区、备份、活动、Pass
def cmd_paths(c, a):
    d, source, ws = resolve_data_dir()
    data_dir()
    p = d / "profile"
    out({"data_dir": str(d), "workspace": ws, "config_source": source, "config_file": str(CONFIG_PATH),
         "db": str(d / "customers.db"), "backups_dir": str(d / "backups"),
         "profile": {"company": str(p / "company.md"), "claims": str(p / "claims.md"), "icp": str(p / "icp.md"),
                     "scout_rules": str(p / "scout-rules.yaml"), "voice": str(p / "voice.md")},
         "exists": {k: (p / f).exists() for k, f in (("company", "company.md"), ("claims", "claims.md"),
                                                     ("icp", "icp.md"), ("scout_rules", "scout-rules.yaml"))},
         "search_dir": str(d / "search"), "market_dir": str(d / "market"), "suppliers_dir": str(d / "suppliers"),
         "reports_dir": str(d / "reports"), "runs_dir": str(d / "runs"), "lessons": str(d / "lessons.md")})


def cmd_config(c, a):
    if not a.data_dir:
        d, source, ws = resolve_data_dir()
        out({"data_dir": str(d), "workspace": ws, "config_source": source, "config_file": str(CONFIG_PATH)})
        return
    target = str(Path(a.data_dir).expanduser().resolve())
    cfg = load_config()
    wss = cfg.get("workspaces") or {}
    active = cfg.get("active") or "default"
    wss[active] = target
    cfg["active"], cfg["workspaces"] = active, wss
    save_config(cfg)
    out({"ok": True, "workspace": active, "data_dir": target, "config_file": str(CONFIG_PATH),
         "hint": "已保存到本机配置文件，后续无需设置环境变量即可生效"})


def cmd_workspace_add(c, a):
    cfg = load_config()
    wss = cfg.get("workspaces") or {}
    target = str(Path(a.path).expanduser().resolve()) if a.path else str((Path.home() / f"trade-data-{a.name}").resolve())
    wss[a.name] = target
    cfg["workspaces"] = wss
    if a.use or not cfg.get("active"):
        cfg["active"] = a.name
    save_config(cfg)
    out({"ok": True, "name": a.name, "path": target, "active": cfg["active"],
         "hint": "不同品牌/产品线独立存库，profile/claims 互不串台"})


def cmd_workspace_use(c, a):
    cfg = load_config()
    wss = cfg.get("workspaces") or {}
    if a.name not in wss:
        die(f"没有这个工作区：{a.name}", existing=list(wss))
    cfg["active"] = a.name
    save_config(cfg)
    out({"ok": True, "active": a.name, "data_dir": wss[a.name]})


def cmd_workspace_list(c, a):
    cfg = load_config()
    d, source, ws = resolve_data_dir()
    out({"active": cfg.get("active") or ws, "current_data_dir": str(d), "config_source": source,
         "workspaces": cfg.get("workspaces") or {}, "config_file": str(CONFIG_PATH)})


def cmd_backup(c, a):
    path = auto_backup(keep_days=a.keep, force=True)
    out({"ok": bool(path), "backup_file": path, "keep_days": a.keep})


def cmd_campaign_add(c, a):
    if one(c.execute("SELECT id FROM campaigns WHERE name=?", (a.name,))):
        die(f"活动已存在：{a.name}")
    cur = c.execute("INSERT INTO campaigns(name,country,customer_type,product,created_at) VALUES(?,?,?,?,?)",
                    (a.name, a.country, a.type, a.product, now()))
    c.commit()
    out({"ok": True, "campaign_id": cur.lastrowid, "name": a.name})


def cmd_campaign_list(c, a):
    out(rows(c.execute("""SELECT c.id, c.name, c.country, c.customer_type, c.product, c.current_batch, c.status,
      (SELECT COUNT(*) FROM companies WHERE campaign_id=c.id) companies,
      (SELECT COUNT(*) FROM companies WHERE campaign_id=c.id AND verdict='yes') targets,
      (SELECT COUNT(*) FROM passes WHERE campaign_id=c.id AND status!='exhausted') open_passes
      FROM campaigns c ORDER BY c.id""")))


def cmd_batch_start(c, a):
    camp = get_campaign(c, a.campaign)
    n = (camp["current_batch"] or 0) + 1
    c.execute("UPDATE campaigns SET current_batch=? WHERE id=?", (n, camp["id"]))
    c.commit()
    out({"campaign": a.campaign, "batch": n})


def cmd_pass_add(c, a):
    camp = get_campaign(c, a.campaign)
    items = []
    if a.file:
        for line in Path(a.file).read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or line.startswith("```"):
                continue
            parts = [p.strip() for p in line.split("|")]
            if len(parts) == 2:
                items.append((parts[0], None, parts[1]))
            elif len(parts) >= 3:
                items.append((parts[0], parts[1], "|".join(parts[2:])))
            else:
                die(f"这一行格式不对（应为 编号 | 类型 | 查询词）：{line}")
    elif a.code and a.query:
        items.append((a.code, a.kind, a.query))
    else:
        die("需要 --code 和 --query，或用 --file 批量导入")
    added, skipped = [], []
    for code, kind, query in items:
        try:
            c.execute("INSERT INTO passes(campaign_id,code,kind,query) VALUES(?,?,?,?)", (camp["id"], code, kind, query))
            added.append(code)
        except sqlite3.IntegrityError:
            skipped.append(code)
    c.commit()
    out({"added": added, "skipped_existing": skipped})


def cmd_pass_list(c, a):
    camp = get_campaign(c, a.campaign)
    out(rows(c.execute("SELECT code,kind,query,status,runs,total_new,last_new,last_run_at FROM passes "
                       "WHERE campaign_id=? ORDER BY id", (camp["id"],))))


def cmd_next_pass(c, a):
    camp = get_campaign(c, a.campaign)
    ps = rows(c.execute("SELECT code,kind,query,status,runs,total_new FROM passes WHERE campaign_id=? AND "
                        "status!='exhausted' ORDER BY runs, id LIMIT ?", (camp["id"], a.count)))
    out({"passes": ps} if ps else {"passes": [], "message": "Search Pass 都已枯竭或还没添加。按 business-profile 的搜索方法补充新 Pass。"})


def cmd_pass_result(c, a):
    camp = get_campaign(c, a.campaign)
    p = one(c.execute("SELECT * FROM passes WHERE campaign_id=? AND code=?", (camp["id"], a.code)))
    if not p:
        die(f"没有这个 Pass：{a.code}")
    status = "exhausted" if a.new < a.threshold else "active"
    c.execute("UPDATE passes SET runs=runs+1,total_new=total_new+?,last_new=?,last_run_at=?,status=? WHERE id=?",
              (a.new, a.new, now(), status, p["id"]))
    c.commit()
    out({"code": a.code, "new": a.new, "status": status})


# ---------------------------------------------------------------- 命令：公司
def cmd_exists(c, a):
    res = []
    for raw in a.items:
        try:
            reg = registrable(host_of(raw))
        except ValueError as e:
            res.append({"input": raw, "error": str(e)})
            continue
        co = find_company(c, raw)
        item = {"input": raw, "domain": reg, "platform": is_platform(reg), "exists": bool(co),
                "company": brief(co) if co else None}
        if co and co["relation"] != "prospect":
            item["warning"] = f"这是{RELATIONS.get(co['relation'], co['relation'])}，不当作新客户开发"
        res.append(item)
    out(res)


def cmd_add_company(c, a):
    try:
        key, plat = resolve_key(a.url, a.force)
    except ValueError as e:
        die(str(e))
    if plat and not a.force:
        die("这是平台、目录或社交网站，不是公司官网。先找这家公司自己的网站；确实只有平台店铺时加 --force。", platform=True)
    ex = find_company(c, a.url)
    if ex:
        if ex["relation"] != "prospect":
            die(f"这家公司已登记为{RELATIONS.get(ex['relation'], ex['relation'])}，不能作为新客户入库", company=brief(ex))
        out({"status": "duplicate", "company": brief(ex)})
        return
    camp = get_campaign(c, a.campaign) if a.campaign else None
    score, detail, fit = (None, None, None)
    if a.scores:
        score, detail = compute_score(a.scores)
        fit = fit_of(detail)
    elif a.score is not None:
        if not 0 <= a.score <= 100:
            die("--score 要在 0 到 100 之间")
        score = fit = a.score
    stage = "not_fit" if a.verdict == "no" else "new"
    conflict = conflict_check(c, a.country)
    dups = same_name(c, a.name, key)
    ts = now()
    is_handle = normalize_handle(a.url) is not None
    website = None if is_handle else (a.url if re.match(r"^https?://", a.url.strip(), re.I) else "https://" + host_of(a.url))
    channels = a.channels or (key.split(":", 1)[0] if is_handle else None)
    tz = getattr(a, "timezone", None) or infer_timezone(a.country)
    cur = c.execute(
        """INSERT INTO companies(domain,name,country,city,website,company_type,verdict,verdict_reason,evidence_url,
           score,grade,score_detail,score_reasons,channels,stage,stage_changed_at,campaign_id,found_by_pass,batch,
           source,conflict_note,next_action,created_at,updated_at,fit_score,timezone) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (key, a.name, a.country, a.city, website, a.type, a.verdict, a.reason, a.evidence_url, score,
         grade_of(fit) if a.verdict != "no" else None, json.dumps(detail) if detail else None, a.score_reasons,
         channels, stage, ts, camp["id"] if camp else None, a.pass_code,
         a.batch if a.batch is not None else (camp["current_batch"] if camp else None), a.source, conflict,
         conflict, ts, ts, fit, tz))
    record_decision(c, cur.lastrowid, a.verdict, a.reason, a.evidence_url, "ai")
    c.commit()
    out({"status": "added", "company_id": cur.lastrowid, "domain": key, "verdict": a.verdict, "stage": stage,
         "fit_score": fit, "priority_score": score, "grade": grade_of(fit) if a.verdict != "no" else None,
         "warning": "；".join(filter(None, [conflict, ("可能重复：库里已有同名公司 " + "、".join(f"{d['name']}（{d['domain']}）" for d in dups)
                                                      + "，确认是不是同一家公司的另一个网站") if dups else None])) or None,
         "possible_duplicates": dups or None})


def _upsert_relation(c, url, relation, exclusive, name=None, country=None):
    key, _ = resolve_key(url, True)
    ex = find_company(c, url)
    ts = now()
    if ex:
        c.execute("UPDATE companies SET relation=?, exclusive=?, name=COALESCE(?,name), country=COALESCE(?,country), "
                  "updated_at=? WHERE id=?", (relation, 1 if exclusive else 0, name, country, ts, ex["id"]))
        return ex["id"], key
    cur = c.execute("INSERT INTO companies(domain,name,country,relation,exclusive,stage,stage_changed_at,source,"
                    "created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (key, name, country, relation, 1 if exclusive else 0,
                     "repeat" if relation == "existing_customer" else "not_fit", ts, "relation", ts, ts))
    return cur.lastrowid, key


def cmd_relation_add(c, a):
    try:
        cid, key = _upsert_relation(c, a.url, a.relation, a.exclusive, a.name, a.country)
    except ValueError as e:
        die(str(e))
    c.commit()
    out({"ok": True, "company_id": cid, "domain": key, "relation": a.relation, "exclusive": bool(a.exclusive)})


REL_ALIASES = {"老客户": "existing_customer", "客户": "existing_customer", "customer": "existing_customer",
               "existing_customer": "existing_customer", "代理": "agent", "经销商": "agent", "agent": "agent",
               "distributor": "agent", "竞品": "competitor", "competitor": "competitor", "勿联系": "do_not_contact",
               "do_not_contact": "do_not_contact"}


def cmd_import_relations(c, a):
    added, bad = 0, 0
    with open(a.file, newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            low = {k.strip().lower(): (v or "").strip() for k, v in r.items() if k}
            url = next((low[k] for k in ("domain", "website", "url", "域名", "官网", "网址") if low.get(k)), None)
            rel = REL_ALIASES.get((low.get("relation") or low.get("关系") or "").lower())
            if not url or not rel:
                bad += 1
                continue
            excl = (low.get("exclusive") or low.get("独家") or "").lower() in ("1", "yes", "y", "是", "true")
            try:
                _upsert_relation(c, url, rel, excl, low.get("name") or low.get("公司"), low.get("country") or low.get("国家"))
                added += 1
            except ValueError:
                bad += 1
    c.commit()
    out({"imported": added, "skipped_rows": bad,
         "hint": "列名：name/公司、domain/官网、country/国家、relation/关系（老客户、代理、竞品、勿联系）、exclusive/独家（是/否）"})


def cmd_set_verdict(c, a):
    co = need_company(c, a.domain)
    if a.verdict == "no":
        set_stage(c, co["id"], "not_fit", "改判为否")
    elif co["stage"] == "not_fit":
        set_stage(c, co["id"], "new", "改判后重新开发")
    c.execute("UPDATE companies SET verdict=?, verdict_reason=?, evidence_url=COALESCE(?,evidence_url), updated_at=? "
              "WHERE id=?", (a.verdict, a.reason, a.evidence_url, now(), co["id"]))
    record_decision(c, co["id"], a.verdict, a.reason, a.evidence_url, a.by)
    c.commit()
    out({"ok": True, "domain": co["domain"], "from": co["verdict"], "to": a.verdict, "by": a.by})


def cmd_update(c, a):
    co = need_company(c, a.domain)
    sets, vals = [], []
    for arg, col in (("name", "name"), ("country", "country"), ("city", "city"), ("type", "company_type"),
                     ("next_action", "next_action"), ("score_reasons", "score_reasons"), ("channels", "channels"),
                     ("notes", "notes")):
        v = getattr(a, arg)
        if v is not None:
            sets.append(f"{col}=?")
            vals.append(v)
    if a.scores:
        prev = json.loads(co["score_detail"]) if co["score_detail"] else {}
        score, detail = compute_score(a.scores, prev)
        fit = fit_of(detail)
        sets += ["score=?", "fit_score=?", "grade=?", "score_detail=?"]
        vals += [score, fit, grade_of(fit), json.dumps(detail)]
    elif a.score is not None:
        if not 0 <= a.score <= 100:
            die("--score 要在 0 到 100 之间")
        sets += ["score=?", "fit_score=?", "grade=?"]
        vals += [a.score, a.score, grade_of(a.score)]
    if a.next_date is not None:
        sets.append("next_action_date=?")
        vals.append(parse_date(a.next_date) or None)
    if a.opt_out:
        sets += ["opted_out=1", "next_action=NULL", "next_action_date=NULL"]
    if not sets:
        die("没有要更新的字段")
    sets.append("updated_at=?")
    vals.append(now())
    c.execute(f"UPDATE companies SET {', '.join(sets)} WHERE id=?", (*vals, co["id"]))
    c.commit()
    out({"ok": True, "company": brief(one(c.execute("SELECT * FROM companies WHERE id=?", (co["id"],))))})


def cmd_stage(c, a):
    co = need_company(c, a.domain)
    set_stage(c, co["id"], a.to, a.note)
    nd = parse_date(a.next_date) if a.next_date else None
    if a.next_action or nd:
        c.execute("UPDATE companies SET next_action=COALESCE(?,next_action), next_action_date=COALESCE(?,next_action_date) "
                  "WHERE id=?", (a.next_action, nd or None, co["id"]))
    c.commit()
    out({"ok": True, "domain": co["domain"], "from": co["stage"], "to": a.to, "next": STAGES[a.to][1]})


def cmd_add_fact(c, a):
    co = need_company(c, a.domain)
    if a.kind == "fact" and not a.source_url:
        die("证实的事实必须带来源网址 --source-url")
    if a.kind == "inference" and not (a.basis or a.source_url):
        die("推断必须写依据 --basis（引用哪几条事实或哪个网页）")
    cur = c.execute("INSERT INTO facts(company_id,field,value,kind,source_url,basis,collected_at) VALUES(?,?,?,?,?,?,?)",
                    (co["id"], a.field, a.value, a.kind, a.source_url, a.basis, now()))
    c.commit()
    out({"ok": True, "fact_id": cur.lastrowid, "kind": a.kind})


def cmd_save_research(c, a):
    co = need_company(c, a.domain)
    c.execute("""INSERT INTO research(company_id,depth,summary,current_supply,pain_points,match,angles,questions,updated_at)
                 VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(company_id) DO UPDATE SET depth=excluded.depth,
                 summary=excluded.summary, current_supply=COALESCE(excluded.current_supply,research.current_supply),
                 pain_points=COALESCE(excluded.pain_points,research.pain_points), match=COALESCE(excluded.match,research.match),
                 angles=COALESCE(excluded.angles,research.angles), questions=COALESCE(excluded.questions,research.questions),
                 updated_at=excluded.updated_at""",
              (co["id"], a.depth, a.summary, a.current_supply, a.pain_points, a.match, a.angles, a.questions, now()))
    advance(c, co["id"], "researched", "完成调研")
    c.commit()
    n = one(c.execute("SELECT COUNT(*) n FROM facts WHERE company_id=? AND kind='fact'", (co["id"],)))["n"]
    out({"ok": True, "domain": co["domain"], "facts_with_source": n,
         "warning": "这家公司还没有带来源的事实，档案卡无法核对" if n == 0 else None})


# ---------------------------------------------------------------- 命令：联系人、查询记账、额度
def cmd_add_contact(c, a):
    co = need_company(c, a.domain)
    email = a.email.strip().lower() if a.email else None
    if email and not EMAIL_RE.fullmatch(email):
        die(f"邮箱格式不对：{email}")
    if not (a.source_url or a.email_source):
        die("必须写明来源：--source-url（哪个网页）或 --email-source（哪个工具）")
    if email and not a.email_source_type:
        die("有邮箱时必须写 --email-source-type：public_page / tool_found / tool_derived / generic_inbox")
    if email:
        ex = one(c.execute("SELECT ct.id, co.domain FROM contacts ct JOIN companies co ON co.id=ct.company_id "
                           "WHERE ct.email=?", (email,)))
        if ex:
            out({"status": "duplicate", "contact_id": ex["id"], "company": ex["domain"]})
            return
    cur = c.execute("""INSERT INTO contacts(company_id,name,title,role_fit,email,email_source_type,email_source,phone,
                       whatsapp,linkedin_url,source_url,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (co["id"], a.name, a.title, a.role_fit, email, a.email_source_type, a.email_source, a.phone,
                     a.whatsapp, a.linkedin, a.source_url, now()))
    if email or a.phone or a.whatsapp:
        advance(c, co["id"], "contact_found", "找到联系方式")
    c.commit()
    note = None
    if a.email_source_type == "tool_derived":
        note = "推导出的邮箱：先用同公司另一个公开邮箱确认格式，再做邮箱级验证，结果为 valid 才能用"
    out({"status": "added", "contact_id": cur.lastrowid, "email_status": "unknown", "note": note})


def cmd_forget_contact(c, a):
    """对方要求删除个人信息：删掉姓名、职位、电话等，只留邮箱和“不再联系”标记，防止以后又被找出来再发。"""
    email = a.email.strip().lower()
    ct = one(c.execute("SELECT * FROM contacts WHERE email=?", (email,)))
    if not ct:
        die(f"客户库里没有这个邮箱：{email}")
    source = ct["source_url"] or ct["email_source"]
    c.execute("UPDATE contacts SET name=NULL, title=NULL, role_fit=NULL, phone=NULL, whatsapp=NULL, linkedin_url=NULL, "
              "source_url=NULL, opted_out=1 WHERE id=?", (ct["id"],))
    c.execute("UPDATE companies SET opted_out=1, next_action=NULL, next_action_date=NULL, updated_at=? WHERE id=?",
              (now(), ct["company_id"]))
    c.commit()
    out({"ok": True, "email": email, "source": source,
         "kept": "只留邮箱和“不再联系”标记，以后再找到这个邮箱会被挡住",
         "reply": "回信告诉对方：邮箱是从哪里来的（见 source），个人信息已删除，只保留邮箱用于确保不再联系"})


def cmd_set_email_status(c, a):
    email = a.email.strip().lower()
    ct = one(c.execute("SELECT * FROM contacts WHERE email=?", (email,)))
    if not ct:
        die(f"客户库里没有这个邮箱：{email}")
    c.execute("UPDATE contacts SET email_status=?, email_checked_at=?, email_checked_by=? WHERE id=?",
              (a.status, now(), a.checked_by, ct["id"]))
    c.commit()
    ct["email_status"] = a.status
    out({"ok": True, "email": email, "status": a.status, "meaning": EMAIL_STATUS[a.status], "usable": email_usable(ct)})


def period_start(reset_day: int) -> str:
    t = dt.date.today()
    rd = max(1, min(28, reset_day or 1))
    start = t.replace(day=rd) if t.day >= rd else (t.replace(day=1) - dt.timedelta(days=1)).replace(day=rd)
    return start.isoformat()


def quota_rows(c):
    res = []
    for q in rows(c.execute("SELECT * FROM quotas ORDER BY provider")):
        ps = period_start(q["reset_day"])
        used = one(c.execute("SELECT COALESCE(SUM(credits),0) u FROM attempts WHERE provider=? AND ts>=?",
                             (q["provider"], ps)))["u"]
        res.append({**q, "period_start": ps, "used": round(used, 2),
                    "remaining": round((q["monthly_limit"] or 0) - used, 2)})
    return res


def cmd_quota_set(c, a):
    c.execute("INSERT INTO quotas(provider,monthly_limit,unit,reset_day,note) VALUES(?,?,?,?,?) ON CONFLICT(provider) "
              "DO UPDATE SET monthly_limit=excluded.monthly_limit, unit=excluded.unit, reset_day=excluded.reset_day, "
              "note=excluded.note", (a.provider.lower(), a.limit, a.unit, a.reset_day, a.note))
    c.commit()
    out({"ok": True, "provider": a.provider.lower(), "monthly_limit": a.limit})


def cmd_quota(c, a):
    out({"quotas": quota_rows(c), "hint": "额度数字以各家官网为准；每家只开一个账号"})


def cmd_cache_check(c, a):
    try:
        key = make_key(a.kind, a.name, a.domain)
    except ValueError as e:
        die(str(e))
    since = (dt.datetime.now() - dt.timedelta(days=CACHE_DAYS)).isoformat(timespec="seconds")
    hit = one(c.execute("SELECT provider,value,ts FROM attempts WHERE kind=? AND lookup_key=? AND outcome='hit' AND "
                        "verified=1 AND ts>=? ORDER BY ts DESC LIMIT 1", (a.kind, key, since)))
    tried = rows(c.execute("SELECT provider, outcome, MAX(ts) last_ts FROM attempts WHERE kind=? AND lookup_key=? AND "
                           "ts>=? GROUP BY provider, outcome", (a.kind, key, since)))
    skip = sorted({t["provider"] for t in tried if t["outcome"] in ("hit", "miss")})
    nxt = None
    if a.order and not hit and len(skip) < 3:
        quotas = {q["provider"]: q for q in quota_rows(c)}
        for p in [x.strip().lower() for x in a.order.split(",") if x.strip()]:
            if p in skip or (p in quotas and quotas[p]["remaining"] <= 0):
                continue
            nxt = p
            break
    out({"key": key, "cached": hit, "skip_providers": skip, "next_provider": nxt,
         "advice": "缓存里有已验证的结果，直接用" if hit else
                   ("每个联系人最多试 3 个来源，已到上限，记为未找到" if len(skip) >= 3 else
                    ("按 next_provider 继续；为空就停在公司通用邮箱" if a.order else "跳过 skip_providers 里的来源"))})


def log_attempt_quiet(c, kind, provider, outcome, domain=None, name=None, value=None, verified=False, credits=0, cost=0, note=None):
    """给其他脚本用：记一次查询，不打印。"""
    co = find_company(c, domain) if domain else None
    key = make_key(kind, name, domain) if kind in ("email", "phone") and domain else None
    c.execute("""INSERT INTO attempts(ts,company_id,kind,provider,lookup_key,outcome,value,verified,cost,credits,note)
                 VALUES(?,?,?,?,?,?,?,?,?,?,?)""", (now(), co["id"] if co else None, kind, provider.lower(), key, outcome,
                                                    value, 1 if verified else 0, cost, credits, note))
    c.commit()


def cmd_log_attempt(c, a):
    co = find_company(c, a.domain) if a.domain else None
    key = None
    if a.kind in ("email", "phone") and a.domain:
        try:
            key = make_key(a.kind, a.name, a.domain)
        except ValueError as e:
            die(str(e))
    if a.verified and a.outcome != "hit":
        die("只有 outcome=hit 时才能标记 --verified")
    cur = c.execute("""INSERT INTO attempts(ts,company_id,kind,provider,lookup_key,outcome,value,verified,cost,credits,note)
                       VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                    (now(), co["id"] if co else None, a.kind, a.provider.lower(), key, a.outcome, a.value,
                     1 if a.verified else 0, a.cost or 0, a.credits or 0, a.note))
    c.commit()
    low = [q for q in quota_rows(c) if q["provider"] == a.provider.lower() and q["remaining"] <= 0]
    out({"ok": True, "attempt_id": cur.lastrowid, "lookup_key": key,
         "warning": f"{a.provider} 本期免费额度已用完" if low else None})


def cmd_spend(c, a):
    since = (dt.datetime.now() - dt.timedelta(days=a.days)).isoformat(timespec="seconds")
    rs = rows(c.execute("""SELECT kind, provider, COUNT(*) calls, SUM(outcome='hit') hits,
            SUM(outcome='hit' AND verified=1) verified_hits, SUM(outcome='miss') misses, ROUND(SUM(cost),3) cost,
            ROUND(SUM(credits),2) credits FROM attempts WHERE ts>=? GROUP BY kind, provider ORDER BY kind, calls DESC""",
                        (since,)))
    for r in rs:
        tried = (r["hits"] or 0) + (r["misses"] or 0)
        r["hit_rate"] = round((r["hits"] or 0) / tried, 2) if tried else None
    out({"days": a.days, "by_provider": rs})


# ---------------------------------------------------------------- 命令：触达
def cmd_log_outreach(c, a):
    co = need_company(c, a.domain)
    if co["opted_out"]:
        die("这家公司已退订或拒绝，不能再写触达内容")
    if co["relation"] in ("competitor", "do_not_contact"):
        die(f"这家公司登记为{RELATIONS[co['relation']]}，不能触达")
    if co["relation"] in ("existing_customer", "agent") and a.kind in ("first", "followup"):
        die(f"这家公司是{RELATIONS[co['relation']]}，不写开发信；老客户维护用 --kind care")
    contact = None
    if a.contact_email:
        contact = one(c.execute("SELECT * FROM contacts WHERE email=? AND company_id=?",
                                (a.contact_email.strip().lower(), co["id"])))
        if not contact:
            die(f"这家公司下没有这个联系人邮箱：{a.contact_email}")
        if contact["opted_out"]:
            die("这个联系人已退订或拒绝")
        if a.channel == "email" and not email_usable(contact):
            why = {"tool_derived": "推导出的邮箱必须邮箱级验证为 valid（不能是全收型）",
                   "tool_found": "查询工具里找到的邮箱可能是离职旧邮箱，要先做邮箱级验证（valid 或 accept_all）"
                   }.get(contact["email_source_type"], f"邮箱状态为 {contact['email_status']}，先用 verify_email.py 检查")
            die(f"这个邮箱现在不能用：{why}")
    elif getattr(a, "contact_whatsapp", None):
        wa = re.sub(r"[\s().-]+", "", a.contact_whatsapp)
        contact = one(c.execute("SELECT * FROM contacts WHERE replace(replace(whatsapp,' ',''),'-','')=? AND company_id=?", (wa, co["id"])))
    elif a.channel == "whatsapp":
        contact = one(c.execute("SELECT * FROM contacts WHERE company_id=? AND whatsapp IS NOT NULL AND opted_out=0 ORDER BY id LIMIT 1", (co["id"],)))
    body = Path(a.body_file).read_text(encoding="utf-8") if a.body_file else a.body
    if not body:
        die("需要 --body 或 --body-file")
    if a.kind == "first" and not a.evidence:
        die("首封开发信必须用 --evidence 列出个性化内容依据的 fact 编号或网址")
    if a.kind == "first" and a.channel == "email" and (co.get("country") or "").strip().lower() in NO_COLD_EMAIL \
            and not a.consented:
        die("德国、奥地利发营销邮件要对方事先同意（B2B 也一样），冷邮件可能招来律师警告函。改用电话、展会、或用户本人在 LinkedIn 联系；"
            "对方已经同意（比如展会上给了名片说可以发资料）时加 --consented，并在 --evidence 里写明同意的来源")
    cur = c.execute("""INSERT INTO outreach(company_id,contact_id,channel,kind,status,subject,body,evidence,angle,signal_id,
                       message_id,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (co["id"], contact["id"] if contact else None, a.channel, a.kind, "draft", a.subject, body,
                     a.evidence, a.angle, a.signal_id, getattr(a, "message_id", None), now()))
    if a.kind == "first":
        advance(c, co["id"], "drafted", "首封草稿")
    if a.signal_id:
        c.execute("UPDATE signals SET status='used' WHERE id=?", (a.signal_id,))
    c.commit()
    out({"ok": True, "outreach_id": cur.lastrowid, "status": "draft", "check_status": "pending",
         "next": f"运行 check_claims.py 核对硬事实，再 outreach-check --id {cur.lastrowid} 记结果；用户亲自发出后 outreach-update --status sent"})


# 开发信跟进节奏（与 outreach/references/follow-up-cadence.md 一致）：4 步跨越约 30 天
# 发出第 n 封后，隔几天、下一封带什么；4 封跟进都没回复转培育，90 天后带新东西再联系
CADENCE = {
    1: (4, "跟进 1（第 4 天，同一线程）：轻碰确认是否找对人，或补一个产品/包装细节"),
    2: (6, "跟进 2（第 10 天，同一线程）：换切入角度，补一条新款、合规或交付价值"),
    3: (8, "跟进 3（第 18 天，同一线程）：极简两句话，问是否由其他同事负责这个品类"),
    4: (12, "跟进 4（第 30 天，收尾）：礼貌收尾，留一个以后换季/上新再联系的理由"),
}
NURTURE_DAYS = 90


def next_after_send(c, co, kind):
    """按信的类型和已发封数，返回 (隔几天, 下一步)。只在开发信阶段推进到"已联系"。"""
    if kind in ("first", "followup"):
        advance(c, co["id"], "contacted", "已发出")
        n = one(c.execute("SELECT COUNT(*) n FROM outreach WHERE company_id=? AND kind IN ('first','followup') "
                          "AND sent_at IS NOT NULL", (co["id"],)))["n"]
        if n in CADENCE:
            d, act = CADENCE[n]
            return d, f"{d} 天内没回复 → {act}"
        set_stage(c, co["id"], "nurture", "四封跟进都没回复，转培育")
        return NURTURE_DAYS, "培育：90 天后带新东西再联系一次（新款、新一季价目表）；没有新东西就不发"
    if kind == "quote":
        advance(c, co["id"], "quoted", "报价已发")
        return 5, "跟进报价：问是否收到、有没有要调整的规格或数量"
    if kind == "reply":
        return 3, "等对方回复；3 天没回就补一句跟进"
    if kind == "care":
        if co.get("relation") == "existing_customer":
            return 30, "老客户例行联系：带一样新东西"
        ever = one(c.execute("SELECT COUNT(*) n FROM outreach WHERE company_id=? AND replied_at IS NOT NULL", (co["id"],)))["n"]
        if not ever:
            return None, "从没回过信：培育联系已做过一次，归档；监控有新信号再联系"
        return NURTURE_DAYS, "培育：按对方说的时间或 90 天后带新东西再联系；没有新东西就不发"
    return 4, "跟进"


def cmd_outreach_check(c, a):
    if not one(c.execute("SELECT id FROM outreach WHERE id=?", (a.id,))):
        die(f"没有这条触达记录：{a.id}")
    c.execute("UPDATE outreach SET check_status=?, check_note=? WHERE id=?", (a.result, a.note, a.id))
    c.commit()
    out({"ok": True, "outreach_id": a.id, "check_status": a.result})


def cmd_outreach_update(c, a):
    o = one(c.execute("SELECT * FROM outreach WHERE id=?", (a.id,)))
    if not o:
        die(f"没有这条触达记录：{a.id}")
    co = one(c.execute("SELECT * FROM companies WHERE id=?", (o["company_id"],)))
    ts = now()
    c.execute("UPDATE outreach SET status=? WHERE id=?", (a.status, a.id))
    nd = parse_date(a.next_date) if a.next_date else None
    warn = None
    if a.status == "sent":
        if o["check_status"] != "pass":
            warn = "这封信还没通过发送前检查（check_status 不是 pass），请确认用户已经核对过"
        c.execute("UPDATE outreach SET sent_at=COALESCE(sent_at,?) WHERE id=?", (ts, a.id))
        days, action = next_after_send(c, co, o["kind"])
        nd = nd or (parse_date(f"+{days}") if days is not None else None)
        c.execute("UPDATE companies SET next_action=?, next_action_date=?, updated_at=? WHERE id=?",
                  (a.next_action or action, nd, ts, co["id"]))
    elif a.status == "replied":
        c.execute("UPDATE outreach SET replied_at=?, reply_summary=? WHERE id=?", (ts, a.reply_summary, a.id))
        if a.reply_priority:
            c.execute("UPDATE companies SET priority_after_reply=? WHERE id=?", (a.reply_priority, co["id"]))
        advance(c, co["id"], "replied", "对方回复")
        c.execute("UPDATE companies SET next_action=?, next_action_date=?, updated_at=? WHERE id=?",
                  (a.next_action or "24 小时内回复对方，问清用量、目标价、用途", nd or today(), ts, co["id"]))
    elif a.status == "bounced":
        if o["contact_id"]:
            c.execute("UPDATE contacts SET email_status='invalid', email_checked_at=? WHERE id=?", (ts, o["contact_id"]))
        c.execute("UPDATE companies SET next_action=?, next_action_date=?, updated_at=? WHERE id=?",
                  ("邮箱退信：换联系人或换渠道", nd or today(), ts, co["id"]))
    elif a.status == "opted_out":
        if o["contact_id"]:
            c.execute("UPDATE contacts SET opted_out=1 WHERE id=?", (o["contact_id"],))
        c.execute("UPDATE companies SET opted_out=1, next_action=NULL, next_action_date=NULL, updated_at=? WHERE id=?",
                  (ts, co["id"]))
    c.commit()
    out({"ok": True, "outreach_id": a.id, "status": a.status, "warning": warn,
         "company": brief(one(c.execute("SELECT * FROM companies WHERE id=?", (co["id"],))))})


def parse_ids(spec: str) -> list:
    ids = []
    for part in (spec or "").replace("，", ",").split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a_, b_ = part.split("-", 1)
            ids += list(range(int(a_), int(b_) + 1))
        else:
            ids.append(int(part))
    return ids


def cmd_send_list(c, a):
    """今天要发的信，汇成一份清单：用户照着发，发完回一句"1-15 发了，7 没发"。"""
    rs = rows(c.execute(
        "SELECT o.id, o.channel, o.kind, o.subject, o.body, o.angle, o.check_status, co.domain, co.name, co.country, co.timezone, "
        "ct.email, ct.whatsapp, ct.name cname "
        "FROM outreach o JOIN companies co ON co.id=o.company_id LEFT JOIN contacts ct ON ct.id=o.contact_id "
        "WHERE o.status='draft' AND co.opted_out=0 ORDER BY CASE o.kind WHEN 'reply' THEN 0 WHEN 'quote' THEN 1 "
        "WHEN 'followup' THEN 2 ELSE 3 END, o.id"))
    kinds = {"first": "首封", "followup": "跟进", "reply": "回复", "quote": "报价", "care": "维护"}
    lines = [f"# 今日发信清单 {today()}", "",
             "逐封读一遍、需要就改，从发信邮箱发出（或运行 mail_sync.py push-drafts 推送到草稿箱/导出 .eml）。发完回复一句：\"1-15 发了，7 没发\"。",
             "检查没通过的（✗）先别发。", ""]
    for r in rs:
        mark = "✓" if r["check_status"] == "pass" else "✗ 检查未通过" if r["check_status"] == "fail" else "？未检查"
        target = r["email"] or (f"WhatsApp: {r['whatsapp']}" if r["whatsapp"] else "（没有联系方式）")
        win = send_window_for(r["country"], r["timezone"])
        lines += [f"## #{r['id']}｜{kinds.get(r['kind'], r['kind'])}（{r['channel']}）｜{r['name'] or r['domain']}（{r['country'] or ''}）｜{mark}",
                  f"- 收件人：{target}" + (f"｜时区：{win}" if win else ""),
                  f"- 为什么写这家：{r['angle'] or '—'}",
                  f"- 标题：{r['subject'] or ''}", "", r["body"] or "", "", "---", ""]
    if not rs:
        lines.append("今天没有待发的信。")
    p = data_dir() / "reports" / f"send-{today()}.md"
    p.write_text("\n".join(lines), encoding="utf-8")
    out({"file": str(p), "count": len(rs), "not_passed": [r["id"] for r in rs if r["check_status"] != "pass"]})


def cmd_mark_sent(c, a):
    """批量记"已发送"：--ids 1-15,17；没发的可以用 --skip 列出来，只是记在结果里提醒。"""
    import contextlib
    import io
    done, missing, warn = [], [], []
    skip = set(parse_ids(a.skip)) if a.skip else set()
    for i in parse_ids(a.ids):
        if i in skip:
            continue
        o = one(c.execute("SELECT id, status, check_status FROM outreach WHERE id=?", (i,)))
        if not o:
            missing.append(i)
            continue
        if o["status"] == "sent":
            continue
        ns = argparse.Namespace(id=i, status="sent", next_date=None, next_action=None, reply_summary=None, reply_priority=None)
        with contextlib.redirect_stdout(io.StringIO()):
            cmd_outreach_update(c, ns)
        done.append(i)
        if o["check_status"] != "pass":
            warn.append(i)
    out({"ok": True, "marked_sent": done, "not_found": missing, "skipped": sorted(skip),
         "sent_without_passing_check": warn})


# ---------------------------------------------------------------- 命令：监控与信号
def cmd_watch_add(c, a):
    co = need_company(c, a.domain) if a.domain else None
    try:
        c.execute("INSERT INTO watch_targets(company_id,url,kind,label) VALUES(?,?,?,?)",
                  (co["id"] if co else None, a.url, a.kind, a.label))
    except sqlite3.IntegrityError:
        out({"status": "duplicate", "url": a.url})
        return
    c.commit()
    out({"ok": True, "url": a.url, "kind": a.kind})


def cmd_watch_list(c, a):
    out(rows(c.execute("SELECT w.id, w.url, w.kind, w.label, w.last_checked_at, w.active, co.domain, co.relation "
                       "FROM watch_targets w LEFT JOIN companies co ON co.id=w.company_id ORDER BY w.id")))


def add_signal(c, company_id, subject, kind, title, detail=None, source_url=None):
    cur = c.execute("INSERT INTO signals(company_id,subject,kind,title,detail,source_url,detected_at) VALUES(?,?,?,?,?,?,?)",
                    (company_id, subject, kind, title, detail, source_url, now()))
    if company_id:
        co = one(c.execute("SELECT * FROM companies WHERE id=?", (company_id,)))
        early = co and co["stage"] in ("new", "contact_found", "researched", "drafted", "contacted", "nurture", "closed", "repeat")
        if co and early and co["relation"] in ("prospect", "existing_customer") and not co["opted_out"]:
            nxt = ("新信号：{} → company-research 更新档案，再 outreach" if co["relation"] == "prospect"
                   else "老客户新动态：{} → customer-care").format(title)
            c.execute("UPDATE companies SET next_action=?, next_action_date=?, updated_at=? WHERE id=?",
                      (nxt, today(), now(), company_id))
    return cur.lastrowid


def cmd_signal_add(c, a):
    co = find_company(c, a.domain) if a.domain else None
    sid = add_signal(c, co["id"] if co else None, a.subject, a.kind, a.title, a.detail, a.source_url)
    c.commit()
    out({"ok": True, "signal_id": sid})


def cmd_signal_list(c, a):
    q, v = "1=1", []
    if a.status:
        q += " AND s.status=?"
        v.append(a.status)
    out(rows(c.execute(f"SELECT s.*, co.domain, co.name, co.relation FROM signals s LEFT JOIN companies co ON "
                       f"co.id=s.company_id WHERE {q} ORDER BY s.id DESC LIMIT ?", (*v, a.limit))))


def cmd_signal_update(c, a):
    c.execute("UPDATE signals SET status=? WHERE id=?", (a.status, a.id))
    c.commit()
    out({"ok": True, "signal_id": a.id, "status": a.status})


# ---------------------------------------------------------------- 命令：查看
def cmd_show(c, a):
    co = need_company(c, a.domain)
    cid = co["id"]
    co["stage_cn"] = STAGES.get(co["stage"], ("",))[0]
    co["score_detail"] = json.loads(co["score_detail"]) if co["score_detail"] else None
    contacts = rows(c.execute("SELECT * FROM contacts WHERE company_id=? ORDER BY id", (cid,)))
    for ct in contacts:
        ct["usable"] = email_usable(ct)
    out({"company": co,
         "facts": rows(c.execute("SELECT id,field,value,kind,source_url,basis,collected_at FROM facts WHERE company_id=? ORDER BY id", (cid,))),
         "research": one(c.execute("SELECT * FROM research WHERE company_id=?", (cid,))),
         "contacts": contacts,
         "outreach": rows(c.execute("SELECT id,channel,kind,status,check_status,subject,body,evidence,angle,message_id,created_at,sent_at,"
                                    "replied_at,reply_summary FROM outreach WHERE company_id=? ORDER BY id", (cid,))),
         "quotes": rows(c.execute("SELECT * FROM quotes WHERE company_id=? ORDER BY id DESC", (cid,))),
         "samples": rows(c.execute("SELECT * FROM samples WHERE company_id=? ORDER BY id DESC", (cid,))),
         "orders": rows(c.execute("SELECT * FROM orders WHERE company_id=? ORDER BY id DESC", (cid,))),
         "signals": rows(c.execute("SELECT id,kind,title,source_url,detected_at,status FROM signals WHERE company_id=? ORDER BY id DESC LIMIT 10", (cid,))),
         "decisions": rows(c.execute("SELECT verdict,reason,evidence_url,decided_by,ts FROM decisions WHERE company_id=? ORDER BY id", (cid,))),
         "stage_log": rows(c.execute("SELECT from_stage,to_stage,note,ts FROM stage_log WHERE company_id=? ORDER BY id", (cid,))),
         "attempts": rows(c.execute("SELECT ts,kind,provider,outcome,value,verified,credits,note FROM attempts WHERE company_id=? "
                                    "ORDER BY id DESC LIMIT 30", (cid,)))})


# ---------------------------------------------------------------- 命令：主动询盘快车道、报价/样品/订单闭环
def cmd_inbound_add(c, a):
    """主动询盘（Inbound RFQ）快车道：跳过冷开发配额，直接进入 replied 队列，24 小时内优先处理。"""
    raw = a.url or (f"wa:{a.whatsapp}" if a.whatsapp else (f"manual:{re.sub(r'[^a-z0-9]+', '_', (a.name or a.email or 'rfq').lower()).strip('_')}"))
    try:
        key, _ = resolve_key(raw, True)
    except ValueError as e:
        die(str(e))
    ts = now()
    co = find_company(c, key)
    if not co:
        is_handle = normalize_handle(raw) is not None
        website = None if is_handle else (raw if re.match(r"^https?://", raw.strip(), re.I) else "https://" + host_of(raw))
        tz = infer_timezone(a.country)
        cur = c.execute(
            """INSERT INTO companies(domain,name,country,website,verdict,verdict_reason,stage,stage_changed_at,
               priority_after_reply,source,next_action,next_action_date,notes,created_at,updated_at,timezone)
               VALUES(?,?,?,?,'yes','主动询盘','replied',?,?,?,?,?,?,?,?,?)""",
            (key, a.name, a.country, website, ts, a.priority, a.source,
             f"主动询盘待回复（24h内）：{a.product or ''}".strip(), today(), a.missing, ts, ts, tz))
        cid = cur.lastrowid
    else:
        cid = co["id"]
        advance(c, cid, "replied", "收到主动询盘")
        c.execute("UPDATE companies SET priority_after_reply=?, next_action=?, next_action_date=?, updated_at=? WHERE id=?",
                  (a.priority, f"主动询盘待回复（24h内）：{a.product or ''}".strip(), today(), ts, cid))
    contact_id = None
    if a.email or a.whatsapp or a.contact_name:
        email = a.email.strip().lower() if a.email else None
        ex_ct = one(c.execute("SELECT id FROM contacts WHERE email=?", (email,))) if email else None
        if ex_ct:
            contact_id = ex_ct["id"]
        else:
            cur = c.execute("""INSERT INTO contacts(company_id,name,email,email_source_type,email_source,email_status,
                               whatsapp,source_url,created_at) VALUES(?,?,?,?,?,?,?,?,?)""",
                            (cid, a.contact_name, email, "public_page" if email else None, a.source,
                             "valid" if email else "unknown", a.whatsapp, a.source, ts))
            contact_id = cur.lastrowid
    cur = c.execute("""INSERT INTO outreach(company_id,contact_id,channel,kind,status,subject,body,replied_at,reply_summary,created_at)
                       VALUES(?,?,?,'reply','replied',?,?,?,?,?)""",
                    (cid, contact_id, a.channel, f"Inbound RFQ: {a.product or a.name or key}", a.summary, ts, a.summary, ts))
    c.commit()
    out({"ok": True, "company_id": cid, "domain": key, "outreach_id": cur.lastrowid, "stage": "replied",
         "priority": a.priority, "next": "跳过冷邮件配额；请立即做背调（deal-guard）、补全缺失报价参数并回复"})


def cmd_quote_add(c, a):
    co = need_company(c, a.domain)
    total = a.total if a.total is not None else (round(a.quantity * a.unit_price, 2) if a.quantity and a.unit_price else None)
    valid_until = parse_date(a.valid_until) if a.valid_until else parse_date("+30")
    cur = c.execute("""INSERT INTO quotes(company_id,quote_no,product,quantity,unit,unit_price,currency,incoterm,
                       total_amount,valid_until,file_path,status,note,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (co["id"], a.quote_no, a.product, a.quantity, a.unit, a.unit_price, a.currency, a.incoterm,
                     total, valid_until, a.file, a.status, a.note, now()))
    if a.status == "sent":
        advance(c, co["id"], "quoted", f"报价单 {a.quote_no or cur.lastrowid}")
        c.execute("UPDATE companies SET next_action=?, next_action_date=?, updated_at=? WHERE id=?",
                  ("跟进报价：确认是否收到及数量/规格调整", parse_date("+5"), now(), co["id"]))
    c.commit()
    out({"ok": True, "quote_id": cur.lastrowid, "domain": co["domain"], "total_amount": total, "valid_until": valid_until})


def cmd_quote_list(c, a):
    q, v = "1=1", []
    if a.domain:
        q += " AND q.company_id=?"
        v.append(need_company(c, a.domain)["id"])
    if a.status:
        q += " AND q.status=?"
        v.append(a.status)
    out(rows(c.execute(f"SELECT q.*, co.domain, co.name company_name FROM quotes q JOIN companies co ON co.id=q.company_id WHERE {q} ORDER BY q.id DESC LIMIT ?", (*v, a.limit))))


def cmd_sample_add(c, a):
    co = need_company(c, a.domain)
    ts = now()
    sent_at = parse_date(a.sent_at) if a.sent_at else (today() if a.status == "sent" else None)
    cur = c.execute("""INSERT INTO samples(company_id,product,qty,fee,currency,paid,carrier,tracking_no,sent_at,
                       feedback_items,status,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (co["id"], a.product, a.qty, a.fee, a.currency, 1 if a.paid else 0, a.carrier, a.tracking_no,
                     sent_at, a.feedback_items, a.status, ts, ts))
    if a.status == "sent":
        advance(c, co["id"], "sample", f"寄样 {a.tracking_no or ''}".strip())
        c.execute("UPDATE companies SET next_action=?, next_action_date=?, updated_at=? WHERE id=?",
                  (f"跟进样品签收与反馈（运单 {a.tracking_no or '待补'}）", parse_date("+7"), ts, co["id"]))
    c.commit()
    out({"ok": True, "sample_id": cur.lastrowid, "domain": co["domain"], "status": a.status})


def cmd_sample_update(c, a):
    s = one(c.execute("SELECT * FROM samples WHERE id=?", (a.id,)))
    if not s:
        die(f"没有这条样品记录：{a.id}")
    sets, vals = [], []
    for arg, col in (("status", "status"), ("carrier", "carrier"), ("tracking_no", "tracking_no"), ("feedback", "feedback")):
        val = getattr(a, arg)
        if val is not None:
            sets.append(f"{col}=?"); vals.append(val)
    if a.paid:
        sets.append("paid=1")
    if a.delivered_at:
        sets.append("delivered_at=?"); vals.append(parse_date(a.delivered_at))
    if not sets:
        die("没有要更新的字段")
    sets.append("updated_at=?"); vals.append(now())
    c.execute(f"UPDATE samples SET {', '.join(sets)} WHERE id=?", (*vals, a.id))
    c.commit()
    out({"ok": True, "sample_id": a.id})


def cmd_sample_list(c, a):
    q, v = "1=1", []
    if a.domain:
        q += " AND s.company_id=?"
        v.append(need_company(c, a.domain)["id"])
    if a.status:
        q += " AND s.status=?"
        v.append(a.status)
    out(rows(c.execute(f"SELECT s.*, co.domain, co.name company_name FROM samples s JOIN companies co ON co.id=s.company_id WHERE {q} ORDER BY s.id DESC LIMIT ?", (*v, a.limit))))


def cmd_order_add(c, a):
    co = need_company(c, a.domain)
    ts = now()
    dep_at = parse_date(a.deposit_paid_at) if a.deposit_paid_at else None
    bal_at = parse_date(a.balance_paid_at) if a.balance_paid_at else None
    etd = parse_date(a.etd) if a.etd else None
    eta = parse_date(a.eta) if a.eta else None
    reorder = parse_date(a.reorder_date) if a.reorder_date else None
    if not reorder and eta:
        reorder = (dt.date.fromisoformat(eta) + dt.timedelta(days=60)).isoformat()
    bal_amt = a.balance if a.balance is not None else (round((a.total or 0) - (a.deposit or 0), 2) if a.total else 0)
    cur = c.execute("""INSERT INTO orders(company_id,pi_no,product,quantity,total_amount,currency,incoterm,
                       deposit_amount,deposit_paid_at,balance_amount,balance_paid_at,etd,eta,reorder_date,
                       status,note,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (co["id"], a.pi_no, a.product, a.quantity, a.total, a.currency, a.incoterm,
                     a.deposit or 0, dep_at, bal_amt, bal_at, etd, eta, reorder, a.status, a.note, ts, ts))
    stage_map = {"confirmed": "won", "production": "production", "shipped": "shipped", "closed": "closed"}
    if a.status in stage_map:
        advance(c, co["id"], stage_map[a.status], f"订单 {a.pi_no or cur.lastrowid}")
    c.commit()
    out({"ok": True, "order_id": cur.lastrowid, "domain": co["domain"], "balance_amount": bal_amt, "reorder_date": reorder})


def cmd_order_update(c, a):
    o = one(c.execute("SELECT * FROM orders WHERE id=?", (a.id,)))
    if not o:
        die(f"没有这条订单记录：{a.id}")
    sets, vals = [], []
    for arg, col in (("status", "status"), ("note", "note")):
        val = getattr(a, arg)
        if val is not None:
            sets.append(f"{col}=?"); vals.append(val)
    for arg, col in (("deposit_paid_at", "deposit_paid_at"), ("balance_paid_at", "balance_paid_at"),
                     ("etd", "etd"), ("eta", "eta"), ("reorder_date", "reorder_date")):
        val = getattr(a, arg)
        if val is not None:
            sets.append(f"{col}=?"); vals.append(parse_date(val) or None)
    if a.eta and not a.reorder_date and not o["reorder_date"]:
        sets.append("reorder_date=?"); vals.append((dt.date.fromisoformat(parse_date(a.eta)) + dt.timedelta(days=60)).isoformat())
    if not sets:
        die("没有要更新的字段")
    sets.append("updated_at=?"); vals.append(now())
    c.execute(f"UPDATE orders SET {', '.join(sets)} WHERE id=?", (*vals, a.id))
    stage_map = {"confirmed": "won", "production": "production", "shipped": "shipped", "closed": "closed"}
    if a.status in stage_map:
        advance(c, o["company_id"], stage_map[a.status], f"订单 #{a.id} 更新为 {a.status}")
    c.commit()
    out({"ok": True, "order_id": a.id})


def cmd_order_list(c, a):
    q, v = "1=1", []
    if a.domain:
        q += " AND o.company_id=?"
        v.append(need_company(c, a.domain)["id"])
    if a.status:
        q += " AND o.status=?"
        v.append(a.status)
    out(rows(c.execute(f"SELECT o.*, co.domain, co.name company_name FROM orders o JOIN companies co ON co.id=o.company_id WHERE {q} ORDER BY o.id DESC LIMIT ?", (*v, a.limit))))


def next_for(c, co: dict) -> dict:
    st = co["stage"] or "new"
    cn, step, days = STAGES.get(st, ("?", "?", None))
    usable = [ct for ct in rows(c.execute("SELECT * FROM contacts WHERE company_id=?", (co["id"],))) if email_usable(ct)]
    has_research = bool(one(c.execute("SELECT 1 x FROM research WHERE company_id=?", (co["id"],))))
    drafts = one(c.execute("SELECT COUNT(*) n FROM outreach WHERE company_id=? AND status='draft'", (co["id"],)))["n"]
    stale = None
    if days and co.get("stage_changed_at"):
        age = (dt.date.today() - dt.date.fromisoformat(co["stage_changed_at"][:10])).days
        if age > days:
            stale = f"已在「{cn}」停留 {age} 天，超过 {days} 天"
    if co["opted_out"] or co["relation"] in ("competitor", "do_not_contact"):
        step = "不再触达"
    elif st == "new" and co.get("grade") in ("B", "C"):
        step = f"{co['grade']} 级：按匹配分排队，contact-finder 找采购决策人的邮箱"
    elif st == "researched" and not usable:
        step = "没有可用邮箱：先 contact-finder 补联系方式或换渠道"
    return {"domain": co["domain"], "stage": st, "stage_cn": cn, "next_step": co.get("next_action") or step,
            "default_step": step, "due": co.get("next_action_date"), "stale": stale, "usable_contacts": len(usable),
            "has_research": has_research, "drafts_pending": drafts, "conflict": co.get("conflict_note")}


def cmd_next(c, a):
    out(next_for(c, need_company(c, a.domain)))


def cmd_list(c, a):
    q, v = ["1=1"], []
    if a.campaign:
        q.append("campaign_id=?")
        v.append(get_campaign(c, a.campaign)["id"])
    for col in ("stage", "grade", "relation"):
        val = getattr(a, col)
        if val:
            q.append(f"{col}=?")
            v.append(val)
    if a.verdict == "none":
        q.append("verdict IS NULL")
    elif a.verdict:
        q.append("verdict=?")
        v.append(a.verdict)
    out(rows(c.execute(f"SELECT id,domain,name,country,relation,verdict,grade,score,stage,next_action,next_action_date,"
                       f"batch,found_by_pass FROM companies WHERE {' AND '.join(q)} ORDER BY COALESCE(score,-1) DESC, id "
                       f"LIMIT ?", (*v, a.limit))))


def cmd_examples(c, a):
    res = []
    for d in rows(c.execute("SELECT * FROM decisions WHERE decided_by='user' ORDER BY id DESC LIMIT ?", (a.limit,))):
        co = one(c.execute("SELECT domain,name FROM companies WHERE id=?", (d["company_id"],)))
        ai = one(c.execute("SELECT verdict,reason FROM decisions WHERE company_id=? AND decided_by='ai' AND id<? "
                           "ORDER BY id DESC LIMIT 1", (d["company_id"], d["id"])))
        res.append({"domain": co["domain"], "name": co["name"], "ai_verdict": ai["verdict"] if ai else None,
                    "ai_reason": ai["reason"] if ai else None, "user_verdict": d["verdict"], "user_reason": d["reason"]})
    out({"user_corrections": res, "hint": "把这些改判写进 icp.md 的正例、反例，并修改对应条款" if res else "还没有用户改判"})


# ---------------------------------------------------------------- 今日队列、概况、周报
USABLE_SQL = ("ct.opted_out=0 AND ct.email IS NOT NULL AND ((ct.email_source_type='tool_derived' AND ct.email_status='valid') "
              "OR (ct.email_source_type='tool_found' AND ct.email_status IN ('valid','accept_all')) "
              "OR (COALESCE(ct.email_source_type,'') NOT IN ('tool_derived','tool_found') AND ct.email_status IN ('valid','mx_ok','accept_all')))")


def funnel(c, cid=None) -> dict:
    w, v = ("AND co.campaign_id=?", [cid]) if cid else ("", [])
    q = lambda sql: one(c.execute(sql, v))["n"]
    contacted = q(f"SELECT COUNT(DISTINCT o.company_id) n FROM outreach o JOIN companies co ON co.id=o.company_id "
                  f"WHERE o.sent_at IS NOT NULL AND o.kind IN ('first','followup') {w}")
    replied = q(f"SELECT COUNT(DISTINCT o.company_id) n FROM outreach o JOIN companies co ON co.id=o.company_id "
                f"WHERE o.replied_at IS NOT NULL AND o.kind IN ('first','followup') {w}")
    f = {"companies": q(f"SELECT COUNT(*) n FROM companies co WHERE relation='prospect' {w}"),
         "targets": q(f"SELECT COUNT(*) n FROM companies co WHERE verdict='yes' AND relation='prospect' {w}"),
         "maybe": q(f"SELECT COUNT(*) n FROM companies co WHERE verdict='maybe' AND relation='prospect' {w}"),
         "with_email": q(f"SELECT COUNT(DISTINCT co.id) n FROM companies co JOIN contacts ct ON ct.company_id=co.id "
                         f"WHERE co.verdict='yes' AND {USABLE_SQL} {w}"),
         "contacted": contacted, "replied": replied,
         "won": q(f"SELECT COUNT(*) n FROM companies co WHERE stage IN ('won','production','shipped','closed','repeat') "
                  f"AND relation='prospect' {w}")}
    f["reply_rate"] = round(replied / contacted, 3) if contacted else None
    f["note"] = "样本少于 20 家，回复率仅供参考" if 0 < contacted < 20 else None
    return f


def score_warning(c, cid=None):
    w, v = ("AND campaign_id=?", (cid,)) if cid else ("", ())
    gs = [r["grade"] for r in rows(c.execute(f"SELECT grade FROM companies WHERE verdict='yes' AND grade IS NOT NULL {w}", v))]
    if len(gs) >= 10 and gs.count("S") / len(gs) > 0.3:
        return f"评分区分度不够：{round(gs.count('S') / len(gs) * 100)}% 是 S 级，超过三成。把分数拉开。"
    return None


def send_limit_default() -> int:
    try:
        return int(os.environ.get("TRADE_DAILY_SEND_LIMIT") or 50)
    except ValueError:
        return 50


NO_COLD_EMAIL = {"de", "deu", "germany", "deutschland", "德国", "at", "aut", "austria", "österreich", "oesterreich", "奥地利"}


def mailbox_capacity(c) -> tuple:
    """按发信邮箱的启用日期算今天能发多少：前 2 周 0 封，第 3 周 20 封，之后每周加 10 封，第 6 周起最多 50 封；公司主域名邮箱固定 10 封。"""
    total, parts = 0, []
    for m in rows(c.execute("SELECT * FROM mailboxes ORDER BY started")):
        try:
            days = (dt.date.today() - dt.date.fromisoformat(m["started"][:10])).days
        except ValueError:
            days = 0
        if m["main_domain"]:
            cap, why = 10, "主域名，固定 10 封"
        elif days < 14:
            cap, why = 0, f"养号第 {days + 1} 天，前 2 周不发开发信"
        elif days < 35:
            week = days // 7 + 1
            cap, why = 20 + (week - 3) * 10, f"第 {week} 周"
        else:
            cap, why = 50, "已养好"
        total += cap
        parts.append(f"{m['email']} {cap} 封（{why}）")
    return total, parts


def cmd_mailbox_add(c, a):
    started = parse_date(a.started) if a.started else today()
    c.execute("INSERT OR REPLACE INTO mailboxes(email,started,main_domain,note) VALUES(?,?,?,?)",
              (a.email.strip().lower(), started, 1 if a.main_domain else 0, a.note))
    c.commit()
    total, parts = mailbox_capacity(c)
    out({"ok": True, "email": a.email, "started": started, "today_capacity": total, "mailboxes": parts})


def cmd_mailbox_list(c, a):
    total, parts = mailbox_capacity(c)
    out({"today_capacity": total, "mailboxes": parts,
         "note": "没登记发信邮箱时，今日额度为 0：先 db.py mailbox-add --email <邮箱> --started <开始养号的日期>"})


def send_budget(c, cid, limit_send) -> dict:
    """每天发信总量（首封 + 跟进 + 培育 + 回复）有上限：先保证到期跟进，剩下的名额给新的首封。"""
    w, v = ("AND co.campaign_id=?", (cid,)) if cid else ("", ())
    t = today()
    n = lambda sql, *p: one(c.execute(sql, p))["n"]
    sent = n(f"SELECT COUNT(*) n FROM outreach o JOIN companies co ON co.id=o.company_id "
             f"WHERE substr(o.sent_at,1,10)=? AND o.channel='email' {w}", t, *v)
    due = n(f"SELECT COUNT(*) n FROM companies co WHERE co.opted_out=0 AND co.relation IN ('prospect','existing_customer') "
            f"AND co.stage IN ('contacted','nurture','quoted','sample','closed','repeat') "
            f"AND co.next_action_date IS NOT NULL AND co.next_action_date<=? {w}", t, *v)
    drafts = n(f"SELECT COUNT(*) n FROM outreach o JOIN companies co ON co.id=o.company_id "
               f"WHERE o.status='draft' AND co.opted_out=0 {w}", *v)
    first = max(0, limit_send - sent - due - drafts)
    return {"limit": limit_send, "sent_today": sent, "due_followups": due, "drafts_waiting": drafts,
            "new_first_slots": first,
            "note": "每个发信邮箱从每天 20 封起步，每周加 10 封，最多 50 封；收件箱落位测试没通过或退信率超过 2% 时，用 --send-limit 停在当前量"}


def daily_limit(c, explicit=None):
    """今天的发信上限 = 发信邮箱按养号阶梯算出的容量，不超过 50（或 TRADE_DAILY_SEND_LIMIT）；用户明确指定时以指定为准。"""
    cap, parts = mailbox_capacity(c)
    if explicit:
        return explicit, parts, "用户指定"
    if not parts:
        return 0, parts, "还没登记发信邮箱"
    return min(cap, send_limit_default()), parts, "按发信邮箱的养号阶梯"



def today_queue(c, cid, limit, limit_send=None) -> dict:
    w, v = ("AND co.campaign_id=?", (cid,)) if cid else ("", ())
    t = today()
    base = "co.opted_out=0 AND co.relation='prospect' AND co.stage NOT IN ('lost','not_fit')"
    cols = ("co.id, co.domain, co.name, co.grade, co.score, co.stage, co.next_action, co.next_action_date, "
            "co.stage_changed_at, co.conflict_note, co.relation, co.priority_after_reply")
    q = lambda sql, *p: rows(c.execute(sql, p))
    sec = {
        "signals": q(f"SELECT s.id signal_id, s.title, s.kind, s.source_url, co.domain, co.relation FROM signals s "
                     f"LEFT JOIN companies co ON co.id=s.company_id WHERE s.status='new' ORDER BY s.id LIMIT ?", limit),
        "replies": q(f"SELECT {cols} FROM companies co WHERE {base} AND co.stage='replied' {w} "
                     f"ORDER BY CASE co.priority_after_reply WHEN '高' THEN 0 WHEN '中' THEN 1 WHEN '低' THEN 2 ELSE 1 END, co.stage_changed_at LIMIT ?", *v, limit),
        "due": q(f"SELECT {cols} FROM companies co WHERE co.opted_out=0 AND co.relation IN ('prospect','existing_customer') "
                 f"AND co.stage NOT IN ('lost','not_fit') AND co.next_action_date IS NOT NULL AND co.next_action_date<=? {w} "
                 f"ORDER BY co.next_action_date LIMIT ?", t, *v, limit),
        "stale": [r for r in q(f"SELECT {cols} FROM companies co WHERE {base} AND (co.next_action_date IS NULL OR "
                               f"co.next_action_date>?) AND co.stage NOT IN ('new','replied') {w}", t, *v)
                  if STAGES.get(r["stage"], ("", "", None))[2] and r["stage_changed_at"] and
                  (dt.date.today() - dt.date.fromisoformat(r["stage_changed_at"][:10])).days > STAGES[r["stage"]][2]][:limit],
        "drafts": q(f"SELECT o.id outreach_id, o.check_status, o.subject, o.kind, co.domain FROM outreach o JOIN companies co "
                    f"ON co.id=o.company_id WHERE o.status='draft' AND co.opted_out=0 {w} ORDER BY o.id LIMIT ?", *v, limit),
        "to_write": q(f"SELECT {cols} FROM companies co WHERE {base} AND co.stage='researched' {w} ORDER BY COALESCE(co.score,-1) DESC LIMIT ?", *v, limit),
        "to_research": q(f"SELECT {cols} FROM companies co WHERE {base} AND co.stage='contact_found' {w} ORDER BY COALESCE(co.score,-1) DESC LIMIT ?", *v, limit),
        "need_contacts": q(f"SELECT {cols} FROM companies co WHERE {base} AND co.stage='new' AND co.verdict='yes' AND co.grade IN ('S','A','B') {w} "
                           f"ORDER BY COALESCE(co.fit_score,co.score,-1) DESC LIMIT ?", *v, limit),
        "unjudged": q(f"SELECT {cols} FROM companies co WHERE co.verdict IS NULL AND co.relation='prospect' {w} LIMIT ?", *v, limit),
    }
    shown = set()
    for key in ("replies", "due", "stale", "to_write", "to_research", "need_contacts", "unjudged"):
        kept = []
        for r in sec[key]:
            if r["domain"] in shown:
                continue
            shown.add(r["domain"])
            r["suggest"] = r["next_action"] or STAGES.get(r["stage"], ("", "", None))[1]
            kept.append(r)
        sec[key] = kept
    low = [q_ for q_ in quota_rows(c) if q_["remaining"] <= max(5, (q_["monthly_limit"] or 0) * 0.1)]
    lim, mparts, basis = daily_limit(c, limit_send)
    budget = send_budget(c, cid, lim)
    budget["mailboxes"], budget["basis"] = mparts, basis
    if basis == "还没登记发信邮箱":
        budget["note"] = "还没登记发信邮箱，今天不生成开发信：先 db.py mailbox-add --email <邮箱> --started <开始养号的日期>（前 2 周只养号）"
    elif mparts:
        budget["note"] = "；".join(mparts)
    claims_alert = []
    try:  # claims 里的报价、证书快到期时提醒（过期后 check_claims 会拦下信里的价格）
        import check_claims
        cl, _, found = check_claims.load_claims(data_dir() / "profile" / "claims.md")
        soon = (dt.date.today() + dt.timedelta(days=7)).isoformat()
        for x in cl if found else []:
            if x.get("end") and x["end"] <= soon:
                claims_alert.append(f"{x['text'][:40]}（{'已过期' if x.get('expired') else '到期'} {x['end']}）")
    except Exception:
        pass
    soon3 = (dt.date.today() + dt.timedelta(days=3)).isoformat()
    trade_alerts = []
    for qr in rows(c.execute("SELECT q.quote_no, q.product, q.valid_until, co.domain FROM quotes q JOIN companies co ON co.id=q.company_id WHERE q.status='sent' AND q.valid_until IS NOT NULL AND q.valid_until<=?", (soon3,))):
        trade_alerts.append(f"报价快到期：{qr['domain']} {qr['product']}（有效期至 {qr['valid_until']}）")
    for orow in rows(c.execute("SELECT o.pi_no, o.product, o.balance_amount, o.currency, o.eta, co.domain FROM orders o JOIN companies co ON co.id=o.company_id WHERE o.status='shipped' AND o.balance_amount>0 AND o.balance_paid_at IS NULL")):
        trade_alerts.append(f"尾款未收：{orow['domain']} {orow['pi_no'] or orow['product']} 欠 {orow['currency']} {orow['balance_amount']}（ETA {orow['eta'] or '未知'}，未到账不放单）")
    for rr in rows(c.execute("SELECT o.product, o.reorder_date, co.domain FROM orders o JOIN companies co ON co.id=o.company_id WHERE o.status IN ('shipped','closed') AND o.reorder_date IS NOT NULL AND o.reorder_date<=?", (soon3,))):
        trade_alerts.append(f"返单提醒：{rr['domain']} {rr['product']}（建议 {rr['reorder_date']} 联系补货）")
    sec["to_write"] = sec["to_write"][:budget["new_first_slots"]]
    return {"date": t, "funnel": funnel(c, cid), "budget": budget, "sections": sec, "warning": score_warning(c, cid),
            "quota_low": [f"{x['provider']} 剩 {x['remaining']}" for x in low], "claims_alert": claims_alert,
            "trade_alerts": trade_alerts}


TITLES = [("signals", "监控新信号"), ("replies", "新回复：24 小时内处理"), ("due", "今天到期的跟进"),
          ("stale", "停留太久的客户"), ("drafts", "待你核对和发送的草稿"), ("to_write", "可以写首封"),
          ("to_research", "待调研"), ("need_contacts", "待找联系人（按匹配分排，查询额度先给前面的）"), ("unjudged", "导入后待判断")]


def cmd_today(c, a):
    auto_backup()
    cid = get_campaign(c, a.campaign)["id"] if a.campaign else None
    d = today_queue(c, cid, a.limit, a.send_limit)
    if a.json:
        out(d)
        return
    f = d["funnel"]
    rr = f"{round(f['reply_rate'] * 100)}%" if f["reply_rate"] is not None else "—"
    lines = [f"# 今日队列 {d['date']}", "",
             f"漏斗：目标客户 {f['targets']} → 有可用邮箱 {f['with_email']} → 已联系 {f['contacted']} → 已回复 {f['replied']}"
             f"（回复率 {rr}）→ 成交 {f['won']}"]
    if f["note"]:
        lines.append(f"（{f['note']}）")
    b = d["budget"]
    lines += ["", "## 第 0 步：先对一下收件箱",
              "告诉我：昨天以来有没有退信通知、有没有人说不要再发、有没有新回复（贴发件地址或主题就行）。"
              "对完再写今天的跟进，免得给退信或拒收的人继续发。",
              "", f"今日发信额度：上限 {b['limit']} 封｜今天已发 {b['sent_today']}｜到期跟进 {b['due_followups']}｜"
              f"待发草稿 {b['drafts_waiting']}｜还能写新首封 {b['new_first_slots']} 封（{b['note']}）"]
    if d["warning"]:
        lines.append(f"⚠ {d['warning']}")
    if d.get("claims_alert"):
        lines.append("⚠ claims 快到期或已过期，请更新（过期后信里的价格会被拦下）：" + "；".join(d["claims_alert"][:6]))
    if d["quota_low"]:
        lines.append("⚠ 免费额度快用完：" + "，".join(d["quota_low"]))
    if d.get("trade_alerts"):
        lines += ["", "## 报价 / 尾款 / 返单提醒"] + [f"- ⚠ {x}" for x in d["trade_alerts"]]
    empty = True
    for key, title in TITLES:
        items = d["sections"][key]
        if not items:
            continue
        empty = False
        lines += ["", f"## {title}（{len(items)}）"]
        for r in items:
            if key == "signals":
                lines.append(f"- [信号 {r['signal_id']}] {r.get('domain') or ''} {r['title']} {r.get('source_url') or ''}".rstrip())
            elif key == "drafts":
                chk = {"pass": "已检查", "fail": "检查未通过", "pending": "未检查"}.get(r["check_status"], r["check_status"])
                lines.append(f"- #{r['outreach_id']} {r['domain']}｜{r.get('subject') or r['kind']}｜{chk}")
            elif key == "unjudged":
                lines.append(f"- {r['domain']} {r.get('name') or ''}".rstrip())
            else:
                g = f"[{r['grade']}] " if r.get("grade") else ""
                extra = f"｜⚠ {r['conflict_note']}" if r.get("conflict_note") else ""
                if r.get("priority_after_reply") and r["stage"] in ("replied", "checked", "quoted", "sample", "negotiating"):
                    extra = f"｜回复优先级 {r['priority_after_reply']}" + extra
                lines.append(f"- {g}{r['domain']} {r.get('name') or ''}｜{STAGES.get(r['stage'], ('?',))[0]}：{r['suggest']}{extra}")
    if empty:
        lines += ["", "今天没有待办。可以运行 lead-scout 找下一批客户。"]
    print("\n".join(lines))


def cmd_status(c, a):
    data = []
    for cp in rows(c.execute("SELECT * FROM campaigns ORDER BY id")):
        p = one(c.execute("SELECT COUNT(*) total, SUM(status!='exhausted') open FROM passes WHERE campaign_id=?", (cp["id"],)))
        g = {r["grade"]: r["n"] for r in rows(c.execute("SELECT grade, COUNT(*) n FROM companies WHERE campaign_id=? AND "
                                                         "verdict='yes' GROUP BY grade", (cp["id"],)))}
        data.append({"campaign": cp["name"], "country": cp["country"], "customer_type": cp["customer_type"],
                     "batch": cp["current_batch"], "passes_open": p["open"] or 0, "passes_total": p["total"], "grades": g,
                     **funnel(c, cp["id"]), "warning": score_warning(c, cp["id"])})
    pdir = data_dir() / "profile"
    setup = {k: (pdir / f).exists() for k, f in (("claims", "claims.md"), ("icp", "icp.md"), ("company", "company.md"))}
    rel = {r["relation"]: r["n"] for r in rows(c.execute("SELECT relation, COUNT(*) n FROM companies GROUP BY relation"))}
    if a.json:
        out({"profile_ready": setup, "campaigns": data, "relations": rel, "quotas": quota_rows(c), "overall": funnel(c)})
        return
    lines = ["业务档案：" + "，".join(f"{k} {'有' if v else '缺'}" for k, v in setup.items())]
    if not data:
        lines.append("还没有活动。运行 db.py setup 看上手进度和下一步。")
    else:
        lines += ["", "| 活动 | 批次 | 目标 | S/A/B/C | 有邮箱 | 已联系 | 已回复 | 成交 | 可用 Pass |", "|---|---|---|---|---|---|---|---|---|"]
        for x in data:
            gs = "/".join(str(x["grades"].get(k, 0)) for k in "SABC")
            lines.append(f"| {x['campaign']} | {x['batch']} | {x['targets']} | {gs} | {x['with_email']} | {x['contacted']} | "
                         f"{x['replied']} | {x['won']} | {x['passes_open']}/{x['passes_total']} |")
        lines += [f"⚠ {x['campaign']}：{x['warning']}" for x in data if x["warning"]]
    if rel:
        lines.append("登记：" + "，".join(f"{RELATIONS.get(k, k)} {v}" for k, v in rel.items()))
    print("\n".join(lines))


# ---------------------------------------------------------------- 新手引导进度
SETUP_CONFIRMS = {"cost": "成本和底价已算好（或用户自己有定价表）",
                  "claims": "用户已逐条核对 claims",
                  "relations": "老客户、代理、竞品已登记（或用户说没有）",
                  "calibration": "用户认可了校准批的 5 家"}


def setup_marks() -> dict:
    f = data_dir() / "profile" / "onboarding.json"
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def setup_steps(c) -> list:
    d = data_dir()
    p, marks = d / "profile", setup_marks()
    mbs = rows(c.execute("SELECT * FROM mailboxes ORDER BY started"))
    cap, parts = mailbox_capacity(c)
    if mbs:
        first = min(m["started"][:10] for m in mbs)
        try:
            ready = (dt.date.fromisoformat(first) + dt.timedelta(days=14)).isoformat()
        except ValueError:
            ready = "?"
        mb_note = "；".join(parts) + ("" if cap else f"；{ready} 起可以发首封")
    else:
        mb_note = "还没登记。新邮箱要先养 14 天才能发开发信，所以第一天就做"
    cost_files = list((d / "suppliers").glob("*-cost.md")) if (d / "suppliers").exists() else []
    search_files = list((d / "search").glob("*.md")) if (d / "search").exists() else []
    camps = one(c.execute("SELECT COUNT(*) n FROM campaigns"))["n"]
    passes = one(c.execute("SELECT COUNT(*) n FROM passes"))["n"]
    rel = one(c.execute("SELECT COUNT(*) n FROM companies WHERE relation!='prospect'"))["n"]
    found = one(c.execute("SELECT COUNT(*) n FROM companies WHERE relation='prospect'"))["n"]
    S = lambda key, title, done, how, note="", optional=False: {
        "key": key, "title": title, "done": bool(done), "how": how, "note": note, "optional": optional}
    return [
        S("mailbox", "登记发信邮箱", mbs, "带用户注册新域名邮箱、配 SPF/DKIM/DMARC，然后 db.py mailbox-add", mb_note),
        S("company", "公司和产品资料", (p / "company.md").exists(),
          "business-profile 快问卡 + 第 1 步，写 profile/company.md（重点：能接多小的单、发货方式）"),
        S("cost", "成本和底价", cost_files or marks.get("cost"),
          "supply-and-price 的 pricing.md 底价公式，从工厂报价算；用户自己有定价表时 db.py setup --confirm cost",
          "参考价要从这里算，不能凭感觉"),
        S("claims", "claims（能对客户说的事实）并由用户核对", (p / "claims.md").exists() and marks.get("claims"),
          "business-profile 第 2 步起草；用户逐条核对后 db.py setup --confirm claims",
          "已起草，等用户核对" if (p / "claims.md").exists() and not marks.get("claims") else ""),
        S("icp", "客户画像和评分规则", (p / "icp.md").exists() and (p / "scout-rules.yaml").exists(),
          "business-profile 第 3–4 步，写 icp.md 和 scout-rules.yaml"),
        S("search", "搜索手册、活动和 Search Pass", search_files and camps and passes,
          "business-profile 第 5–6 步：写 search/ 手册，campaign-add，pass-add",
          f"活动 {camps} 个，Pass {passes} 条"),
        S("relations", "登记老客户、代理、竞品", rel or marks.get("relations"),
          "business-profile 第 7 步 import-relations；用户说没有就 db.py setup --confirm relations",
          "可以以后再补", optional=True),
        S("calibration", "校准批：先找 5 家给用户看", marks.get("calibration"),
          "lead-scout 找 5 家，用户认可后 db.py setup --confirm calibration；用户改判就先改 icp.md",
          f"已找到 {found} 家" if found else ""),
        S("send", "邮箱养好，可以发首封", cap > 0, "等养号满 14 天；之后每天说“今天做什么”", mb_note if mbs else ""),
    ]


def cmd_setup(c, a):
    if a.confirm:
        f = data_dir() / "profile" / "onboarding.json"
        f.parent.mkdir(parents=True, exist_ok=True)
        marks = setup_marks()
        marks[a.confirm] = today()
        f.write_text(json.dumps(marks, ensure_ascii=False, indent=1), encoding="utf-8")
    steps = setup_steps(c)
    todo = [s for s in steps if not s["done"] and not s["optional"]]
    nxt = next((s for s in steps if not s["done"] and s["key"] != "send"), None)
    if a.json:
        out({"complete": not todo, "steps": steps, "next": nxt})
        return
    n_done = sum(s["done"] for s in steps)
    lines = [f"上手进度：{n_done}/{len(steps)}"]
    for i, s in enumerate(steps, 1):
        mark = "✅" if s["done"] else ("◻️" if s["optional"] else "⬜")
        lines.append(f"{mark} {i}. {s['title']}" + (f"（{s['note']}）" if s["note"] else ""))
    if not todo:
        lines.append("全部完成，以后每天说“今天做什么”。")
    elif nxt:
        lines.append(f"下一步：{nxt['title']} → {nxt['how']}")
    else:
        lines.append("其余都好了，等邮箱养满 14 天就能发首封；这期间可以先找客户、写草稿。")
    print("\n".join(lines))


def cmd_weekly(c, a):
    since = (dt.datetime.now() - dt.timedelta(days=a.days)).isoformat(timespec="seconds")
    cnt = lambda sql, *p: one(c.execute(sql, p))["n"]
    new_by_grade = {r["grade"] or "无": r["n"] for r in rows(c.execute(
        "SELECT grade, COUNT(*) n FROM companies WHERE created_at>=? AND relation='prospect' AND verdict='yes' GROUP BY grade", (since,)))}
    sent = cnt("SELECT COUNT(*) n FROM outreach WHERE sent_at>=?", since)
    replied = cnt("SELECT COUNT(*) n FROM outreach WHERE replied_at>=?", since)
    bounced = cnt("SELECT COUNT(*) n FROM outreach WHERE status='bounced' AND sent_at>=?", since)
    opted = cnt("SELECT COUNT(*) n FROM outreach WHERE status='opted_out' AND sent_at>=?", since)
    by = {}
    base = ("FROM outreach o JOIN companies co ON co.id=o.company_id LEFT JOIN contacts ct ON ct.id=o.contact_id "
            "WHERE o.sent_at IS NOT NULL AND o.kind IN ('first','followup')")
    for label, expr in (("grade", "co.grade"), ("pass", "co.found_by_pass"), ("angle", "o.angle"), ("role_fit", "ct.role_fit")):
        rs = rows(c.execute(f"SELECT {expr} k, COUNT(DISTINCT o.company_id) sent, COUNT(DISTINCT CASE WHEN o.replied_at "
                            f"IS NOT NULL THEN o.company_id END) rep {base} GROUP BY {expr}"))
        by[label] = [{**r, "rate": round(r["rep"] / r["sent"], 3) if r["sent"] else None} for r in rs]
    moves = rows(c.execute("SELECT to_stage, COUNT(*) n FROM stage_log WHERE ts>=? GROUP BY to_stage", (since,)))
    d = {"since": since[:10], "days": a.days, "new_targets_by_grade": new_by_grade, "sent": sent, "replied": replied,
         "bounced": bounced, "bounce_rate": round(bounced / sent, 3) if sent else None, "opted_out": opted,
         "stage_moves": {m["to_stage"]: m["n"] for m in moves}, "reply_by": by,
         "signals": cnt("SELECT COUNT(*) n FROM signals WHERE detected_at>=?", since),
         "spend": rows(c.execute("SELECT provider, ROUND(SUM(credits),2) credits, ROUND(SUM(cost),2) cost FROM attempts "
                                 "WHERE ts>=? GROUP BY provider", (since,)))}
    if a.json:
        out(d)
        return
    pct = lambda x: f"{round(x * 100)}%" if x is not None else "—"
    lines = [f"# 周报（{d['since']} 起 {a.days} 天）", "",
             "新增目标客户：" + ("，".join(f"{k} 级 {v}" for k, v in sorted(new_by_grade.items())) or "0"),
             f"发出 {sent} 封，回复 {replied}，退信 {bounced}（退信率 {pct(d['bounce_rate'])}），退订 {opted}",
             "状态推进：" + ("，".join(f"{STAGES.get(k, (k,))[0]} {v}" for k, v in d["stage_moves"].items()) or "无"),
             f"监控信号：{d['signals']} 条"]
    for label, cn in (("grade", "按分级"), ("pass", "按 Search Pass"), ("angle", "按切入角度"), ("role_fit", "按联系人角色")):
        items = [x for x in by[label] if x["sent"]]
        if items:
            name = (lambda k: ROLE_FIT.get(k, k)) if label == "role_fit" else (lambda k: k)
            lines.append(f"{cn}的回复（全部历史）：" + "；".join(f"{name(x['k']) or '未记录'} {x['rep']}/{x['sent']}" for x in items))
    if d["bounce_rate"] and d["bounce_rate"] > 0.02:
        lines.append("⚠ 退信率超过 2%：检查邮箱来源和验证环节")
    lines.append("（比较各组回复率时，每组少于 100 家只作参考，不下结论；回复质量逐家看）")
    text = "\n".join(lines)
    if a.save:
        p = data_dir() / "reports" / f"weekly-{today()}.md"
        p.write_text(text + "\n", encoding="utf-8")
        text += f"\n\n已保存：{p}"
    print(text)


# ---------------------------------------------------------------- 导入导出
def cmd_export(c, a):
    queries = {
        "companies": """SELECT co.domain, co.name, co.country, co.city, co.website, co.company_type, co.relation, co.verdict,
            co.verdict_reason, co.evidence_url, co.grade, co.score, co.score_reasons, co.channels, co.stage, co.next_action,
            co.next_action_date, ca.name campaign, co.found_by_pass, co.batch, co.opted_out, co.created_at
            FROM companies co LEFT JOIN campaigns ca ON ca.id=co.campaign_id ORDER BY co.id""",
        "contacts": """SELECT co.domain, co.name company, ct.name, ct.title, ct.role_fit, ct.email, ct.email_source_type,
            ct.email_source, ct.email_status, ct.email_checked_at, ct.phone, ct.whatsapp, ct.linkedin_url, ct.source_url,
            ct.opted_out FROM contacts ct JOIN companies co ON co.id=ct.company_id ORDER BY ct.id""",
        "outreach": """SELECT o.id, co.domain, ct.email, o.channel, o.kind, o.status, o.check_status, o.subject, o.angle,
            o.created_at, o.sent_at, o.replied_at, o.reply_summary FROM outreach o JOIN companies co ON co.id=o.company_id
            LEFT JOIN contacts ct ON ct.id=o.contact_id ORDER BY o.id""",
    }
    cur = c.execute(queries[a.what])
    cols = [x[0] for x in cur.description]
    data = cur.fetchall()
    path = Path(a.out).expanduser()
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(cols)
        w.writerows([tuple(r) for r in data])
    out({"ok": True, "file": str(path), "rows": len(data)})


HEADER_ALIASES = {"url": ["domain", "website", "url", "site", "web", "homepage", "域名", "网址", "官网", "网站"],
                  "name": ["name", "company", "company name", "company_name", "importer", "consignee", "公司", "公司名", "公司名称", "名称"],
                  "country": ["country", "国家"], "city": ["city", "城市"]}


def cmd_import_csv(c, a):
    camp = get_campaign(c, a.campaign)
    with open(a.file, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        cols = {k: None for k in HEADER_ALIASES}
        for h in reader.fieldnames or []:
            for k, al in HEADER_ALIASES.items():
                if cols[k] is None and h.strip().lower() in al:
                    cols[k] = h
        if not cols["url"]:
            die("找不到域名或网址列（domain、website、url、域名、网址、官网）。只有公司名的名单，先让 lead-scout 找到官网再导入。",
                headers=reader.fieldnames)
        added, dup, plat, bad, known, same = 0, 0, [], [], [], []
        ts = now()
        for r in reader:
            raw = (r.get(cols["url"]) or "").strip()
            if not raw:
                continue
            try:
                key, p = resolve_key(raw)
            except ValueError:
                bad.append(raw)
                continue
            if p:
                plat.append(raw)
                continue
            ex = find_company(c, raw)
            if ex:
                if ex["relation"] != "prospect":
                    known.append(f"{key}（{RELATIONS.get(ex['relation'])}）")
                dup += 1
                continue
            country = r.get(cols["country"]) if cols["country"] else None
            conflict = conflict_check(c, country)
            nm = r.get(cols["name"]) if cols["name"] else None
            if same_name(c, nm, key):
                same.append(f"{key}（{nm}）")
            c.execute("""INSERT INTO companies(domain,name,country,city,website,stage,stage_changed_at,campaign_id,batch,source,
                         conflict_note,created_at,updated_at) VALUES(?,?,?,?,?,'new',?,?,?,?,?,?,?)""",
                      (key, r.get(cols["name"]) if cols["name"] else None, country,
                       r.get(cols["city"]) if cols["city"] else None,
                       raw if raw.lower().startswith("http") else "https://" + host_of(raw), ts, camp["id"],
                       camp["current_batch"], a.source or "import", conflict, ts, ts))
            added += 1
    c.commit()
    out({"added": added, "duplicates": dup, "existing_relations_skipped": known, "platform_skipped": plat, "invalid": bad,
         "possible_same_company": same or None,
         "next": "导入的公司还没判断，lead-scout 会先按 icp.md 逐个判断、打分" if added else None})


# ---------------------------------------------------------------- 参数
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="外贸技能包的共用客户库")
    s = p.add_subparsers(dest="cmd", required=True, metavar="命令")

    def add(name, fn, help_, *opts):
        sp = s.add_parser(name, help=help_)
        sp.set_defaults(fn=fn)
        for o in opts:
            sp.add_argument(f"--{o}")
        return sp

    add("init", cmd_paths, "初始化并显示数据位置")
    add("paths", cmd_paths, "显示数据目录和各文件位置")
    add("config", cmd_config, "查看或设置本机默认数据目录（免配环境变量）", "data-dir")
    sp = add("workspace-add", cmd_workspace_add, "新增独立品牌/产品线工作区（profile 与客户库隔离）", "path")
    sp.add_argument("--name", required=True)
    sp.add_argument("--use", action="store_true")
    sp = add("workspace-use", cmd_workspace_use, "切换当前工作区")
    sp.add_argument("--name", required=True)
    add("workspace-list", cmd_workspace_list, "列出所有工作区与当前生效路径")
    sp = add("backup", cmd_backup, "立即备份 customers.db 到 backups/")
    sp.add_argument("--keep", type=int, default=14)
    sp = add("campaign-add", cmd_campaign_add, "新建活动（一个国家 + 一类客户）", "product")
    for o in ("name", "country", "type"):
        sp.add_argument(f"--{o}", required=True)
    add("campaign-list", cmd_campaign_list, "列出活动")
    sp = add("batch-start", cmd_batch_start, "开始新一批")
    sp.add_argument("--campaign", required=True)
    sp = add("pass-add", cmd_pass_add, "添加 Search Pass（单条或 --file 批量）", "code", "kind", "query", "file")
    sp.add_argument("--campaign", required=True)
    sp = add("pass-list", cmd_pass_list, "列出 Pass 和产出")
    sp.add_argument("--campaign", required=True)
    sp = add("next-pass", cmd_next_pass, "取下一个未枯竭的 Pass")
    sp.add_argument("--campaign", required=True)
    sp.add_argument("--count", type=int, default=1)
    sp = add("pass-result", cmd_pass_result, "记录 Pass 新增数；低于阈值标记枯竭")
    sp.add_argument("--campaign", required=True)
    sp.add_argument("--code", required=True)
    sp.add_argument("--new", type=int, required=True)
    sp.add_argument("--threshold", type=int, default=EXHAUSTED_BELOW)

    sp = add("exists", cmd_exists, "查重：是否已在库里、是否平台站、是否老客户等")
    sp.add_argument("items", nargs="+")
    sp = add("add-company", cmd_add_company, "新公司入库（支持官网网址或 wa:/ig:/gmaps:/phone: 无官网标识）",
             "name", "country", "city", "type", "score-reasons", "channels", "campaign", "source", "scores", "timezone")
    sp.add_argument("--url", required=True)
    sp.add_argument("--verdict", required=True, choices=list(VERDICTS))
    sp.add_argument("--reason", required=True)
    sp.add_argument("--evidence-url", required=True)
    sp.add_argument("--score", type=int)
    sp.add_argument("--pass", dest="pass_code")
    sp.add_argument("--batch", type=int)
    sp.add_argument("--force", action="store_true")
    sp = add("relation-add", cmd_relation_add, "登记老客户、代理、竞品、勿联系", "name", "country")
    sp.add_argument("--url", required=True)
    sp.add_argument("--relation", required=True, choices=[k for k in RELATIONS if k != "prospect"])
    sp.add_argument("--exclusive", action="store_true")
    sp = add("import-relations", cmd_import_relations, "从 CSV 批量登记老客户、代理、竞品")
    sp.add_argument("--file", required=True)
    sp = add("set-verdict", cmd_set_verdict, "改判（用户改判会作为 ICP 校准样本）", "evidence-url")
    sp.add_argument("--domain", required=True)
    sp.add_argument("--verdict", required=True, choices=list(VERDICTS))
    sp.add_argument("--reason", required=True)
    sp.add_argument("--by", choices=["user", "ai"], default="user")
    sp = add("update", cmd_update, "更新公司字段、评分、下一步",
             "name", "country", "city", "type", "next-action", "score-reasons", "channels", "notes", "scores", "next-date")
    sp.add_argument("--domain", required=True)
    sp.add_argument("--score", type=int)
    sp.add_argument("--opt-out", action="store_true")
    sp = add("stage", cmd_stage, "设置客户状态（C 段推进用）", "note", "next-action", "next-date")
    sp.add_argument("--domain", required=True)
    sp.add_argument("--to", required=True, choices=list(STAGES))
    sp = add("add-fact", cmd_add_fact, "记一条事实（带来源）或推断（带依据）", "source-url", "basis")
    for o in ("domain", "field", "value"):
        sp.add_argument(f"--{o}", required=True)
    sp.add_argument("--kind", choices=["fact", "inference"], default="fact")
    sp = add("save-research", cmd_save_research, "保存客户档案卡",
             "current-supply", "pain-points", "match", "angles", "questions")
    sp.add_argument("--domain", required=True)
    sp.add_argument("--depth", required=True, choices=["light", "medium", "deep"])
    sp.add_argument("--summary", required=True)

    sp = add("add-contact", cmd_add_contact, "添加联系人",
             "name", "title", "email", "email-source", "phone", "whatsapp", "linkedin", "source-url")
    sp.add_argument("--domain", required=True)
    sp.add_argument("--role-fit", choices=list(ROLE_FIT))
    sp.add_argument("--email-source-type", choices=list(SOURCE_TYPES))
    sp = add("set-email-status", cmd_set_email_status, "记录邮箱检查结果", "checked-by")
    sp.add_argument("--email", required=True)
    sp.add_argument("--status", required=True, choices=list(EMAIL_STATUS))
    sp = add("cache-check", cmd_cache_check, "查邮箱前先查缓存、已试过的来源和下一个可用工具", "name", "order")
    sp.add_argument("--kind", required=True, choices=["email", "phone"])
    sp.add_argument("--domain", required=True)
    sp = add("log-attempt", cmd_log_attempt, "记一次查询：来源、结果、花费、用掉的额度", "domain", "name", "value", "note")
    sp.add_argument("--kind", required=True,
                    choices=["email", "phone", "verify", "search", "fetch", "registry", "sanctions", "customs"])
    sp.add_argument("--provider", required=True)
    sp.add_argument("--outcome", required=True, choices=["hit", "miss", "skipped", "error"])
    sp.add_argument("--verified", action="store_true")
    sp.add_argument("--cost", type=float, default=0)
    sp.add_argument("--credits", type=float, default=0)
    sp = add("quota-set", cmd_quota_set, "登记某个工具每月的免费额度", "note")
    sp.add_argument("--provider", required=True)
    sp.add_argument("--limit", type=float, required=True)
    sp.add_argument("--unit", default="credits")
    sp.add_argument("--reset-day", type=int, default=1)
    add("quota", cmd_quota, "各工具本期额度用量")
    sp = add("spend", cmd_spend, "按来源统计命中率和花费")
    sp.add_argument("--days", type=int, default=30)

    sp = add("log-outreach", cmd_log_outreach, "保存信件草稿",
             "contact-email", "contact-whatsapp", "subject", "body", "body-file", "evidence", "angle", "message-id")
    sp.add_argument("--domain", required=True)
    sp.add_argument("--channel", required=True, choices=["email", "whatsapp", "linkedin", "phone", "form", "other"])
    sp.add_argument("--kind", required=True, choices=["first", "followup", "reply", "quote", "care"])
    sp.add_argument("--signal-id", type=int)
    sp.add_argument("--consented", action="store_true", help="德国、奥地利等要事先同意的市场：对方已同意时才加")
    sp = add("outreach-check", cmd_outreach_check, "记录发送前检查结果", "note")
    sp.add_argument("--id", type=int, required=True)
    sp.add_argument("--result", required=True, choices=["pass", "fail"])
    sp = add("outreach-update", cmd_outreach_update, "更新触达状态：sent、replied、bounced、opted_out",
             "reply-summary", "next-action", "next-date")
    sp.add_argument("--reply-priority", choices=["高", "中", "低"], help="对方回复后的优先级")
    sp.add_argument("--id", type=int, required=True)
    sp.add_argument("--status", required=True, choices=["draft", "sent", "replied", "bounced", "opted_out"])

    sp = add("forget-contact", cmd_forget_contact, "对方要求删除个人信息：只留邮箱和不再联系标记")
    sp.add_argument("--email", required=True)

    add("send-list", cmd_send_list, "生成今日发信清单（reports/send-日期.md）")
    sp = add("mailbox-add", cmd_mailbox_add, "登记发信邮箱和开始养号的日期", "started", "note")
    sp.add_argument("--email", required=True)
    sp.add_argument("--main-domain", action="store_true", help="公司主域名邮箱（固定每天 10 封）")
    add("mailbox-list", cmd_mailbox_list, "发信邮箱和今天能发多少")
    sp = add("mark-sent", cmd_mark_sent, "批量记已发送，如 --ids 1-15,17 --skip 7", "skip")
    sp.add_argument("--ids", required=True)

    sp = add("watch-add", cmd_watch_add, "加入监控名单", "domain", "label")
    sp.add_argument("--url", required=True)
    sp.add_argument("--kind", choices=["page", "news"], default="page")
    add("watch-list", cmd_watch_list, "列出监控名单")
    sp = add("signal-add", cmd_signal_add, "记一条信号", "domain", "detail", "source-url")
    sp.add_argument("--title", required=True)
    sp.add_argument("--subject", required=True, choices=["competitor", "prospect", "customer", "market"])
    sp.add_argument("--kind", required=True, choices=["page_change", "news", "customs", "hiring", "manual"])
    sp = add("signal-list", cmd_signal_list, "列出信号")
    sp.add_argument("--status", choices=["new", "used", "ignored"])
    sp.add_argument("--limit", type=int, default=30)
    sp = add("signal-update", cmd_signal_update, "标记信号已用或忽略")
    sp.add_argument("--id", type=int, required=True)
    sp.add_argument("--status", required=True, choices=["new", "used", "ignored"])

    sp = add("show", cmd_show, "查看一家公司的全部记录")
    sp.add_argument("--domain", required=True)
    sp = add("next", cmd_next, "这家公司下一步该做什么")
    sp.add_argument("--domain", required=True)
    sp = add("list", cmd_list, "列出公司", "campaign")
    sp.add_argument("--stage", choices=list(STAGES))
    sp.add_argument("--grade", choices=list("SABC"))
    sp.add_argument("--relation", choices=list(RELATIONS))
    sp.add_argument("--verdict", choices=list(VERDICTS) + ["none"])
    sp.add_argument("--limit", type=int, default=50)
    sp = add("examples", cmd_examples, "用户改判记录，用于修订 ICP")
    sp.add_argument("--limit", type=int, default=30)
    sp = add("today", cmd_today, "今日队列", "campaign")
    sp.add_argument("--limit", type=int, default=8)
    sp.add_argument("--send-limit", type=int, help="每天发信总量上限，默认 50（或环境变量 TRADE_DAILY_SEND_LIMIT）")
    sp.add_argument("--json", action="store_true")
    sp = add("status", cmd_status, "整体进度")
    sp.add_argument("--json", action="store_true")
    sp = add("setup", cmd_setup, "新手引导：上手步骤做到哪了、下一步做什么")
    sp.add_argument("--confirm", choices=list(SETUP_CONFIRMS), help="记下用户已确认的一步")
    sp.add_argument("--json", action="store_true")
    sp = add("weekly", cmd_weekly, "周报")
    sp.add_argument("--days", type=int, default=7)
    sp.add_argument("--json", action="store_true")
    sp.add_argument("--save", action="store_true")
    sp = add("export", cmd_export, "导出 CSV")
    sp.add_argument("--what", required=True, choices=["companies", "contacts", "outreach"])
    sp.add_argument("--out", required=True)
    sp = add("import-csv", cmd_import_csv, "从 CSV 导入公司（去重、跳过平台站和已登记的关系）", "source")
    sp.add_argument("--file", required=True)
    sp.add_argument("--campaign", required=True)

    sp = add("inbound-add", cmd_inbound_add, "主动询盘（Inbound RFQ）快车道：跳过冷发额度，直接进 replied 队列",
             "url", "name", "country", "contact-name", "email", "whatsapp", "product", "missing")
    sp.add_argument("--summary", required=True)
    sp.add_argument("--priority", choices=["高", "中", "低"], default="高")
    sp.add_argument("--source", default="inbound")
    sp.add_argument("--channel", choices=["email", "whatsapp", "linkedin", "phone", "form", "other"], default="email")

    sp = add("quote-add", cmd_quote_add, "记录报价单", "quote-no", "incoterm", "valid-until", "file", "note")
    sp.add_argument("--domain", required=True)
    sp.add_argument("--product", required=True)
    sp.add_argument("--quantity", type=float)
    sp.add_argument("--unit", default="pcs")
    sp.add_argument("--unit-price", type=float)
    sp.add_argument("--currency", default="USD")
    sp.add_argument("--total", type=float)
    sp.add_argument("--status", choices=["draft", "sent", "accepted", "expired", "rejected"], default="draft")
    sp = add("quote-list", cmd_quote_list, "列出报价记录", "domain", "status")
    sp.add_argument("--limit", type=int, default=30)

    sp = add("sample-add", cmd_sample_add, "记录寄样", "carrier", "tracking-no", "sent-at", "feedback-items")
    sp.add_argument("--domain", required=True)
    sp.add_argument("--product", required=True)
    sp.add_argument("--qty", type=int, default=1)
    sp.add_argument("--fee", type=float, default=0)
    sp.add_argument("--currency", default="USD")
    sp.add_argument("--paid", action="store_true")
    sp.add_argument("--status", choices=["preparing", "sent", "delivered", "approved", "rejected"], default="preparing")
    sp = add("sample-update", cmd_sample_update, "更新样品状态、运单或反馈", "status", "carrier", "tracking-no", "delivered-at", "feedback")
    sp.add_argument("--id", type=int, required=True)
    sp.add_argument("--paid", action="store_true")
    sp = add("sample-list", cmd_sample_list, "列出样品记录", "domain", "status")
    sp.add_argument("--limit", type=int, default=30)

    sp = add("order-add", cmd_order_add, "记录正式订单（定金/尾款/ETD/ETA/返单日）",
             "pi-no", "incoterm", "deposit-paid-at", "balance-paid-at", "etd", "eta", "reorder-date", "note")
    sp.add_argument("--domain", required=True)
    sp.add_argument("--product", required=True)
    sp.add_argument("--quantity", type=float)
    sp.add_argument("--total", type=float)
    sp.add_argument("--currency", default="USD")
    sp.add_argument("--deposit", type=float, default=0)
    sp.add_argument("--balance", type=float)
    sp.add_argument("--status", choices=["confirmed", "production", "shipped", "closed", "cancelled"], default="confirmed")
    sp = add("order-update", cmd_order_update, "更新订单状态、收款日或船期", "status", "deposit-paid-at", "balance-paid-at", "etd", "eta", "reorder-date", "note")
    sp.add_argument("--id", type=int, required=True)
    sp = add("order-list", cmd_order_list, "列出订单记录", "domain", "status")
    sp.add_argument("--limit", type=int, default=30)
    return p


def main(argv=None) -> None:
    a = build_parser().parse_args(argv)
    c = connect()
    try:
        a.fn(c, a)
    finally:
        c.close()


if __name__ == "__main__":
    main()
