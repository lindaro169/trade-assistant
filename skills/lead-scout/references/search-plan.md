# 多渠道搜索方案

## 搜索词由宽到窄

| 层级 | 消费品例子 | 工业品例子 | 原材料例子 |
|---|---|---|---|
| 行业词 | pet industry | hydraulics | plastics processing |
| 大类词 | pet supplies | hydraulic components | polymers |
| 产品词 | dog beds | hydraulic fittings | PP granules |
| 细分产品词 | orthopedic dog beds | DIN 2353 fittings | PP homopolymer injection grade |

先从大类词、产品词开始；结果太少往上扩，太杂往下收。

## 组合元素

- **角色词**：按 ICP 的买家类型选。成品转售型用 importer/distributor/wholesaler；机构终端用具体机构名（如 veterinary clinic）；代工/原材料/零件类客户用 manufacturer 或采购意图词——用 distributor 去找代工客户，搜到的是同行。
- **应用词**：场景或下游成品名
- **通配符 \***：只在引号短语里可靠，如 "pet bed * distributor"
- 国家限定、页面限定、排除词见下

## 组合公式（以"法国 + 宠物用品"为例；工业品、原材料把词换成上表对应的列，角色词换成 distributor / manufacturer / "we source" 等，照同样的公式组合）

写成 Search Pass 时，按 business-profile 的 search-method.md：**品类词 + 一个维度**（客户自称词、业务入口词、城市、法律后缀、法律页面词、平台名、求购意图词、竞品品牌、认证或规格词），国家名可加可不加。下表大多数行就是这种写法；叠了两个以上维度的（比如角色词 + 产品词 + About 页），只在某个 Pass 结果太杂时用来收窄，不当作常规 Pass。每个 Pass 怎么执行，见 `run-a-pass.md`。

| 组合 | 示例 |
|---|---|
| 角色词 + 大类词 + 国家 | distributeur "animalerie" France |
| 角色词 + 产品词 + 国家 + About 页 | distributor "dog beds" France intitle:about |
| 角色词 + 应用词 + 国家 | distributor "veterinary rehabilitation" France |
| 角色词 + 产品词 + 规格词 + 国家 | "ball valve" "DIN 3202" distributor France |
| 角色词 + 产品词1 + 产品词2 + 国家 | distributor "dog beds" "pet mats" France |
| 买家自报身份 + 大类词 + 国家 | "we distribute" "pet products" France |
| 产品词 + 求购意图词 + 国家 | "dog beds" "looking for supplier" OR "RFQ" France |
| 竞品品牌 + 角色词 + 国家 | "[竞品品牌]" distributor OR dealer France |
| 认证词 + 产品词 + 角色词 | "[认证名]" "[产品词]" distributor |

**非英语市场必须做本地语言版本**：很多本地中小买家的官网只有本地语言，只用英文搜会系统性地漏掉他们。如法语 `grossiste "lits pour chien" France`（德国、奥地利的客户可以照样找，但不发冷邮件，见 outreach 的 compliance.md）。

## 国家限定三种方法

| 方法 | 示例 | 取舍 |
|---|---|---|
| 写国家名 | distributeur "animalerie" France | 召回最全，会混入其他国家 |
| 国家域名 | site:.fr | 精准，漏掉用 .com 的本国公司 |
| 公司名后缀 | (SARL OR SAS) | 更精准，漏掉不写后缀的 |

常见后缀：美国 Inc./LLC/Corp.；英国 Ltd/PLC；德国 GmbH/AG/KG；法国 SARL/SA/SAS；意大利 S.r.l./S.p.A.；荷兰 B.V./N.V.；印度 Pvt Ltd；新马 Pte Ltd/Sdn Bhd；日韩 Co., Ltd.；墨西哥 S.A. de C.V.；巴西 Ltda。

**不要用 "China" 去限定买家所在地。**

## 页面限定

inurl:about、inurl:about-us、inurl:company-profile、intitle:"About Us"；本地语言变体 intitle:"Über uns"（德）、intitle:"À propos"（法）、intitle:"Sobre nosotros"（西）。inurl:wholesale、intitle:dealer 是"正在接纳外部供应商/已有经销网络"的信号。

Google 会持续调整搜索语法的解析，不要把某条公式当作固定规则。真正要掌握的是"真实种子词 + 页面特征 + 多组公式 + 根据结果调整"。

## 默认排除词（按需调整）

`-alibaba -amazon -ebay -etsy -pinterest -blog -forum -jobs -career -wikipedia -youtube -made-in-china.com`

- 不要默认排除 -China：产品页上的 Made in China 恰恰是进口来源线索；要排除的是中国 B2B 平台本身
- -manufacturer 慎用：卖配件/半成品时制造商正是目标客户
- ICP 包含零售商/电商时，不要加 -shop -store

## 多渠道

| 渠道 | 用法 |
|---|---|
| Google | 按上面公式批量执行，逐条记录结果 |
| LinkedIn | 在谷歌里搜 site:linkedin.com/company + 大类词/角色词 + 国家，只取结果里的公司名，再去找官网；不自动打开 LinkedIn 页面，站内搜索由用户自己做 |
| Google Maps | 有门店/仓库的分销商、批发商、零售商：角色词 + 产品词 + 城市；看官网、联系方式、评价数量、街景规模 |
| 展会/协会名录 | 多数展会公开参展商名单、协会公开会员名录；仍要按产品匹配 + ICP 匹配筛选，在名单里不等于是目标客户 |
| 供应商准入页 | "[产品词]" ("Become a Vendor" OR "Supplier Application" OR "Supplier Code of Conduct") [国家] |
| 相似公司扩展 | 拿已核实的优质客户，找业务模式相同的同类公司 |
| WhatsApp/社媒 | 中东、非洲、拉美、东南亚买家更依赖即时通讯；规模化使用前了解当地商业营销信息的合规要求 |

产出：《多渠道搜索执行清单》（每条：完整搜索式｜组合方式｜搜索目的）
