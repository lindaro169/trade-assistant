---
name: supply-and-price
description: 供应与报价（外贸技能包 A 段和 C 段）。找源头工厂并核实真假、给供应商打分、算真实成本和出口毛利（含退税、开票点、压力测试）、定底价和阶梯价、按贸易术语出报价单；签单后跟单、封样、按 AQL 验货。用户说"找工厂""这个供应商靠不靠谱""算一下成本""报个价""阶梯价怎么定""跟单""验货"时使用。
---

# 供应与报价（supply-and-price）

一个技能管两个时段：

- **A 段**（换品类时）：找工厂、核实、拿到真实成本，回头复核 `market-check` 的毛利，再把能承诺的事实交给 `business-profile`。
- **C 段**（客户回复后）：算价给你拍板、寄样；签单后跟单、验货。

## 目的和思维逻辑

报出去的每个价格和承诺，背后都要有真实的成本和供货能力。

- 价格 = 真实成本（出厂价 + 物流 + 税费 + 各项费用）+ 合理利润，再看客户的量和市场能接受多少。底价只在内部用。
- 报价分两步：客户第一次问价给参考价，给了数量规格再按这一单算正式报价。
- 工厂和贸易商算法不同：工厂用自己的成本核算；贸易商要算采购价、开票点数和退税。按业务档案里的公司类型来。

## 原则和红线

1. 价格由用户拍板，AI 只算账和起草。
2. 报价单、PI 的数字要和 claims 一致，写明有效期。
3. 贸易商对外文件不露工厂信息（见 `references/anti-bypass.md`）。

## 开工前

1. 读 `../trade-assistant/references/principles.md` 和数据目录的 `lessons.md`。
2. 读 `market/` 下的选品判断报告和买家需求卡（买家要什么规格、什么价格带）。

## A 段：找工厂、核实、算成本

| 步 | 做什么 | 参考 |
|---|---|---|
| 1 | **找源头工厂**：同时接触 3–5 家交叉验证，区分工厂和贸易商；竞品卡里的竞品供应商也是线索 | `references/supplier-scout-flow.md`、`references/factory-check.md` |
| 2 | **核实真假**：国家企业信用信息公示系统查经营状态和经营范围、认证查真伪、看厂或视频验厂 | `references/supply-chain.md` 模块 1 |
| 3 | **打分**：按 100 分评分表给每家打分，红线一票否决 | `references/supplier-scorecard.md` |
| 4 | **成本和毛利**：出厂价 + 物流 + 关税（含反倾销等额外关税）算到岸成本；贸易商按退税公式和开票点数算出口毛利，做压力测试（汇率、运费、原料涨价） | `references/quote-and-profit.md`、`../market-check/references/profit-audit.md` |
| 5 | **复核毛利**：用真实成本重跑 `market-check` 的判决脚本。不过关就回去换工厂或换品类 | `../market-check/references/viability-matrix.md` |
| 6 | **产品卡**：每个准备主推的产品一张卡，写明供应商确认过的起订量、交期、认证、可定制项、样品政策 | `references/product-card.md` |

产出：数据目录 `suppliers/<供应商>.md`（核实记录和评分）、`suppliers/<产品>-cost.md`（成本表）、`suppliers/<产品>-card.md`（产品卡）。

**产品卡里每一条能对客户说的事实，都要附供应商确认的证据（报价单、确认邮件、证书文件）和日期**，`business-profile` 会照着写进 `claims.md`。

## C 段：报价、寄样、跟单、验货

| 客户状态 | 做什么 | 参考 |
|---|---|---|
| 已背调（checked） | 按底价和阶梯价算报价，**价格由用户拍板**；用 `quote_gen.py` 生成带实时公式、箱规、CBM、毛重和有效期的 `.xlsx` 报价单并自动记入 `quotes` 表；需要时安排寄样并用 `db.py sample-add` 记运单和评估项 | `references/pricing.md`、`references/quote-template.md` |
| 谈判中（negotiating） | 按议价规则算每次让步的底线；用 `quote_gen.py --type pi` 生成正式形式发票（PI）给用户核对后发出 | `../outreach/references/negotiation.md`、`references/pi-template.md` |
| 已签单（won） | 用 `db.py order-add` 登记订单金额、定金/尾款、ETD/ETA 和自动返单提醒日；下单给工厂：封样、写清质检标准的采购合同；签保密和不绕过协议（NNN）；包装、标签、单据不露工厂信息 | `references/supply-chain.md` 模块 2.5、`references/anti-bypass.md` |
| 生产中（production） | 跟进度；按 AQL 安排中期和出货前验货；出货和收款节点用 `db.py order-update` 更新 | `references/supply-chain.md` 模块 2.5 |

推进状态用 `db.py stage --domain <域名> --to quoted`（或 sample、production 等），并写下次日期。

## 细则

- 底价和阶梯价只用于报价单，不公开。
- 报价单上的每个数字都要能在成本表或 `claims.md` 里找到出处。
- 样品费按样品成本和买家质量决定：低货值样品可以免费寄，配合背调；高价值样品收费，大货可抵扣。
- 贸易商不自称工厂。

## 停下来问用户

- 定价、给账期、给独家：必须用户拍板。
- 供应商触到红线，但用户仍想合作。
- 要付定金、签合同等不可撤回的事。
