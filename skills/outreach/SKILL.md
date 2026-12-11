---
name: outreach
description: 开发信（外贸技能包 B 段和 C 段）。写首封开发信、跟进信、询盘和回复的回信、报价信，并在发出前检查：脚本核对硬事实是否都在 claims 里有依据，再由没看过写信过程的检查者（子代理或新对话）复查个性化内容、语气和套话。只写草稿，由用户本人发送。也用于检查用户自己写的信。用户说"写开发信""写跟进""回复这个客户""帮我看看这封信""这个询盘怎么回"时使用。
---

# 开发信（outreach）

只写草稿，**永远由用户本人发送**。发出前必须过检查。

## 思维逻辑

**每次写信先读 `references/method.md`。** 写信的核心是从读信人出发：他是谁、关心什么、凭什么值得花 30 秒、回复的最小一步是什么。卖什么产品都按这套想，模板只是例子。

## 原则和红线

1. 只写草稿，永远由用户本人发送；发出前必须过核对脚本和独立复查。
2. 对外的每个事实都要在 claims 里有依据；关于对方的每句话都要对应客户库里的事实。
3. 首封不放链接和附件；不写套话、不贬低竞品；退订即停。

## 开工前

1. 读 `../trade-assistant/references/principles.md`、数据目录的 `lessons.md`、`profile/voice.md`（没有就用 `references/voice.md`）。
2. 每批开写前，按 `../trade-assistant/templates/brief-contract.yaml` 自己从业务档案里填好这批的 brief（写给谁、卖什么、凭什么、要对方做什么），不让用户填。有默认值的项直接用默认值；只有产品、目标客户、claims 在档案里找不到时，才停下来问用户。
3. `db.py show --domain <域名>`：看档案卡、联系人、以前的往来。没有档案卡先做 `company-research`；没有可用邮箱先做 `contact-finder`。

## 写哪种信

| 情况 | 参考 |
|---|---|
| **所有信的写法：首封、标题、回信、跟进的方法论** | `references/method.md`（**每次写信先读这个**，不管卖什么产品都按它想） |
| 每天的节奏、发信量、回复后分级 | `references/daily-outreach.md` |
| 不同类型买家的切入点（例子） | `references/angles-by-buyer.md` |
| 标题 | `references/subject-lines.md` |
| 对方问 GPSR、测试报告、标签等合规文件 | `references/eu-product-compliance.md` |
| 跟进（没回复） | `references/follow-up-cadence.md` |
| 对方回复、询盘 | `references/method.md` 第三节、`references/inquiry-samples.md`、`references/outbound-playbook.md` 模块 3 |
| 报价信、样品 | `references/outbound-playbook.md` 模块 4、5；价格来自 `supply-and-price`，由用户拍板 |
| 还价、降起订量、交期、账期 | `references/negotiation.md`（让步必须换条件） |
| 不同渠道（邮件、WhatsApp、LinkedIn、电话） | `references/platform.md`、`references/outbound-playbook.md` 模块 2 |

## 首封的写法要点

- **一句只适用于这家公司的话**，来自轻调研记下的那条事实，能对应到事实编号。对应不上就删。不用 "I noticed on your website" 开头，直接说事实。
- 说"我们能做什么"（We make / We can），不说"我们给谁供过货"，除非 claims 里写明了真实客户。只有测试报告就写 test reports，不写 certified。
- 价值只用 `claims.md` 里有的事实。
- 一个最低门槛的下一步，**按对方做决定先要看什么来定**（标准品问要不要看图片和价格，定制件问有没有图纸，原材料问要不要规格表和当周报价……见 `references/method.md` 第二节）。**首封不放可点击链接和附件**（签名里写不带 http 的网址可以）；对方回复后再发图片、价格和产品页链接。跟进信最多一个链接，只能链到自己网站的产品页，不用短链接和网盘链接。脚本会检查。
- 标题按 `references/subject-lines.md`：2–6 个词，说对方的品类或产品线，不做自我介绍。
- 真实签名（姓名、公司、网站、城市和国家；美国客户写完整地址），结尾一句自然的退出说明（"不相关就告诉我，我不再跟进"），不用生硬的 Unsubscribe 行。欧盟客户再加半句数据来源，**按邮箱的真实来源写**：官网上的写 "I found your email on your website"；查询工具查到的写 "I found your email in a public business directory"。不写假话。
- 按联系人的角色匹配调整：决策人正常写；可能影响的人结尾问是否由他负责；转介人写成请对方指路；通用邮箱写给采购负责人请转交。
- 不写套话和无法证实的话（见 `references/slop.md`），不点名或贬低竞品。
- **先只写一版。** 一批只有几十封时，多版本测不出差别；发量起来再做对比测试。

