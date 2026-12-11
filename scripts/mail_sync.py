#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""邮箱半自动同步助手（只读对账 + 写入草稿箱 / 导出 .eml，绝不自动发送）。纯 Python 标准库。

解决“每天手动翻退信/回复 + 手动复制粘贴 50 封开发信”的效率痛点，同时严格遵守“只出草稿、由用户亲自点发送”的铁律。

用法：
  # 1. 零配置导出 .eml 草稿文件（双击即可用本机邮件客户端打开，自动带收件人、标题、正文和同线程头）：
  python3 mail_sync.py push-drafts --mode eml

  # 2. 推送到邮箱草稿箱（需配置 TRADE_IMAP_HOST / TRADE_IMAP_USER / TRADE_IMAP_PASS）：
  python3 mail_sync.py push-drafts --mode imap

  # 3. IMAP 只读扫描最近 3 天收件箱，自动识别退信、客户回复和退订（加 --apply 自动回写客户库）：
  python3 mail_sync.py sync-inbox --days 3 [--apply]
"""
from __future__ import annotations

import argparse
import datetime as dt
import email
import email.header
import email.message
import email.utils
import imaplib
import os
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import db  # noqa: E402

BOUNCE_SENDERS = ("mailer-daemon", "postmaster", "mail-daemon", "bounce")
BOUNCE_SUBJECTS = ("undelivered", "delivery status", "delivery failure", "failure notice", "returned mail",
                   "mail delivery failed", "退信", "系统退信")
OPTOUT_PATTERNS = re.compile(
    r"\b(?:unsubscribe|remove me|stop emailing|do not contact|opt out|take me off|no longer interested)\b|不要再发|退订|不再联系",
    re.I,
)
EMAIL_FIND = re.compile(r"[a-z0-9._%+'-]+@[a-z0-9.-]+\.[a-z]{2,}", re.I)


def load_dotenv():
    """可选从数据目录或技能目录读取 .env 文件，已设置的环境变量优先。"""
    for p in (db.data_dir() / ".env", Path(__file__).resolve().parent.parent / ".env"):
        if not p.exists():
            continue
        for line in p.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if not s or s.startswith("#") or "=" not in s:
                continue
            k, v = s.split("=", 1)
            k, v = k.strip(), v.strip().strip('"').strip("'")
            if k and k not in os.environ:
                os.environ[k] = v


def decode_hdr(raw) -> str:
    if not raw:
        return ""
    parts = []
    for chunk, enc in email.header.decode_header(raw):
        if isinstance(chunk, bytes):
            parts.append(chunk.decode(enc or "utf-8", errors="replace"))
        else:
            parts.append(str(chunk))
    return "".join(parts).strip()


def extract_text(msg) -> str:
    if msg.is_multipart():
        for part in msg.walk():
            ctype = part.get_content_type()
            disp = str(part.get("Content-Disposition") or "")
            if ctype == "text/plain" and "attachment" not in disp.lower():
                payload = part.get_payload(decode=True)
                if payload:
                    return payload.decode(part.get_content_charset() or "utf-8", errors="replace")
    payload = msg.get_payload(decode=True)
    if payload:
        return payload.decode(msg.get_content_charset() or "utf-8", errors="replace")
    return ""


def imap_connect():
    load_dotenv()
    host = os.environ.get("TRADE_IMAP_HOST", "").strip()
    user = os.environ.get("TRADE_IMAP_USER", "").strip()
    pwd = os.environ.get("TRADE_IMAP_PASS", "").strip()
    port = int(os.environ.get("TRADE_IMAP_PORT") or 993)
    if not (host and user and pwd):
        db.die("未配置 IMAP 账号。请在数据目录 .env 或环境变量中填写 TRADE_IMAP_HOST、TRADE_IMAP_USER、TRADE_IMAP_PASS；"
               "如果不想配邮箱密码，push-drafts 可直接使用默认的 --mode eml（零配置导出草稿文件）。")
    M = imaplib.IMAP4_SSL(host, port, timeout=25)
    M.login(user, pwd)
    return M, user


def find_drafts_folder(M) -> str:
    env_f = os.environ.get("TRADE_IMAP_DRAFTS_FOLDER", "").strip()
    if env_f:
        return env_f
    typ, boxes = M.list()
    if typ == "OK" and boxes:
        for raw in boxes:
            line = raw.decode("utf-8", errors="replace")
            if "\\Drafts" in line:
                m = re.search(r'"([^"]+)"\s*$', line)
                if m:
                    return m.group(1)
                return line.rsplit(" ", 1)[-1].strip('"')
    return "Drafts"


def build_email_msg(row: dict, from_addr: str, prev_msg_id: str | None) -> email.message.EmailMessage:
    msg = email.message.EmailMessage()
    if from_addr:
        msg["From"] = from_addr
    msg["To"] = row["email"]
    sub = row["subject"] or ""
    if row["kind"] == "followup" and prev_msg_id and not sub.lower().startswith("re:"):
        sub = f"Re: {sub}" if sub else "Re:"
    msg["Subject"] = sub
    msg["Date"] = email.utils.formatdate(localtime=True)
    msg_id = row.get("message_id") or email.utils.make_msgid()
    msg["Message-ID"] = msg_id
    if prev_msg_id:
        msg["In-Reply-To"] = prev_msg_id
        msg["References"] = prev_msg_id
    msg["X-Unsent"] = "1"
    msg.set_content(row["body"] or "", subtype="plain", charset="utf-8")
    return msg


def cmd_push_drafts(c, a):
    load_dotenv()
    q = ("SELECT o.id, o.company_id, o.kind, o.subject, o.body, o.check_status, o.message_id, "
         "co.domain, co.name, ct.email "
         "FROM outreach o JOIN companies co ON co.id=o.company_id LEFT JOIN contacts ct ON ct.id=o.contact_id "
         "WHERE o.status='draft' AND o.channel='email' AND co.opted_out=0 AND ct.email IS NOT NULL")
    if not a.all_drafts:
        q += " AND o.check_status='pass'"
    q += " ORDER BY o.id"
    drafts = db.rows(c.execute(q))
    if a.ids:
        want = set(db.parse_ids(a.ids))
        drafts = [d for d in drafts if d["id"] in want]
    if not drafts:
        db.out({"ok": True, "count": 0, "mode": a.mode,
                "note": "没有符合条件的邮件草稿（默认只导出 check_status=pass 的草稿，可用 --all-drafts 包含未检查草稿）"})
        return

    from_addr = os.environ.get("TRADE_IMAP_USER", "").strip()
    M = None
    drafts_folder = None
    out_dir = db.data_dir() / "reports" / f"drafts-{db.today()}"
    if a.mode == "imap":
        M, from_addr = imap_connect()
        drafts_folder = find_drafts_folder(M)
    else:
        out_dir.mkdir(parents=True, exist_ok=True)

    pushed = []
    try:
        for r in drafts:
            prev = db.one(c.execute(
                "SELECT message_id FROM outreach WHERE company_id=? AND status='sent' AND message_id IS NOT NULL ORDER BY id DESC LIMIT 1",
                (r["company_id"],)))
            prev_mid = prev["message_id"] if prev else None
            msg = build_email_msg(r, from_addr, prev_mid)
            if not r.get("message_id"):
                c.execute("UPDATE outreach SET message_id=? WHERE id=?", (msg["Message-ID"], r["id"]))
            if a.mode == "imap":
                typ, _ = M.append(drafts_folder, "(\\Draft)", imaplib.Time2Internaldate(time.time()), msg.as_bytes())
                pushed.append({"outreach_id": r["id"], "to": r["email"], "threaded": bool(prev_mid), "imap_status": typ})
            else:
                safe = re.sub(r"[^a-zA-Z0-9_-]+", "_", r["domain"])[:30]
                fp = out_dir / f"{r['id']:03d}-{safe}.eml"
                fp.write_bytes(msg.as_bytes())
                pushed.append({"outreach_id": r["id"], "to": r["email"], "threaded": bool(prev_mid), "file": str(fp)})
        c.commit()
    finally:
        if M:
            try:
                M.logout()
            except Exception:
                pass

    db.out({"ok": True, "mode": a.mode, "count": len(pushed),
            "folder": drafts_folder if a.mode == "imap" else str(out_dir),
            "items": pushed,
            "note": "草稿已就绪（绝不自动发送）。请逐封核对并亲自点发送，发完后运行 db.py mark-sent"})


def cmd_sync_inbox(c, a):
    M, _ = imap_connect()
    bounces, replies, optouts = [], [], []
    try:
        M.select(a.folder, readonly=True)
        since = (dt.date.today() - dt.timedelta(days=a.days)).strftime("%d-%b-%Y")
        typ, data = M.search(None, f'(SINCE "{since}")')
        if typ != "OK" or not data or not data[0]:
            db.out({"ok": True, "scanned": 0, "bounces": [], "replies": [], "optouts": []})
            return
        known_contacts = {
            r["email"].lower(): r
            for r in db.rows(c.execute(
                "SELECT ct.id contact_id, ct.email, co.id company_id, co.domain FROM contacts ct "
                "JOIN companies co ON co.id=ct.company_id WHERE ct.email IS NOT NULL"))
        }
        msg_nums = data[0].split()[-200:]
        for num in msg_nums:
            typ, raw = M.fetch(num, "(BODY.PEEK[])")
            if typ != "OK" or not raw or not isinstance(raw[0], tuple):
                continue
            msg = email.message_from_bytes(raw[0][1])
            sender_raw = decode_hdr(msg.get("From", ""))
            _, sender_email = email.utils.parseaddr(sender_raw)
            sender_email = (sender_email or "").strip().lower()
            subject = decode_hdr(msg.get("Subject", ""))
            body = extract_text(msg)
            snippet = re.sub(r"\s+", " ", body).strip()[:240]

            is_bounce = any(b in sender_email for b in BOUNCE_SENDERS) or any(b in subject.lower() for b in BOUNCE_SUBJECTS)
            if is_bounce:
                for em in set(e.lower() for e in EMAIL_FIND.findall(body)):
                    if em in known_contacts:
                        bounces.append({"email": em, "domain": known_contacts[em]["domain"], "subject": subject})
                continue

            if sender_email in known_contacts:
                ct = known_contacts[sender_email]
                item = {"email": sender_email, "domain": ct["domain"], "subject": subject,
                        "snippet": snippet, "message_id": msg.get("Message-ID")}
                if OPTOUT_PATTERNS.search(body[:800]):
                    optouts.append(item)
                else:
                    replies.append(item)
    finally:
        try:
            M.logout()
        except Exception:
            pass

    applied = {"bounced": 0, "replied": 0, "opted_out": 0}
    if a.apply:
        ts = db.now()
        for b in bounces:
            o = db.one(c.execute(
                "SELECT o.id FROM outreach o JOIN contacts ct ON ct.id=o.contact_id "
                "WHERE lower(ct.email)=? AND o.status='sent' ORDER BY o.id DESC LIMIT 1", (b["email"],)))
            if o:
                c.execute("UPDATE outreach SET status='bounced' WHERE id=?", (o["id"],))
                c.execute("UPDATE contacts SET email_status='invalid', email_checked_at=? WHERE lower(email)=?", (ts, b["email"]))
                applied["bounced"] += 1
        for r in replies:
            o = db.one(c.execute(
                "SELECT o.id, o.company_id FROM outreach o JOIN contacts ct ON ct.id=o.contact_id "
                "WHERE lower(ct.email)=? AND o.status='sent' ORDER BY o.id DESC LIMIT 1", (r["email"],)))
            if o:
                c.execute("UPDATE outreach SET status='replied', replied_at=?, reply_summary=? WHERE id=?",
                          (ts, f"{r['subject']} | {r['snippet']}", o["id"]))
                db.advance(c, o["company_id"], "replied", "IMAP 同步检测到回复")
                applied["replied"] += 1
        for op in optouts:
            o = db.one(c.execute(
                "SELECT o.id, o.company_id, o.contact_id FROM outreach o JOIN contacts ct ON ct.id=o.contact_id "
                "WHERE lower(ct.email)=? ORDER BY o.id DESC LIMIT 1", (op["email"],)))
            if o:
                c.execute("UPDATE outreach SET status='opted_out' WHERE id=?", (o["id"],))
                c.execute("UPDATE contacts SET opted_out=1 WHERE id=?", (o["contact_id"],))
                c.execute("UPDATE companies SET opted_out=1, next_action=NULL, next_action_date=NULL WHERE id=?", (o["company_id"],))
                applied["opted_out"] += 1
        c.commit()

    db.out({"ok": True, "days": a.days, "bounces": bounces, "replies": replies, "optouts": optouts,
            "applied": applied if a.apply else "dry_run（加 --apply 才会写回客户库）"})


def main():
    ap = argparse.ArgumentParser(description="邮箱半自动同步助手（只读对账 + 写入草稿箱 / 导出 .eml）")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p1 = sub.add_parser("push-drafts", help="把待发草稿推送到邮箱草稿箱（imap）或导出为双击即开的 .eml 文件（默认 eml）")
    p1.add_argument("--mode", choices=["eml", "imap"], default="eml")
    p1.add_argument("--ids", help="只导出指定 outreach 编号，如 1-5,8")
    p1.add_argument("--all-drafts", action="store_true", help="包含未通过 check_claims 的草稿")
    p1.set_defaults(fn=cmd_push_drafts)

    p2 = sub.add_parser("sync-inbox", help="IMAP 只读扫描收件箱，自动识别退信、回复和退订")
    p2.add_argument("--days", type=int, default=3)
    p2.add_argument("--folder", default="INBOX")
    p2.add_argument("--apply", action="store_true", help="将识别结果写回客户库")
    p2.set_defaults(fn=cmd_sync_inbox)

    a = ap.parse_args()
    c = db.connect()
    try:
        a.fn(c, a)
    finally:
        c.close()


if __name__ == "__main__":
    main()
