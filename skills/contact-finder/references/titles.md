# 决策人职位词典

目标：每家公司找 1–2 个最可能决定采购的人。先按规模和客户类型定角色，再用当地语言的职位名去找。

## 按规模定角色

| 规模迹象 | 先找 | 再找 |
|---|---|---|
| 小：团队不到 10 人、单店、创始人亲自出镜 | 创始人、老板、总经理 | 公司通用邮箱 |
| 中：多门店、有专门的采购或产品团队 | 采购经理、品类经理、产品经理 | 运营负责人、创始人 |
| 大：集团、有供应商门户 | 对应品类的采购或品类经理 | 供应商门户、供应链负责人 |

## 按客户类型

- **品牌商**：产品或开发负责人、采购；小品牌直接找创始人。
- **批发商、分销商、进口商**：采购、品类经理、总经理。
- **零售商**：采购员、品类经理；独立店找店主。
- **终端企业用户**：使用部门负责人加采购；工程项目找项目采购。
- **包装、辅料类产品**：品牌商的产品或包装开发、运营，或采购。

## 多语言职位名

| 角色 | 英语 | 法语 | 德语 | 西班牙语 | 意大利语 | 葡萄牙语 |
|---|---|---|---|---|---|---|
| 老板、总经理 | Owner, Founder, Managing Director, CEO | Gérant, Fondateur, Président, Directeur général | Inhaber, Gründer, Geschäftsführer | Propietario, Fundador, Gerente, Director general | Titolare, Fondatore, Amministratore delegato | Proprietário, Fundador, Sócio-administrador, Diretor geral |
| 采购 | Purchasing Manager, Buyer, Procurement Manager | Responsable achats, Acheteur | Einkaufsleiter, Einkäufer | Jefe de compras, Comprador | Responsabile acquisti, Buyer | Gerente de compras, Comprador |
| 品类、产品 | Category Manager, Product Manager | Chef de produit, Category manager | Produktmanager, Kategoriemanager | Responsable de producto, Product manager | Responsabile prodotto, Product manager | Gerente de produto |
| 运营、供应链 | Operations Manager, Supply Chain Manager | Directeur des opérations, Responsable logistique | Leiter Logistik, Supply-Chain-Manager | Jefe de operaciones, Responsable de logística | Responsabile logistica | Gerente de operações |

## 在哪找到人

1. 官网的关于、团队、法律声明页。德国的 Impressum、法国的 mentions légales 常写明负责人姓名。
2. 公开的新闻稿、展会参展商信息、媒体采访。
3. LinkedIn：给用户一个搜索链接，请用户自己看，不要自动抓取。
4. 用户配置的查询工具（见 `email-ladder.md`）。

找到的人用 `db.py add-contact` 入库，写清来源。
