---
name: contact-finder
description: 找联系人（外贸技能包 B 段）。给每一级客户都尽力找到能决定采购的人和能用的邮箱，找不到再用采购类公司邮箱：先读官网和法律声明页，再一次域名搜索按职位优先级挑人，再按姓名查，最后用采购类通用邮箱兜底；轮用各家免费额度并记账；按格式推导的邮箱必须邮箱级验证为有效；每个联系人标角色匹配（决策人、可能影响、转介、通用邮箱）。用户说"找联系人""找邮箱""找采购""验证邮箱"时使用。
---

# 找联系人（contact-finder）

目标：**不管哪一级，都尽全力找到采购决策人的邮箱**（采购、品类经理；小公司就是老板）。找不到决策人，用采购类公司邮箱（purchasing@、buying@、einkauf@、achats@、compras@、inkoop@ 这类）。两样都没有，才用 info@ 这类通用邮箱，并在信里请对方转交采购。每家找 1–2 个人，确保邮箱能用。

**分级只决定付费额度给谁先用**，不决定找得认不认真：免费的办法（官网、法律声明页、供应商页、搜索引擎）每一家都做全；查询工具的免费额度按匹配分从高到低用，S → A → B。额度用完了，剩下的公司停在免费办法找到的结果上，等下个月额度恢复再补。

## 目的和思维逻辑

信写得再好，发错了人也白写。目标是找到**能拍板采购的人**，找不到就找一个会被采购看到的邮箱。

- 谁能拍板，看公司规模和类型：小公司是老板，中型公司是采购或品类经理，大公司按品类分采购；定制件、技术类产品，技术人员也有话语权（见 `references/roles-by-buyer-type.md`）。
- 免费的办法每家都做全，付费额度按匹配分先给最可能成交的公司。
- 邮箱能不能发，看来源：公司自己公开的比数据库里查到的可靠，推出来的地址最不可靠，验证要求依次变严。

## 原则和红线

1. 不自己拼 purchasing@ 这类地址，不按姓名规则猜邮箱直接发。
2. 推导出来的邮箱必须验证为 valid 才能发；客户库会拦下不合格的。
3. 不自动抓取 LinkedIn；需要看时给用户链接。
4. 每次查询都记账，免费额度轮着用、不超用。

## 开工前

1. 读 `../trade-assistant/references/principles.md` 和数据目录的 `lessons.md`。
2. `db.py quota` 看各工具本期还剩多少免费额度。
3. 按公司类型和规模，用 `references/titles.md` 和 `references/roles-by-buyer-type.md` 定目标职位。

## 按顺序找（详细规则见 `references/email-ladder.md`）

1. **官网和法律声明页**（免费、不限量）：`fetch_contacts.py <官网> --follow`。德国的 Impressum、法国的 mentions légales 常写负责人姓名。读不到（拦截或要执行 JS）就改用浏览器看。
2. **一次域名搜索**：用一个有免费额度的工具（比如 `hunter.py domain --domain <域名>`），一次拿到这家公司有记录的一批人和职位，按职位优先级挑：
   - 采购、品类经理、产品经理；
   - 公司小的话，老板、创始人、总经理也是决策人；
   - 都没有：先走第 4、5 步拿采购类公司邮箱；连这也没有，最后才找销售总监、市场总监这类能帮忙转介的人。
3. **按姓名查邮箱**：在官网、展会资料、新闻里看到了采购人员的名字，再单独查他的邮箱。需要 LinkedIn 时，给用户一个搜索链接，请用户自己看，不自动抓取。
4. **采购类公司邮箱兜底**：`fetch_contacts.py` 已经把采购类邮箱排在第一位。没读到就用浏览器看供应商页、联系页，再用搜索引擎搜 `"@对方域名" purchasing`、`"@对方域名" buyer` 和当地语言（einkauf、achats、compras、inkoop），只用公开写着的地址并记下来源。
5. **最后才用 info@**：信的开头加一句"Could you forward this to the person who handles purchasing for {品类}?"。sales@、support@、jobs@ 这类不发；不自己拼 purchasing@ 这类地址（猜错就是退信）。

每次用付费或限额工具前先 `db.py cache-check --kind email --domain <域名> --name "<姓名>" --order <你有的工具，按顺序>`：
- 有已验证的缓存就直接用；
- 按返回的 `next_provider` 去查，额度用完的工具自动跳过；
- 每个联系人最多试 3 个来源，到了就记"未找到"。

每次查询都记账：`db.py log-attempt --kind email --provider <工具> --outcome hit|miss|error|skipped --domain <域名> --name "<姓名>" --credits <用掉的额度>`（`hunter.py` 会自动记）。

## 入库和验证

1. `db.py add-contact --domain <域名> --name "<姓名>" --title "<职位>" --role-fit decision|influencer|referral|generic --email <邮箱> --email-source-type public_page|tool_found|tool_derived|generic_inbox --email-source <工具或网页> --source-url <在哪看到的>`。
2. 每个邮箱先跑 `verify_email.py <邮箱> --company-domain <域名>`（免费，域名级）。
3. **邮箱能不能发，看来源**（`db.py log-outreach` 会按这张表拦）：

   | 来源 | 要求 | 为什么 |
   |---|---|---|
   | public_page 官网或公开页面写着的 | 域名级 mx_ok 就行 | 公司自己公开的，一般有人看 |
   | generic_inbox 采购类通用邮箱 | 域名级 mx_ok 就行 | 同上 |
   | tool_found 查询工具里查到的 | 邮箱级验证 valid 或 accept_all | 数据库里的邮箱可能是离职员工的旧邮箱，mx_ok 只能说明域名能收信 |
   | tool_derived 按格式推出来的 | 先用同公司另一个公开邮箱确认格式，再邮箱级验证为 valid；accept_all、unknown 都不行 | 推出来的地址可能根本不存在 |
4. 结果记进客户库：`db.py set-email-status --email <邮箱> --status valid|accept_all|mx_ok|risky|invalid|unknown --checked-by <工具>`。
5. 更新可联系性分数：`db.py update --domain <域名> --scores contactability=<分数>`。有决策人的有效邮箱给高分；只有转介人或通用邮箱给中低分；什么都没有给低分。这一项只影响**触达优先分**（同级里先给谁写信），不改 S/A/B/C 分级。

## 角色匹配决定信怎么写

| 角色匹配 | 是谁 | 信的写法（交给 outreach） |
|---|---|---|
| decision 决策人 | 采购、品类经理，小公司老板 | 正常开发信 |
| influencer 可能影响 | 产品、运营负责人 | 正常写，结尾问一句是否由他负责 |
| referral 转介 | 销售总监、市场总监等 | 写成请对方指路，问由哪位同事负责这个品类 |
| generic 通用邮箱 | info@、purchasing@ | 写给"采购负责人"，请转交 |

## 产出和交接

汇报：每家找到了谁、角色匹配、邮箱来源和验证结果、试过哪些来源、各工具还剩多少额度。找不到邮箱的，记下其他可用渠道（电话、WhatsApp、联系表单），用 `db.py update --domain <域名> --channels <渠道>`。

交给 `company-research`。

## 不做的事

- 不自己按"名.姓@域名"拼邮箱后直接用；推导出来的必须走第 3 步的验证。
- 不自动抓 LinkedIn、Facebook 等禁止脚本访问的平台。
- 同一个服务只开一个账号，不多开账号刷免费额度。