## 每封信的流程

1. **写草稿**并入库：`db.py log-outreach --domain <域名> --contact-email <邮箱> --channel email --kind first|followup|reply|quote --subject "<主题>" --body-file <草稿文件> --evidence "<fact 编号或网址>" --angle "<切入角度>"`。首封不带 `--evidence` 会被拒。邮箱不能用（比如推导出的邮箱没验证为 valid）也会被拒。
2. **脚本核对**：`check_claims.py --outreach-id <编号>`。起订量、交期、价格、认证和合规文件、贸易术语、付款方式、"我们是工厂"、绝对化用语，凡在 claims 里找不到依据的都会列出来；同时检查标题和链接。结果自动记回客户库。有问题就改，改完再跑。
3. **独立复查**：交给一个没看过写信过程的检查者。宿主支持子代理（如 Claude Code 的 subagent）就开子代理，不支持就让用户开一个新对话。只给它这封草稿、`claims.md`、档案卡和 `references/content-passes.md`，不给写信时的思路。按 VOICE、CLAIM、SLOP、PLATFORM 四项打分，每个问题引用原句。同一个模型即可。一批多封时一个检查者可以一次查完整批。结果用 `db.py outreach-check --id <编号> --result pass|fail --note "<要点>"` 记下。
4. **交给用户**：给出草稿和所用证据。用户改过、亲自发出后，运行 `db.py outreach-update --id <编号> --status sent`，系统按状态自动排好下次跟进日期。

## 对方回复以后

- 每封回信按 `references/method.md` 第三节：先答他问的，再给一个他没想到的，最后推一步。问价时报价分两步：先给参考价并问清做正式报价必需的两三件事，对方给了再出正式报价。参考价不在 claims 里或已过期，先请用户确认。
- 记下：`db.py outreach-update --id <编号> --status replied --reply-summary "<对方说了什么>"`。
- 24 小时内回复。先回答对方的问题，再按 `references/method.md` 第三节问做正式报价必需的三件事：要什么规格或哪几款、大概多少量、发到哪个国家。目标价、认证要求等对方提出来、或报价以后再谈。
- 然后交给 `company-research` 加深档案，再交给 `deal-guard` 背调，背调通过才正式报价或寄样。
- 对方拒绝或要求不再联系：`db.py outreach-update --id <编号> --status opted_out`，以后不再写。
- 对方要求删除他的信息（常见说法"where did you get my email, please delete my data"）：按 `references/compliance.md` 的"对方要求删除他的信息"处理。
- 退信：`db.py outreach-update --id <编号> --status bounced`，邮箱会被标为无效，回 `contact-finder` 换人。

## 用户改了草稿

比对初稿和改稿：改的是事实，提示用户更新 `claims.md`；改的是写法，记一条到运行记录，交给 `lessons` 判断要不要成为规则。

## 什么时候换发信方式

**从第一封开始就用独立的发信域名**，不用公司主域名：开发信总有人点"垃圾邮件"，主域名信誉受损后，正在谈的客户和老客户也会收不到你的信。

- 注册一个和公司名相近的域名（如 `yourbrand-trade.com`）或子域，配好 SPF、DKIM、DMARC，开真名邮箱，养 2 周再发。**每个邮箱从每天 20 封起步，每周加 10 封，最多 50 封**；每周的收件箱落位测试没通过或退信率超过 2%，就停在当前量，不往上加。新域名设置 301 跳转到公司主站，签名里写主站网址，免得买家一查发信域名就起疑；对方回复后，可以抄送或转到主邮箱继续谈。
- 实在只能用主域名：每天不超过 10 封，每周看退信，退信率超过 2% 就停下先清理名单。
- 每天手动发 50 封太累时：按 `references/sending-infrastructure.md` 上冷邮件平台，规则改成"每封都由用户审过才导入"，每日上限照样是 50 封（`db.py today` 管着）。

各国规矩见 `references/compliance.md`。

## 检查用户自己写的信

用户贴来一封信时：先跑 `check_claims.py --file <文件>`，再按 `references/content-passes.md` 复查。每个问题指出原文、依据（claims 怎么写），给出改法。提不出依据的意见不要说。
