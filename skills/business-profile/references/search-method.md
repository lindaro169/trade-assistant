# 搜索方法：为一个国家建搜索手册

目标：为"一个国家 + 一类客户"建一组 Search Pass，让 Agent 按批次轮换，持续找到新公司。

- 手册存为数据目录的 `search/<国家代码>-<客户类型>.md`，按 `search/_template.md` 写。
- Pass 列表另存为 `search/<国家代码>-<客户类型>-passes.txt`，每行 `编号 | 类型 | 查询词`，用 `db.py pass-add --campaign <活动> --file <文件>` 导入。

## 原则

- **一个 Pass 只有一条查询、一个限定维度。** 不要把行业词、法律后缀、城市、页面词塞进同一条查询，那样覆盖率很低。
- **用当地语言，词取自真实网站原话。** 先搜几家典型目标客户，看它们怎么自称、导航栏怎么写。
- **用产出决定去留。** 每个 Pass 跑完记新增数，新增少于 3 家就标为枯竭，换下一个。
- **平台和目录不入库。** 搜到的是平台、目录、媒体页面时，从里面找公司名，再去找它的官网。

## 第一步：本地词库

- **语言**：官方语言，加上买家网站常用的语言。比利时、瑞士、加拿大有多种语言。
- **客户自称词**：同一类客户在当地网站上的叫法，3–8 个。例如批发商在法语里是 grossiste、distributeur，在德语里是 Großhändler、Großhandel。
- **品类词**：产品在当地的叫法，包括近义词和上位词。
- **业务入口词**：批发、经销、成为代理、专业客户入口在当地的写法，例如 wholesale、trade account、revendeur、Händler werden、mayorista。
- **负面词**：会带来干扰结果的词（招聘、二手、教程、评测、媒体），在查询里用减号排除。

## 第二步：Pass 类型

第一批先用前三类，每类 1–3 条；产出好的类型再加。

| 类型 | 查询怎么写 | 说明 |
|---|---|---|
| industry | 客户自称词 + 品类词 | 最基础 |
| wholesale | 品类词 + 业务入口词 | 找有 B2B 业务的公司 |
| city | 客户自称词 + 一个城市 | 一个城市一条，大国可以有十几条 |
| legal | 品类词 + 一个法律形式后缀 | 补抓用 .com 域名的本国公司，一个后缀一条 |
| page | 品类词 + 一个法律页面词 | 欧洲很多国家要求网站公开公司信息 |
| marketplace | 品类词 + 批发平台名（Faire、Ankorstore 等） | 找在批发平台上开店的品牌 |
| directory | 行业协会、展会参展商名录 | 名录本身不入库，从里面拿公司名再找官网 |
| imports | 进口记录（例如美国的海关提单数据） | 有工具时用，能直接找到真实进口商 |
| maps | 客户自称词 + 城市（地图搜索） | 适合有门店的零售商、批发市场 |
| intent | 品类词 + 求购意图词（looking for supplier 等） | 找正在找供应商的公司 |
| brand | 竞品品牌 + 客户自称词 | 找已经在卖同类品牌的经销商、零售商 |
| spec | 品类词 + 认证或规格标准词 | 工业品、零部件常用，过滤掉消费者结果 |
| competitor_customers | 竞品工厂在 ImportYeti 里的客户 | 来自 market-insight 的竞品卡，查法见 lead-scout 的 customs-sources.md |

## 法律形式与法律页面词典

常用的，不求全：

| 国家 | 法律形式后缀（一个后缀一条 Pass） | 法律页面词或注册号词（一个词一条 Pass） |
|---|---|---|
| 美国 | LLC、Inc. | 没有统一要求，少用 |
| 英国 | Ltd、Limited | "company number"、"registered in England and Wales" |
| 澳大利亚 | Pty Ltd | "ABN" |
| 法国 | SARL、SAS、SASU、EURL；SA 写全称 "Société Anonyme" | "mentions légales"、"informations légales"、"SIRET"、"RCS" |
| 德国 | GmbH、UG | "Impressum"、"Handelsregister" |
| 奥地利 | GmbH | "Impressum"、"Firmenbuch" |
| 瑞士 | GmbH、AG、Sàrl | "Impressum"、"UID" |
| 西班牙 | S.L.、S.L.U. | "aviso legal"、"CIF" |
| 意大利 | S.r.l.、S.r.l.s. | "partita IVA"、"P.IVA" |
| 荷兰 | B.V. | "KvK" |
| 比利时 | BV、SRL、NV | "BTW"、"numéro d'entreprise" |
| 巴西 | Ltda | "CNPJ" |
| 墨西哥 | S.A. de C.V. | "RFC" |

注意：

- 太短、容易撞别的意思的后缀（SA、AG、UG 单独出现）不要单独搜，要和品类词一起，或改用全称、注册号词。
- 法律后缀和法律页面词是两种不同的 Pass，不要放进同一条查询。
- 很多网站只写全称，不写缩写（如法国的 société par actions simplifiée、société à responsabilité limitée）。缩写的 Pass 用完以后，可以再加全称的 Pass。
- 这个词典可以继续补充：在对应国家的搜索手册里加，不用改本文件。

## 第三步：写成手册并导入

1. 按 `search/_template.md` 写国家手册，每个客户自称词附一个来源网址。
2. 把 Pass 列表存成 passes.txt，用 `pass-add --file` 导入。
3. 运行 `pass-list` 确认导入成功。

## 第四步：用结果调整

- `pass-list` 看每个 Pass 的总新增。产出最好的类型多加几条同类 Pass（换城市、换自称词）。
- 一个 Pass 带来的"否"特别多，说明词不准：改词，或加负面词。
- Pass 全部枯竭：先换没用过的类型，再换同义词，最后换城市。
- 学到的写进 lessons.md，例如"法国珠宝品牌：page 类 Pass 产出最高"。
