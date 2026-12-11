# 形式发票（Proforma Invoice，PI）模板

PI 就是这笔订单的合同依据。每一项都要和谈定的条件、claims 一致；由用户核对签字后才发出。对外不出现工厂名字（见 `anti-bypass.md`）。

```
PROFORMA INVOICE

PI No: PI-{YYYYMMDD}-{序号}        Date: {日期}        Valid until: {日期，一般 7–14 天；买家要凭 PI 申请进口许可或开信用证的市场（如埃及、孟加拉、巴基斯坦、尼日利亚）放到 30–45 天}

Seller: {你的公司名、地址、电话、邮箱}
Buyer:  {买家公司全称、地址、税号（欧盟 VAT 号）}   ← 必须和付款人户名一致
Consignee / Notify: {收货人、通知人}

| No | Item No. | Description（材质、尺寸、颜色） | Qty (pcs) | Unit Price | Amount |
|----|----------|------------------------------|-----------|------------|--------|
|    |          |                              |           |            |        |
Total: {币种 金额}（大写金额）

Trade Term: {FOB Ningbo / CFR Hamburg / CIF Felixstowe} Incoterms® 2020
Packing: {每箱件数、外箱尺寸、唛头（中性 / 客户唛头）}；Labels: {条码 EAN/UPC 由买家提供；制造商和进口商信息按 GPSR 要求印}
Production: 按双方确认的封样（sample ref. {编号}）生产；颜色、尺寸允许偏差 {±x}
Lead Time: 定金到账且包装稿确认后 {25–30} 天
Payment: {例：30% T/T deposit, balance before shipment}
Bank details: {你的公司账户}  ← 只用这个账户；任何"账户变更"一律电话核实
B/L: Shipper = {你的公司}；Consignee = TO ORDER（尾款在发货后付时必须这样写）；尾款在发货前已全部到账，才可以写买家。正本提单或电放在全部货款到账后办理
Title: Goods remain the property of the Seller until full payment is received.
Inspection: 出货前验货 {AQL 2.5 / 买家指定第三方，费用由谁承担}
Claims: 质量问题须在货到目的港后 {30} 天内书面提出，附照片和批次号
Insurance: {CIF 由卖方按发票金额 110% 投保；FOB/CFR 由买方投保}

Seller signature / stamp                   Buyer signature / stamp
```

## 发 PI 前核对

- 单价、起订量、交期和 claims、报价单一致，没有过期；
- 付款方式和提单安排是 deal-guard 收款核对定下的；
- 买家名称和背调查到的注册名称一致；
- 包装和标签的稿件、条码由谁提供写清楚；
- 贴牌（印对方 logo）的：拿到买家在目的国的商标注册证或品牌授权书；拿不出来的、或 logo 是别人的品牌，不做（中国海关在出口环节查侵权，扣的是你的货）；
- 敏感货（液体、带电池等）：MSDS、运输鉴定书齐全，发货方式和报价按敏感货算；
- 用户核对签字。

## 签单以后（客户这一侧）

1. 定金到账（看自己银行入账）→ 通知工厂开工。
2. 包装、吊牌、彩盒稿件发给客户确认，客户书面确认后再印。
3. 出货前发大货照片和验货报告给客户确认。
4. 订舱、报关、出提单；尾款到账再寄正本或电放。
5. 记下预计到港日（ETA），customer-care 按到港日安排售后联系。
