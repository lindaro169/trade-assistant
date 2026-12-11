#!/usr/bin/env python3
"""
B2B 市场可行性判决检查器

与 SKILL.md「Step 4 判决矩阵」完全一致:
  毛利门槛：底线 = (每单固定费用 + 每单最低利润) ÷ 订单金额，"做"的线 = 底线 + 安全垫（默认 5 个点）；
           没填这些时用通用默认 底线 15% / 做 25%，并提醒按自己的账算
  Reject   = 触发任一硬性排除项,或整单毛利低于底线,或每单利润不够覆盖固定费用和最低利润,或趋势下滑,或三项市场信号全部不过
  Go       = 无硬性排除项 + 需求/竞品/供应商三信号全过 + 毛利达到"做"的线 + 趋势稳定或上升 + 无数据缺口
             + 无风险项，或每个风险项都写了缓解方案、压力测试后毛利仍达到"做"的线（risks_mitigated: true）
  Further Research = 其余情况(含毛利在底线和"做"的线之间、有风险项、数据缺失)

用法:
  python3 viability_checker.py data.json
  python3 viability_checker.py            # 打印输入模板

字段含义(true = 存在该风险;拿不到数据填 null,按"缺数据"处理):
  硬性排除项(任一为 true 即 Reject):
    cert_barrier_unresolved   目标市场法定准入(CE 符合性评估、FDA 注册/列名/510(k)、ATEX…)尚未满足且周期不可控
    lead_time_uncontrollable  交期/产能不可控
    payment_terms_unbearable  买家普遍要求的账期(OA)超出自有现金流承受能力
    sanctions_export_control  受出口管制拿不到许可,或目标国 / 买家在制裁名单上
    local_entity_required     目标国要求外商必须在当地注册法人才能卖这类货
  风险项(true 时最多给 Further Research,需写缓解方案):
    patent_barrier            竞品有专利护城河
    trade_remedy_tariff       目标国对原产国有反倾销 / 反补贴税或附加关税
    new_regulation            品类落在新规范围(CBAM、EUDR、强迫劳动禁令、UFLPA 等)
    customer_concentration    市场被少数大买家把持,或预计单一客户占大部分销量
    fx_freight_volatility     汇率或运价波动大
  市场信号:
    demand_signal             "strong" / "partial" / "none" / null
    competitor_taking_orders  true / false / null
    supplier_density          "sufficient" / "thin" / null
    gross_margin              整单毛利率(百分数,如 28.5)/ null
  风险已缓解(可选):
  毛利门槛（可选；不填就用通用默认 15 / 25，并提醒按自己的账算）:
    avg_order_value           这类客户一单大概多少钱（美元）
    fixed_cost_per_order      每单固定要花的钱：报关、拖车、银行费、单证、没抵扣的样品、获客分摊（美元）
    min_profit_per_order      每单至少要赚多少才值得做（美元）
                              → 底线毛利 = (固定费用 + 最低利润) ÷ 订单金额；"做"的线 = 底线 + 安全垫
    margin_buffer             安全垫（百分点，默认 5）：估算的毛利不准，留一点余量
    margin_floor / margin_go  也可以直接写底线和"做"的线（百分数），优先级最高
    risks_mitigated           true = 每个风险项都写了缓解方案,且把风险算进成本(如加征关税、汇率缓冲)后,压力测试毛利仍达到"做"的线
    trend                     "rising" / "stable" / "declining" / "unknown"
                              (进口数据和搜索趋势都下滑才填 declining;只有搜索趋势下滑填 unknown)
"""
import json
import sys

HARD = {
    "cert_barrier_unresolved": "法定准入未满足且周期不可控",
    "lead_time_uncontrollable": "交期/产能不可控",
    "payment_terms_unbearable": "账期超出现金流承受能力",
    "sanctions_export_control": "制裁与出口管制",
    "local_entity_required": "目标国强制要求在当地注册法人",
}
RISK = {
    "patent_barrier": "专利/技术壁垒",
    "trade_remedy_tariff": "关税与贸易救济",
    "new_regulation": "合规新规",
    "customer_concentration": "客户与渠道集中",
    "fx_freight_volatility": "汇率与运价波动",
}
MARGIN_GO = 25.0     # 与 pricing.md 的压力测试档一致
MARGIN_FLOOR = 15.0  # 与 pricing.md 的底线档一致

TEMPLATE = {
    **{k: False for k in HARD},
    **{k: False for k in RISK},
    "demand_signal": "strong",
    "competitor_taking_orders": True,
    "supplier_density": "sufficient",
    "gross_margin": 28.0,
    "trend": "stable",
    "risks_mitigated": False,
}


