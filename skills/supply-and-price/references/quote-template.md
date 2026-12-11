# 报价单模板

> 配合 supply-and-price 的 pricing.md Phase 6。报价单是买家向内部审批的素材,要让买家上级看得懂。

## 报价单结构

```markdown
# QUOTATION

**Quotation No:** QT-{YYYYMMDD}-{序号}
**Date:** {日期}
**Valid Until:** {不超过 claims 里这条价格的有效期,也不超过供应商报价;原材料类一般 ≤7 天}  ← 必写;原材料、汇率、运价波动大时缩短
**Sales Rep:** {名字 / 邮箱 / WhatsApp}

## Buyer
Company / Country / Contact（Contact 来自询盘；Company、Country 若未收集,按询盘邮件和对方官网填写,缺失不阻断报价）

## Quote Items

| # | Item / Model | Specification | Unit Price (USD) | MOQ | Lead Time |
|---|---|---|---|---|---|
| 1 | | 材质/尺寸/标准 | | | |
| 2 | | | | | |

## Volume Tier Pricing(阶梯价)

| Quantity | Unit Price (USD) |
|---|---|
| 300 - 999 | |
| 1,000 - 2,999 | |
| 3,000+ | |

(档位按你的起订量和工厂价差定;消费品贸易常见 300 / 1,000 / 3,000 这一级)

## Commercial Terms

| 项 | 条款 |
|---|---|
| Trade Term | {FOB Ningbo / CIF Hamburg} Incoterms® 2020 |
| Currency | USD(汇率波动大时写汇率条款) |
| Freight | 已含 / 单列 / 按出运时实际费用结算 |
| HS Code / Origin | {HS 编码} / Made in {原产国} |
| Payment | 按 deal-guard 收款核对的结果填,默认:30% T/T deposit, balance before shipment(贴牌、定制 ≥50% deposit) |
| B/L | CFR/CIF:shipper = 我方;FOB 买家指定货代:shipper = 我方,consignee = TO ORDER,货代书面保证不擅自放货 |
| Sample | {样品费},deductible from bulk order |
| Packing | 每款:每箱件数 / 外箱尺寸(cm)/ 毛重(kg);定制包装另报价 |
| Container | 20GP / 40HQ 各能装多少箱(买家要算到岸成本) |
| Certification | {相关认证清单} |

## Quality Assurance

- QC 流程:{进料/过程/出货检验}
- Defect rate: {真实数字,没有就写 QC standard}
- 第三方验货:接受 SGS / TUV / 客户指定

## Why Us(可选,3 条以内)
- {真实证据:产能/案例/认证,不写空话}

## Next Step
1. Confirm specs & quantity
2. Sample arrangement ({N} working days)
3. PI issued upon sample approval
```

## 使用规则

1. 规格必须与询盘原文对应——买家提的参数逐条回应。
2. 不确定的能力(认证/产能)宁可标 "to be confirmed",不写死。
3. 每份报价单存档,记录:报价日期/版本/客户反馈/成交结果——复购调价与汇率变化的依据。
4. 24h 内发出;报不出就说哪些规格要确认 + 何时能给,不沉默。
5. 正式报价前已完成背调（deal-guard 第一部分）；寄样、开形式发票(PI)前再做收款核对（deal-guard 第二部分）。
