# 文件地图：每个技能读什么、写什么

数据目录：环境变量 `TRADE_DATA_DIR`，默认 `~/trade-data`。运行 `db.py paths` 查看。

```
<数据目录>/
├── customers.db            客户库：公司、联系人、事实、档案卡、触达、状态、信号、查询记账、老客户和代理登记
├── profile/                业务档案（business-profile 写）
│   ├── company.md          我方公司和产品
│   ├── claims.md           能对客户承诺的事实，每条带证据和有效期
│   ├── icp.md              客户画像：找哪几类客户、怎么判断、怎么打分
│   ├── scout-rules.yaml    评分权重和一票否决
│   ├── onboarding.json     上手引导里用户确认过的步骤（db.py setup --confirm 写入）
│   └── voice.md            写信的语气和禁用词（可选）
├── search/                 各国搜索手册和 Search Pass 列表
├── market/                 选品结论、买家需求卡、竞品卡（market-check、market-insight 写）
├── suppliers/              工厂档案、产品卡、成本和报价（supply-and-price 写）
├── reports/                每批 Excel 报告、周报（follow-up 写）
├── runs/                   每次运行的记录
└── lessons.md              沉淀的经验（lessons 写）
```

## 读写关系

| 技能 | 读 | 写 |
|---|---|---|
| market-check | lessons.md | market/<品类>-<国家>-check.md |
| market-insight | market/*-check.md | market/<品类>-<国家>-buyers.md、market/<品类>-<国家>-competitors.md；客户库（竞品的客户作为候选） |
| supply-and-price | market/*.md、profile/claims.md | suppliers/、profile/claims.md 的硬事实、客户库（报价、跟单） |
| business-profile | market/*.md、suppliers/ | profile/、search/、客户库（老客户和代理登记） |
| lead-scout | profile/icp.md、scout-rules.yaml、search/ | 客户库（公司、判断、分数、来源） |
| contact-finder | 客户库 | 客户库（联系人、邮箱、验证、查询记账） |
| company-research | 客户库、market/*-buyers.md、profile/claims.md | 客户库（事实、档案卡） |
| outreach | 客户库、profile/claims.md、voice.md | 客户库（草稿、触达状态） |
| deal-guard | 客户库 | 客户库（核实结果、风险、收款方式） |
| follow-up | 客户库 | reports/、今日队列 |
| customer-care | 客户库 | 客户库 |
| lessons | 客户库、runs/、reports/ | lessons.md，并提议修改 profile/、search/ |
| watch | 客户库的监控名单 | 客户库（信号）、今日队列 |
