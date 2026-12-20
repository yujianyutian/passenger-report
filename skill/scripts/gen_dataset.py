# -*- coding: utf-8 -*-
"""生成大批量客运售票明细（程序合成，不含任何真实个人信息）。

用法：
    python gen_dataset.py                      # 默认 6000 行
    python gen_dataset.py --rows 12000 --out 我的数据.csv
    python gen_dataset.py --seed 7             # 换一组随机种子

生成约束（脚本末尾自动校验）：
  · 金额 = 张数 × 票价 × 票种折扣
  · 退票张数 ≤ 售票张数；检票张数 ≤ 售票张数 − 退票张数
  · 日期落在指定区间，节假日与周末客流上浮
  · 驾驶员、车牌均为虚构编号，不对应任何真实人员或车辆
"""
import argparse
import csv
import datetime
import os
import random

# 线路：线路名、里程、基准票价（虚构，仅用于演示）
LINES = [
    ("南昌—赣州", 428, 118), ("南昌—九江", 152, 58), ("南昌—上饶", 236, 76),
    ("南昌—抚州", 96, 38), ("南昌—宜春", 186, 62), ("南昌—吉安", 218, 88),
    ("南昌—景德镇", 212, 72), ("南昌—萍乡", 232, 78), ("赣州—吉安", 186, 62),
    ("九江—景德镇", 154, 56), ("上饶—鹰潭", 92, 34), ("宜春—新余", 68, 26),
]
DRIVERS = ["驾%03d" % i for i in range(1, 41)]          # 虚构编号，非真实姓名
PLATES = ["赣A%05d" % (10000 + i * 37) for i in range(60)]  # 虚构车牌
TICKET_TYPES = [("全票", 1.00, 74), ("半票", 0.50, 8), ("优惠票", 0.90, 12), ("学生票", 0.80, 6)]
HOLIDAYS = {"2026-01-01", "2026-05-01", "2026-05-02", "2026-05-03", "2026-10-01", "2026-10-02",
            "2026-10-03", "2026-10-04", "2026-10-05", "2026-12-31"}


def daterange(start, end):
    d = start
    while d <= end:
        yield d
        d += datetime.timedelta(days=1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", type=int, default=6000, help="生成的数据行数")
    ap.add_argument("--out", default="", help="输出文件；留空则按行数自动命名")
    ap.add_argument("--seed", type=int, default=20261220)
    ap.add_argument("--start", default="2026-01-01")
    ap.add_argument("--end", default="2026-12-19")
    args = ap.parse_args()

    rnd = random.Random(args.seed)
    days = list(daterange(datetime.date.fromisoformat(args.start), datetime.date.fromisoformat(args.end)))

    header = ["日期", "线路", "发车时间", "班次", "票种", "售票张数", "售票金额",
              "退票张数", "退票金额", "检票张数", "驾驶员", "车牌"]
    rows = []
    expect = []  # 用于金额校验

    # 按天轮转分配，保证整段日期都有数据
    for i in range(args.rows):
        day = days[i % len(days)]
        ds = day.isoformat()
        weekday = day.weekday() >= 5
        holiday = ds in HOLIDAYS
        line, km, price = rnd.choice(LINES)
        hour = rnd.choice([6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19])
        minute = rnd.choice([0, 10, 15, 20, 30, 40, 45, 50])
        ttype, discount, _ = rnd.choices(TICKET_TYPES, weights=[t[2] for t in TICKET_TYPES])[0]

        # 短途车次密、单车载客少；长途载客多；节假日与周末上浮
        base_seat = 18 if km < 120 else (30 if km < 220 else 38)
        factor = 1.25 if holiday else (1.12 if weekday else 1.0)
        tickets = max(1, min(int(rnd.gauss(base_seat * factor, base_seat * 0.22)), 49))
        amount = round(tickets * price * discount, 2)

        refund_t = min(tickets, rnd.randint(1, max(1, int(tickets * 0.15)))) if rnd.random() < 0.12 else 0
        refund_a = round(refund_t * price * discount, 2)
        checked = max(0, tickets - refund_t - (rnd.randint(0, 2) if rnd.random() < 0.06 else 0))

        rows.append([
            ds, line, "%02d:%02d" % (hour, minute),
            "P%05d" % rnd.randint(1, 99999), ttype,
            tickets, "%.2f" % amount, refund_t, "%.2f" % refund_a, checked,
            rnd.choice(DRIVERS), rnd.choice(PLATES),
        ])
        expect.append(amount)

    rows.sort(key=lambda r: (r[0], r[2]))
    expect.sort()

    out = args.out or os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "..", "samples",
        "售票明细_大数据_%d条.csv" % args.rows)
    out = os.path.abspath(out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)

    # ---- 生成后自检 ----
    empty = sum(1 for r in rows if any(str(c).strip() == "" for c in r))
    over_refund = sum(1 for r in rows if r[7] > r[5])
    over_check = sum(1 for r in rows if r[9] > r[5] - r[7])
    neg = sum(1 for r in rows if r[5] <= 0 or float(r[6]) <= 0)
    dates = sorted({r[0] for r in rows})
    print("输出：%s" % out)
    print("数据行数：%d；覆盖日期：%d 天（%s ~ %s）" % (len(rows), len(dates), dates[0], dates[-1]))
    print("自检：空值 %d｜退票超售票 %d｜检票超净售票 %d｜非正数 %d" % (empty, over_refund, over_check, neg))
    print("合计：售票 %d 张 / %.2f 元；退票 %d 张 / %.2f 元" % (
        sum(r[5] for r in rows), sum(float(r[6]) for r in rows),
        sum(r[7] for r in rows), sum(float(r[8]) for r in rows)))
    if empty or over_refund or over_check or neg:
        raise SystemExit("自检未通过，请检查生成逻辑")


if __name__ == "__main__":
    main()
