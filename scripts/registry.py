#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""查公司是不是真的：各国免费的工商登记、欧盟增值税号、全球法人识别码（LEI）。只用标准库。

用法：
  python3 registry.py search --country UK --name "Pet Supply Ltd"      英国公司注册处（需免费 key：COMPANIES_HOUSE_KEY）
  python3 registry.py search --country FR --name "Atelier Lune"        法国企业查询（免费，无需 key）
  python3 registry.py search --country NO --name "Dyrebutikk AS"       挪威企业登记（免费，无需 key）
  python3 registry.py search --country AU --name "Pet Supply"          澳洲 ABN 查询（需免费 GUID：ABN_GUID）
  python3 registry.py cnpj --id 12345678000190                         巴西 CNPJ（免费，无需 key）
  python3 registry.py vat --vat DE123456789                            欧盟 VIES 税号校验（免费，无需 key）
  python3 registry.py lei --name "Pet Supply"                          全球法人识别码 GLEIF（免费，无需 key）
加 --domain 会把结果记进客户库的查询账本。

结果只说明"登记里有没有这家公司、叫什么、状态如何"。名字相似不等于同一家公司：
要用注册号、地址、官网上的法律声明对上，才算核实。查不到时如实写"未找到"，不推测。
"""
from __future__ import annotations

import argparse
import base64
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import db  # noqa: E402
from net import NetError, get_json  # noqa: E402

MANUAL = {
    "DE": "https://www.unternehmensregister.de （德国，网页查询；也可看官网 Impressum 里的 Handelsregister 号）",
    "IT": "https://www.registroimprese.it （意大利；官网常写 P.IVA，可用 vat 子命令校验）",
    "ES": "https://www.registradores.org （西班牙；官网 aviso legal 常写 CIF/NIF）",
    "NL": "https://www.kvk.nl/zoeken/ （荷兰 KvK）",
    "US": "各州 Secretary of State 网站分别查询；上市公司可查 SEC EDGAR",
    "CA": "https://ised-isde.canada.ca/cc/lgcy/fdrlCrpSrch.html （加拿大联邦公司）",
}


def uk(name):
    key = os.environ.get("COMPANIES_HOUSE_KEY")
    if not key:
        return {"status": "skipped", "reason": "没有设置 COMPANIES_HOUSE_KEY（在 developer.company-information.service.gov.uk 免费申请）",
                "manual": "https://find-and-update.company-information.service.gov.uk/"}
    auth = base64.b64encode(f"{key}:".encode()).decode()
    d = get_json("https://api.company-information.service.gov.uk/search/companies", {"q": name, "items_per_page": 5},
                 {"Authorization": f"Basic {auth}"})
    return {"status": "ok", "source": "UK Companies House", "results": [
        {"name": i.get("title"), "number": i.get("company_number"), "status": i.get("company_status"),
         "incorporated": i.get("date_of_creation"), "address": i.get("address_snippet"),
         "url": "https://find-and-update.company-information.service.gov.uk" + (i.get("links", {}).get("self") or "")}
        for i in d.get("items", [])]}


def fr(name):
    d = get_json("https://recherche-entreprises.api.gouv.fr/search", {"q": name, "per_page": 5})
    res = []
    for i in d.get("results", []):
        siege = i.get("siege") or {}
        res.append({"name": i.get("nom_complet"), "number": i.get("siren"), "status": i.get("etat_administratif"),
                    "incorporated": i.get("date_creation"), "address": siege.get("adresse"),
                    "activity": i.get("activite_principale"), "url": f"https://annuaire-entreprises.data.gouv.fr/entreprise/{i.get('siren')}"})
    return {"status": "ok", "source": "France recherche-entreprises", "results": res}


def no(name):
    d = get_json("https://data.brreg.no/enhetsregisteret/api/enheter", {"navn": name, "size": 5})
    res = []
    for i in (d.get("_embedded") or {}).get("enheter", []):
        adr = i.get("forretningsadresse") or {}
        res.append({"name": i.get("navn"), "number": i.get("organisasjonsnummer"),
                    "status": "konkurs" if i.get("konkurs") else ("slettet" if i.get("slettedato") else "aktiv"),
                    "incorporated": i.get("stiftelsesdato") or i.get("registreringsdatoEnhetsregisteret"),
                    "address": ", ".join(filter(None, [*(adr.get("adresse") or []), adr.get("postnummer"), adr.get("poststed")])),
                    "activity": (i.get("naeringskode1") or {}).get("beskrivelse"),
                    "url": f"https://data.brreg.no/enhetsregisteret/oppslag/enheter/{i.get('organisasjonsnummer')}"})
    return {"status": "ok", "source": "Brønnøysund (Norway)", "results": res}


def au(name):
    guid = os.environ.get("ABN_GUID")
    if not guid:
        return {"status": "skipped", "reason": "没有设置 ABN_GUID（在 abr.business.gov.au 免费注册获取）",
                "manual": "https://abr.business.gov.au/"}
    d = get_json("https://abr.business.gov.au/json/MatchingNames.aspx", {"name": name, "maxResults": 5, "guid": guid})
    return {"status": "ok", "source": "ABN Lookup", "results": [
        {"name": i.get("Name"), "number": i.get("Abn"), "status": i.get("AbnStatus"), "address": f"{i.get('State')} {i.get('Postcode')}",
         "url": f"https://abr.business.gov.au/ABN/View?abn={i.get('Abn')}"} for i in d.get("Names", [])]}


def cnpj(num):
    n = re.sub(r"\D", "", num)
    d = get_json(f"https://brasilapi.com.br/api/cnpj/v1/{n}")
    return {"status": "ok", "source": "BrasilAPI (Receita Federal)", "results": [
        {"name": d.get("razao_social"), "trade_name": d.get("nome_fantasia"), "number": d.get("cnpj"),
         "status": d.get("descricao_situacao_cadastral"), "incorporated": d.get("data_inicio_atividade"),
         "address": ", ".join(filter(None, [d.get("logradouro"), d.get("numero"), d.get("municipio"), d.get("uf")])),
         "activity": d.get("cnae_fiscal_descricao")}]}


def vat(v):
    v = re.sub(r"[\s.-]", "", v.upper())
    cc, num = v[:2], v[2:]
    if cc == "GR":
        cc = "EL"
    d = get_json(f"https://ec.europa.eu/taxation_customs/vies/rest-api/ms/{cc}/vat/{num}")
    return {"status": "ok", "source": "EU VIES", "results": [
        {"valid": d.get("isValid"), "name": d.get("name"), "address": d.get("address"), "number": f"{cc}{num}",
         "note": "部分国家（如德国）VIES 不返回名称和地址，只返回是否有效"}]}


def lei(name):
    d = get_json("https://api.gleif.org/api/v1/lei-records", {"filter[entity.legalName]": name, "page[size]": 5})
    res = []
    for i in d.get("data", []):
        at = i.get("attributes", {})
        ent = at.get("entity", {})
        addr = ent.get("legalAddress", {})
        res.append({"name": (ent.get("legalName") or {}).get("name"), "number": at.get("lei"), "status": ent.get("status"),
                    "country": addr.get("country"), "address": ", ".join(filter(None, [*(addr.get("addressLines") or []), addr.get("city")])),
                    "url": f"https://search.gleif.org/#/record/{at.get('lei')}"})
    return {"status": "ok", "source": "GLEIF", "results": res,
            "note": "中小企业大多没有 LEI，查不到很正常，不代表公司不存在"}


def main():
    ap = argparse.ArgumentParser(description="查各国免费工商登记")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("search")
    s.add_argument("--country", required=True)
    s.add_argument("--name", required=True)
    s.add_argument("--domain")
    s = sub.add_parser("cnpj")
    s.add_argument("--id", required=True)
    s.add_argument("--domain")
    s = sub.add_parser("vat")
    s.add_argument("--vat", required=True)
    s.add_argument("--domain")
    s = sub.add_parser("lei")
    s.add_argument("--name", required=True)
    s.add_argument("--domain")
    a = ap.parse_args()
    try:
        if a.cmd == "search":
            cc = a.country.upper().replace("GB", "UK")
            fn = {"UK": uk, "FR": fr, "NO": no, "AU": au}.get(cc)
            if not fn:
                res = {"status": "manual", "reason": f"{cc} 没有接免费接口", "manual": MANUAL.get(cc, "搜索该国官方企业登记网站；或用官网法律声明里的注册号、税号核对")}
            else:
                res = fn(a.name)
        elif a.cmd == "cnpj":
            res = cnpj(a.id)
        elif a.cmd == "vat":
            res = vat(a.vat)
        else:
            res = lei(a.name)
    except NetError as e:
        res = {"status": "error", "reason": f"查询失败（网络或接口问题）：{e}", "advice": "稍后重试，或改用浏览器打开该国官方登记网站查"}
    if res.get("status") == "ok" and not res.get("results"):
        res["status"] = "not_found"
    if a.domain:
        c = db.connect()
        outcome = {"ok": "hit", "not_found": "miss", "error": "error"}.get(res["status"], "skipped")
        db.log_attempt_quiet(c, "registry", res.get("source", a.cmd), outcome, domain=a.domain, note=res.get("reason"))
        c.close()
    db.out(res)


if __name__ == "__main__":
    main()
