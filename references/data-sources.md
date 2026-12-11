# 数据源手册

> 下文的脚本都在 `trade-assistant/scripts/` 下，用 `python3 <技能目录>/trade-assistant/scripts/<脚本名>` 运行。

按"要回答什么问题"来选数据源。**核心**的谁都能用、免费；**可选**的有账号才用，没有就按 `tool-fallback.md` 降级。每条数据入库时记来源和日期。

## 一、选品和市场（market-check）

| 问题 | 来源 | 层级 | 怎么取 |
|---|---|---|---|
| 这个品类中国出口多少、去了哪些国家 | 中国海关总署统计平台 stats.customs.gov.cn（按 8 位商品编码） | 核心 | ego lite 或浏览器；验证码由用户输入。不要用第三方仿制的查询页 |
| 目标国从哪里进口、规模和趋势 | ITC Trade Map（trademap.org）、UN Comtrade（comtradeplus.un.org） | 核心 | Trade Map 需免费注册登录；Comtrade 注册免费 key |
| 哪些国家有出口潜力 | ITC 出口潜力地图（exportpotential.intracen.org） | 核心 | 浏览器 |
| 美国进口细分数据 | USA Trade Online | 核心 | 免费注册 |
| 欧盟进口和准入要求 | Eurostat Comext、Access2Markets | 核心 | 浏览器 |
| 终端消费者的搜索热度 | Google Trends | 核心 | 浏览器。这是消费者需求的旁证，不等于 B2B 买家需求 |
| 关键词搜索量 | DataForSEO | 可选 | 接口 |
| 法定准入（能不能卖进去） | 欧盟、美国等官方法规页面 | 核心 | 搜索 |

## 二、买家需求和竞品（market-insight）

| 问题 | 来源 | 层级 |
|---|---|---|
| 买家卖什么规格、什么价位、有没有自有品牌 | 目标买家的官网、零售平台商品页 | 核心 |
| 产品哪里做得不好 | 零售平台的差评 | 核心 |
| 一单多大、多久采购一次、哪个季节集中 | 美国提单数据（ImportYeti） | 可选 |
| 有哪些买家、关注什么 | 展会参展商名录 | 核心 |
| 买家要求、销售渠道、价格结构 | 官方市场报告，例如 CBI 的欧洲市场报告（不是每个品类都有） | 核心 |
| 竞品是谁、价格、卖点、认证 | 竞品官网、1688、Alibaba.com、Made-in-China 公开页面 | 核心 |
| 竞品卖给谁、从哪个工厂进货 | 美国提单数据（ImportYeti） | 可选 |

## 三、找客户（lead-scout）

| 来源 | 能拿到什么 | 层级 | 怎么取 |
|---|---|---|---|
| 搜索引擎 | 按 Search Pass 找公司官网 | 核心 | 宿主搜索工具 |
| 英国海关 UK Trade Info | 按商品编码查哪些英国公司进口过；少于 3 家的编码不公布；个体户要过滤掉 | 核心 | `uk_traders.py --hs <编码>` |
| 加拿大进口商名录（Canadian Importers Database） | 按产品和城市列出主要进口商 | 核心 | 浏览器 |
| ImportYeti | 美国海运提单：谁进口、从谁那里买 | 可选 | ego lite 或浏览器 |
| 展会参展商名录、行业协会会员名录 | 公司名单 | 核心 | 浏览器 |
| 谷歌地图 | 有门店的零售商、批发市场 | 核心 | 浏览器 |
| 其他国家的海关数据（腾道、特易、Volza 等） | 公司级进口记录 | 可选 | 用户导出 Excel 后 `db.py import-csv` |

## 四、核实公司真假和风险（lead-scout 快查、deal-guard 深查）

| 来源 | 层级 | 怎么取 |
|---|---|---|
| 英国公司注册处（Companies House） | 核心，需免费 key | `registry.py search --country UK --name <公司名>`（key 放环境变量 COMPANIES_HOUSE_KEY） |
| 法国企业查询（recherche-entreprises.api.gouv.fr） | 核心，免 key | `registry.py search --country FR --name <公司名>` |
| 挪威企业登记（Brønnøysund） | 核心，免 key | `registry.py search --country NO --name <公司名>` |
| 澳大利亚 ABN Lookup | 核心，需免费 GUID | `registry.py search --country AU --name <公司名>`（GUID 放环境变量 ABN_GUID） |
| 巴西 CNPJ（BrasilAPI） | 核心，免 key | `registry.py cnpj --id <CNPJ>` |
| 全球法人识别码 GLEIF | 核心，免 key | `registry.py lei --name <公司名>` |
| 欧盟增值税号 VIES | 核心，免 key | `registry.py vat --vat <税号>` |
| 其他国家的工商登记 | 核心 | 浏览器查当地官方登记网站 |
| 美国商务部合并筛查清单（CSL） | 核心，有免费 key 更快，没有也行 | `sanctions.py --name <公司名>`（key 放环境变量 TRADE_CSL_KEY；没有 key 时自动下载清单在本地比对，7 天更新一次） |
| OpenSanctions | 可选；非商用免费，商用要授权，用前确认 | `sanctions.py --name <公司名>`（key 放环境变量 OPENSANCTIONS_KEY） |
| 中国不可靠实体清单 | 核心 | 浏览器查商务部公布的名单 |
| 网页历史快照（Wayback Machine） | 核心，免 key | `footprint.py <域名>` |
| 域名注册信息（RDAP） | 核心，免 key | `footprint.py <域名>` |

## 五、找联系人和邮箱（contact-finder）

**顺序：先免费不限量，再轮用免费额度。**

1. 官网和法律声明页：`fetch_contacts.py <官网> --follow`
2. 搜索引擎：搜 `"@域名"`、展会名录、产品目录 PDF
3. 免费额度轮用，每家只开一个账号（数字会变，以官网为准，用 `db.py quota` 记实际剩余）：

| 服务 | 每月免费（2026 年 11 月查到的说法） |
|---|---|
| Skrapp | 100 次，可结转 |
| Prospeo | 75 封已验证邮箱 |
| Hunter | 50 积分（验证一次扣 0.5）；有 API key（环境变量 HUNTER_API_KEY）时用 `hunter.py`，自动记账 |
| Snov.io | 50 次 |
| GetProspect | 50 封邮箱，另有 100 次验证 |
| Apollo | 大约 75–100 次，额度常变 |

4. 采购类通用邮箱：purchasing@、einkauf@、achats@、compras@ 等

## 六、验证邮箱

| 级别 | 工具 | 说明 |
|---|---|---|
| 域名级 | `verify_email.py` | 免费不限量；查格式、能否收信、角色邮箱、免费邮箱、一次性邮箱；证明不了具体邮箱存在 |
| 邮箱级 | ZeroBounce（每月 100 次）、Hunter、Skrapp 的免费额度 | 推导出来的邮箱必须过这一级，并排除全收型 |

自己搭验证服务（如开源的 Reacher）需要 25 端口，大多数家用宽带都封了，不推荐。

## 七、监控（watch）

| 盯什么 | 来源 |
|---|---|
| 官网产品页、新闻页、招聘页的变化 | `db.py watch-add` 加入监控名单，`watch.py run` 比对前后内容、抓新闻 |
| 公司新闻 | 谷歌新闻的免费订阅 |
| 新的进口记录、换供应商 | ImportYeti（可选） |
| 竞品新品、展会、认证 | 竞品官网、展会名录 |
