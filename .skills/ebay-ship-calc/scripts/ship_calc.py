#!/usr/bin/env python3
"""eBay 到岸成本 / 利润测算（橙联标准线 + 美加关税）。

用法：
    python3 ship_calc.py --weight 480 --dims 26x23x10 --dest US --price 49.99 --cost 58
    python3 ship_calc.py --weight 480 --dest US --cost 58 --margin 0.15   # 反算要达到 15% 毛利该卖多少
    python3 ship_calc.py --check            # 用实测样本校验费率公式
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
RATES = os.path.join(HERE, "rates.json")


def load_rates():
    with open(RATES, encoding="utf-8") as f:
        return json.load(f)


def billable_weight(weight_g, dims, R):
    """计费重：单边 <40cm 不抛重；否则算过抛。"""
    if not dims:
        return weight_g, "实重（未给尺寸，默认不抛）"
    limit = R["rounding"]["single_side_no_oversize_cm"]
    excess_ratio = R["rounding"]["oversize_excess_ratio"]
    if max(dims) < limit:
        return weight_g, f"实重（单边 {max(dims)}cm < {limit}cm，不抛）"
    vol_g = dims[0] * dims[1] * dims[2] / 6000 * 1000
    if vol_g <= weight_g * (1 + excess_ratio):
        return weight_g, f"实重（体积重 {vol_g:.0f}g 未超实重 30%）"
    billed = max(weight_g, vol_g - weight_g * excess_ratio)
    return billed, f"抛重（体积重 {vol_g:.0f}g，扣实重 30% 后 {billed:.0f}g）"


def freight_cny(bill_g, dest, R):
    lane = R["lanes"].get(dest.upper())
    if not lane:
        sys.exit(f"[错误] 没有 {dest} 线路费率，现有：{', '.join(R['lanes'])}")
    raw = lane["intercept"] + lane["slope_per_g"] * bill_g
    if lane["model"] == "max":
        return max(lane["base"], raw)
    return raw


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--weight", type=float, help="实重，克")
    ap.add_argument("--dims", help="外箱尺寸 cm，如 26x23x10")
    ap.add_argument("--dest", default="US", help="目的国 US / CA")
    ap.add_argument("--price", type=float, help="售价 USD")
    ap.add_argument("--cost", type=float, default=0, help="进货价 RMB")
    ap.add_argument("--plus", type=float, default=0, help="包装增重克数（箱/填充/标签），会加在 --weight 上")
    ap.add_argument("--pack", type=float, default=3, help="包装耗材 RMB，默认 3")
    ap.add_argument("--declare", help="申报价 USD。默认取 rates.json 的 default_declare_usd（5）；传 auto 表示按售价申报")
    ap.add_argument("--duty-rate", type=float, help="关税率，如 0.22；不给则用 rates.json 默认值")
    ap.add_argument("--hs", help="HS 编码，用于查 rates.json 里的分档税率")
    ap.add_argument("--fx", type=float, help="汇率，默认取 rates.json")
    ap.add_argument("--freight", type=float, help="直接用实际扣费覆盖算出来的运费（元），换线路/换价卡时用")
    ap.add_argument("--split-duty", action="store_true", help="把关税从运费里拆出来单独算（默认不拆，因为 eDIS 已结运费已含关税）")
    ap.add_argument("--margin", type=float, help="给定价钱时反算毛利；给毛利率时反算定价")
    ap.add_argument("--check", action="store_true", help="用实测样本校验费率公式")
    args = ap.parse_args()

    R = load_rates()
    fx = args.fx or R["fx_rmb_per_usd"]
    fee = R["ebay_fee"]

    if args.check:
        print(f"{'线路':<4}{'计费重':>7}{'实测运费':>10}{'公式运费':>10}{'偏差':>9}")
        worst = 0
        for s in R["samples"]:
            pred = freight_cny(s["billable_g"], s["dest"], R)
            diff = pred - s["freight_cny"]
            worst = max(worst, abs(diff))
            print(f"{s['dest']:<4}{s['billable_g']:>7}{s['freight_cny']:>10.2f}{pred:>10.2f}{diff:>+9.2f}")
        print(f"\n最大偏差 {worst:.2f} 元｜样本 {len(R['samples'])} 条")
        return 0

    if not args.weight:
        sys.exit("需要 --weight（实重克数）")

    if args.plus:
        print(f"净重 {args.weight:.0f}g + 包装 {args.plus:.0f}g = {args.weight + args.plus:.0f}g")
        args.weight += args.plus

    dims = None
    if args.dims:
        parts = [float(x) for x in args.dims.lower().replace("cm", "").replace("×", "x").split("x")]
        dims = (parts + [0, 0, 0])[:3]

    bill_g, how = billable_weight(args.weight, dims, R)
    freight = args.freight if args.freight else freight_cny(bill_g, args.dest, R)
    if args.freight:
        how += f"；运费用 --freight 实报价 {args.freight:.2f} 元覆盖"

    duty_rate = args.duty_rate
    if duty_rate is None and args.hs:
        duty_rate = R["duty"].get("by_hs", {}).get(args.hs)
    if duty_rate is None:
        duty_rate = R["duty"]["default_rate"]

    # 已结运费口径：eDIS 账单的「已结运费」本身已含关税，不再单独加，避免重复计
    allin = R["duty"].get("settled_includes_duty", False) and "--split-duty" not in sys.argv
    if allin:
        print(f"线路 {args.dest.upper()}｜实重 {args.weight:.0f}g → 计费 {bill_g:.0f}g（{how}）")
        print(f"到岸运费      {freight:>8.2f} 元（已含关税，不拆分）")
    else:
        print(f"线路 {args.dest.upper()}｜实重 {args.weight:.0f}g → 计费 {bill_g:.0f}g（{how}）")
        print(f"运费          {freight:>8.2f} 元")
        print(f"关税率        {duty_rate*100:>8.1f} %" + (f"（HS {args.hs}）" if args.hs else "（默认值）"))

    _by_price = False
    if allin:
        args.declare = None
    elif args.declare is not None:
        if str(args.declare).lower() == "auto":
            _by_price = True
        else:
            args.declare = float(args.declare)
    elif "--proportional" in sys.argv:
        _by_price = True
    if not allin:
        if _by_price:
            args.declare = None
        elif args.declare is None:
            args.declare = R["duty"].get("default_declare_usd")

    # 关税口径：有申报价就按固定申报价（关税是常数）；没有就随售价浮动
    fixed_duty = None
    if allin or args.declare is None:
        marg = fx * (1 - fee["final_value_rate"] - fee["international_rate"])
        if not allin:
            marg -= duty_rate * fx
    else:
        fixed_duty = args.declare * duty_rate * fx
        marg = fx * (1 - fee["final_value_rate"] - fee["international_rate"])
    overhead = freight + args.cost + args.pack + fee["final_value_fixed_usd"] * fx

    if args.margin and not args.price:
        p_break = (overhead + (fixed_duty or 0.0)) / marg
        need = (overhead + (fixed_duty or 0.0)) / (marg - args.margin * fx * (
            1 - fee["final_value_rate"] - fee["international_rate"]))
        print(f"\n保本价        ${p_break:>7.2f}")
        print(f"毛利 {args.margin*100:.0f}% 需定价  ${need:>7.2f}")
        return 0

    if not args.price:
        if allin:
            print(f"到岸合计      {freight:>8.2f} 元（含关税）")
            return 0
        if fixed_duty is not None:
            print(f"关税          {fixed_duty:>8.2f} 元（申报 ${args.declare:.2f} × {duty_rate*100:.0f}%）")
            print(f"到岸合计      {freight + fixed_duty:>8.2f} 元")
            return 0
        sys.exit("需要 --price（售价 USD）或 --margin（目标毛利率）")

    price = args.price
    if allin:
        declare, duty = None, 0.0
    else:
        declare = args.declare if args.declare is not None else price
        duty = fixed_duty if fixed_duty is not None else price * duty_rate * fx
    fvf = price * fee["final_value_rate"] + fee["final_value_fixed_usd"]
    intl = price * fee["international_rate"]
    net_usd = price - fvf - intl
    net_rmb = net_usd * fx
    profit = net_rmb - freight - duty - args.cost - args.pack

    tag = "含关税" if allin else f"申报 ${declare:.2f}，{duty_rate*100:.0f}% 保证金"
    print(f"\n售价 ${price:.2f}（{tag}）")
    print(f"  平台费      {-fvf*fx:>8.2f} 元（成交费+固定费）")
    print(f"  跨境费      {-intl*fx:>8.2f} 元")
    print(f"  到手        {net_rmb:>8.2f} 元")
    if not allin:
        print(f"  关税        {-duty:>8.2f} 元")
    print(f"  运费        {-freight:>8.2f} 元" + ("（已含关税）" if allin else ""))
    print(f"  进货+包装   {-(args.cost+args.pack):>8.2f} 元")
    flag = "✓" if profit > 0 else "✗"
    print(f"  毛利        {profit:>+8.2f} 元  {flag}  毛利率 {profit/net_rmb*100:+.1f}%")

    p_break = (overhead + (fixed_duty or 0.0)) / marg
    print(f"\n保本价 ${p_break:.2f}｜每涨 $1 多赚 {marg:.2f} 元")
    if not allin and args.declare is not None and args.declare < price * 0.5:
        print(f"提示：申报 ${args.declare:.2f} 明显低于售价 ${price:.2f}，属低报，橙联与 eBay 会核成交价。")
    return 0


if __name__ == "__main__":
    sys.exit(main())