def check_viability(data: dict) -> dict:
    unknown = set(data) - set(TEMPLATE) - {"margin_go", "margin_floor", "margin_buffer", "avg_order_value", "fixed_cost_per_order", "min_profit_per_order"}
    if unknown:
        raise ValueError(f"未知字段: {sorted(unknown)}(字段说明见脚本顶部)")

    reasons, risks, gaps, actions = [], [], [], []

    for k, label in HARD.items():
        v = data.get(k)
        if v is True:
            reasons.append(f"硬性排除项: {label}")
        elif v is None:
            gaps.append(f"未确认: {label}")

    for k, label in RISK.items():
        v = data.get(k)
        if v is True:
            risks.append(label)
        elif v is None:
            gaps.append(f"未确认: {label}")

    signal_fail = 0
    demand = data.get("demand_signal")
    if demand == "none":
        signal_fail += 1; actions.append("补需求证据: 询盘原文 / 海关进口数据 / B2B 平台买家求购 / Trends")
    elif demand == "partial":
        actions.append("需求信号不完整,补 1-2 个独立来源")
    elif demand is None:
        gaps.append("需求信号未观测")

    comp = data.get("competitor_taking_orders")
    if comp is False:
        signal_fail += 1; actions.append("核实竞品成交证据(报价页、平台成交记录、出口数据)")
    elif comp is None:
        gaps.append("竞品成交证据未观测")

    sup = data.get("supplier_density")
    if sup == "thin":
        signal_fail += 1; actions.append("供应商不足,先按 b2b-supply-chain 验真并找备份供应商")
    elif sup is None:
        gaps.append("供应商密度未观测")

    global MARGIN_GO, MARGIN_FLOOR
    MARGIN_GO, MARGIN_FLOOR = 25.0, 15.0
    buffer = float(data.get("margin_buffer") or 5)
    aov, fixed, minp = data.get("avg_order_value"), data.get("fixed_cost_per_order"), data.get("min_profit_per_order")
    if data.get("margin_floor"):
        MARGIN_FLOOR = float(data["margin_floor"])
        MARGIN_GO = float(data.get("margin_go") or MARGIN_FLOOR + buffer)
        basis = "用户设定"
    elif aov and fixed is not None and minp is not None:
        MARGIN_FLOOR = round((float(fixed) + float(minp)) / float(aov) * 100, 1)
        MARGIN_GO = round(MARGIN_FLOOR + buffer, 1)
        basis = f"按自己的账算：(每单固定费用 {fixed} + 每单最低利润 {minp}) ÷ 订单金额 {aov}"
    else:
        basis = "通用默认值（还没按自己的账算）"
        actions.append("毛利门槛用的是通用默认 15%/25%：请填这类客户一单多少钱、每单固定费用、每单最低想赚多少，按自己的账重算")
    data["_margin_basis"] = f"底线 {MARGIN_FLOOR}% / 做 {MARGIN_GO}%（{basis}）"
    margin = data.get("gross_margin")
    if margin is not None and aov and minp is not None and float(aov) * float(margin) / 100 < float(minp) + float(fixed or 0):
        reasons.append(f"按一单 {aov} 美元、毛利 {margin}% 算，每单只赚 {round(float(aov) * float(margin) / 100)}，不够覆盖固定费用和最低利润")
    if margin is None:
        gaps.append("整单毛利未测算")
    elif margin < MARGIN_FLOOR:
        reasons.append(f"整单毛利 {margin}% 低于底线 {MARGIN_FLOOR}%")
    elif margin < MARGIN_GO:
        actions.append(f"整单毛利 {margin}% 介于 {MARGIN_FLOOR}-{MARGIN_GO}%：这个毛利已经是按市场价算的，不能靠涨价解决；试试降成本（换工厂、改包装、换发货方式）、提高单量（固定费用摊薄）、换一类客户，再重算")

    trend = data.get("trend")
    if trend == "declining":
        reasons.append("需求趋势下滑")
    elif trend in (None, "unknown"):
        gaps.append("趋势方向未知(只认真实时间序列)")

    if signal_fail >= 3:
        reasons.append("需求、竞品收单、供应商 3 项市场信号全部不过")

    if reasons:
        verdict = "Reject"
    elif (not gaps and signal_fail == 0 and demand == "strong" and margin is not None and margin >= MARGIN_GO
          and trend in ("rising", "stable") and (not risks or data.get("risks_mitigated") is True)):
        verdict = "Go"
        if risks:
            actions.append("带风险放行：按缓解方案执行并持续盯住: " + "、".join(risks))
    else:
        verdict = "Further Research"
        if risks and data.get("risks_mitigated") is not True:
            actions.append(f"风险项写明缓解方案、把风险算进成本重做压力测试；毛利仍 ≥ {MARGIN_GO}% 就把 risks_mitigated 设为 true 重判: " + "、".join(risks))

    return {"verdict": verdict, "margin_thresholds": data.get("_margin_basis"), "reject_reasons": reasons, "risks": risks,
            "data_gaps": gaps, "next_actions": actions}


def main():
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        print("Usage: python3 viability_checker.py <json_file>\n\n输入模板:")
        print(json.dumps(TEMPLATE, indent=2, ensure_ascii=False))
        sys.exit(0 if len(sys.argv) > 1 else 2)
    with open(sys.argv[1], "r", encoding="utf-8") as f:
        data = json.load(f)
    r = check_viability(data)
    print("=" * 50)
    print("B2B 市场可行性判决:", r["verdict"])
    print("=" * 50)
    print("毛利门槛:", r["margin_thresholds"])
    for title, key in (("Reject 原因", "reject_reasons"), ("风险项", "risks"),
                       ("数据缺口", "data_gaps"), ("下一步", "next_actions")):
        if r[key]:
            print(f"\n{title}:")
            for i, x in enumerate(r[key], 1):
                print(f"  {i}. {x}")
    sys.exit({"Go": 0, "Further Research": 1, "Reject": 3}[r["verdict"]])


if __name__ == "__main__":
    main()
