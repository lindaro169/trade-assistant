# 客户状态与下一步

客户库里每家公司都有一个状态，状态决定下一步用哪个技能。`db.py next --domain <域名>` 会直接给出建议；`db.py today` 按这张表排出今日队列。

| 状态 | 中文 | 下一步 | 停留超过几天提醒 |
|---|---|---|---|
| new | 新发现（已判断、已打分） | contact-finder | 7 |
| contact_found | 已找到联系人 | 轻调研：记一条对方的具体事实做切入点 | 3 |
| researched | 已调研 | outreach 写首封 | 3 |
| drafted | 草稿已写 | 你亲自发送 | 2 |
| contacted | 已联系 | 到期没回复：outreach 写跟进（首封后第 4、10、18、30 天共 4 封；都没回自动转培育） | 4 |
| replied | 已回复 | outreach 当天先回（图片、参考价、问要哪几款、多少量、发到哪国）→ 按回复分级 → company-research 深度调研 + deal-guard 背调 | 1 |
| checked | 已背调 | supply-and-price 按客户情况算价 → 你定价、正式报价 | 2 |
| quoted | 已报价 | outreach 跟进报价（`method.md` 的"报价后、寄样后怎么跟"）；寄样或开形式发票（PI）前，deal-guard 做收款核对 | 5 |
| sample | 样品已寄出 | outreach 按事先约好的评估项跟进样品反馈 | 10 |
| negotiating | 谈判中 | outreach 议价（outreach 技能里的 negotiation.md）→ deal-guard 收款核对 → 形式发票（PI）→ 你签字 | 7 |
| won | 已签单 | supply-and-price 跟单 | 7 |
| production | 生产中 | supply-and-price 验货 | 7 |
| shipped | 已发货 | deal-guard 单证、收尾款 | 14 |
| closed | 已收款 | customer-care | 30 |
| repeat | 复购客户 | customer-care | 60 |
| nurture | 培育中 | customer-care：从没回过信的，90 天后带新东西联系一次，还没回就归档；回过信的按对方说的时间联系 | 90 |
| lost | 丢失 | 无。记下原因 | — |
| not_fit | 不合适 | 无 | — |

另外：

- **退订**不是状态，是一个标记。打了标记的公司，任何状态都不再触达。
- **watch 发现新信号**：信号进今日队列，对应公司下一步是 company-research 更新档案，再 outreach。
- **复购订单**：从 checked 之后的报价环节重新走。
