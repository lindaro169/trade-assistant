---
name: market-check
description: 选品判断（外贸技能包 A 段第一步）。判断一个品类值不值得做、卖到哪个国家：用海关统计、ITC Trade Map、UN Comtrade 看宏观进出口，查法定准入，估算毛利，给出 Go / 再研究 / 不做 的判决。也能从零帮用户找候选品类。用户说"这个产品值不值得做""卖到哪个国家好""帮我选品""这个市场能不能进"时使用。
---

# 选品判断（market-check）

回答两个问题：**这个品类做不做，卖到哪个国家。** 只看宏观，不看具体买家要什么（那是 `market-insight`）。

## 思维逻辑

先判断"这个产品在这个市场值不值得做"，再花力气找客户：需求是不是真的、竞争和门槛能不能过、算上运费关税后还有没有利润。数据有缺口就说缺口，不硬下结论。

## 原则和红线

1. 结论只有三种：做、再研究、不做；每一条依据都附来源。
2. 额外关税、抛货运费是风险项，算进成本后毛利达标就可以做，不是一票否决。
3. 毛利门槛不是固定数：拿市场数据估出的"能做到的毛利"，和按自己的账（一单多少钱、每单固定费用、每单想赚多少）算出的"底线"比，见 `references/profit-audit.md` 第三节。

## 开工前

1. 读 `../trade-assistant/references/principles.md`（铁律）和数据目录的 `lessons.md`。
2. 运行 `python3 <技能目录>/trade-assistant/scripts/db.py paths` 拿到数据目录。下文的脚本都在 `trade-assistant/scripts/`。

## 两种入口

- **已有候选品类**（最常见）：直接从第 1 步开始。
- **从零找品类**：先按 `references/market-radar-flow.md` 的发现链条列出 3–5 个候选，**由用户选定**，再对每个候选走下面的步骤。

## 步骤

| 步 | 做什么 | 参考 |
|---|---|---|
| 1 | **宏观进出口**：海关统计平台按 8 位 HS 编码看中国出口规模和去向；ITC Trade Map 看目标国进口规模、主要来源国、近几年增长；UN Comtrade、ITC 出口潜力地图交叉验证 | `references/customs-and-crossvalidation.md` |
| 2 | **终端需求旁证**：Google Trends 看季节和走势；有 DataForSEO 再看搜索量。这只是消费者热度，不等于 B2B 买家需求 | `references/demand-validation.md` |
| 3 | **法定准入**：不取得就不能在该国销售的强制要求（如强制认证、注册、标签法规）。**买家自己要求的认证、商标、定制，询盘后再谈，不在这里否决** | `references/market-entry-barriers.md` |
| 4 | **竞争和供应**：有没有同类竞品在收单、国内供应商是否充足 | `references/competition-check.md` |
| 5 | **初算毛利**：用估算成本（1688 或经验价）算到岸价和毛利，标"待 supply-and-price 复核"。反倾销税、额外关税算进到岸成本，作为风险项，不直接否决 | `references/profit-audit.md` |
| 6 | **一票否决和判决**：先过否决清单，再把数据填进判决脚本 | `references/veto-decision.md`、`references/b2b-exclusion-filters.md`、`references/viability-matrix.md` |

判决脚本：`python3 viability_checker.py <数据.json>`；不带参数运行会打印输入模板。结果只有三种：Go（做）、Further Research（缺数据，再研究）、Reject（不做）。有风险项（反倾销税、汇率、认证周期等）不等于不能做：每项写出缓解方案，把风险算进成本重做毛利压力测试，仍达到"做"的线就在数据里设 `risks_mitigated: true`，可以带着风险判 Go。

## 怎么查海关统计平台和 Trade Map

这两个网站要登录或输验证码，按这个顺序：

1. **有 ego lite 或其他能操作浏览器的工具**：用用户已登录的浏览器打开查询。遇到验证码或登录，**停下来请用户本人完成**，不绕过。
2. **没有 ego lite**：用 AI 工具自带的浏览器打开，验证码和登录同样请用户在那个浏览器里完成。
3. **一个浏览器工具都没有**（最后手段）：把查询条件（HS 编码、年份、国家）告诉用户，请用户查好后把数字或导出的表格贴进来。

每个数字都记下：来源网站、查询条件、查询日期。只有一个来源的数字，在报告里注明"单一来源"。

## 产出

写到数据目录 `market/<品类>-<国家>-check.md`，按 `references/viability-report.md` 的结构，包括：判决、关键数字及来源、否决项检查结果、毛利初算（标明待复核）、缺的数据。

## 交接

| 判决 | 下一步 |
|---|---|
| Go | `market-insight`：看这个市场的买家要什么、竞品是谁 |
| Further Research | 列出缺的数据和去哪里查，补齐后重跑第 6 步 |
| Reject | 写清原因，换品类或换国家 |

`supply-and-price` 拿到真实成本后，会回到这里复核毛利（第 5、6 步）。

## 停下来问用户

- 从零找品类时，候选清单由用户拍板。
- 用户想绕过一票否决。
- 关键数字只能从付费平台获得，而用户没有。
