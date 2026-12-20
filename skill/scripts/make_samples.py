# -*- coding: utf-8 -*-
"""生成两组脱敏样例数据（全部为程序合成的假数据，不含任何真实经营信息）。"""
import csv, random, os, datetime

random.seed(20261220)
BASE = os.path.dirname(os.path.abspath(__file__))

LINES = [
    ("南昌—赣州", "南昌长途汽车站", "赣州汽车站", 428, 118),
    ("南昌—九江", "南昌长途汽车站", "九江汽车站", 152, 58),
    ("南昌—上饶", "南昌长途汽车站", "上饶汽车站", 236, 76),
    ("赣州—吉安", "赣州汽车站", "吉安汽车站", 186, 62),
    ("南昌—抚州", "南昌长途汽车站", "抚州汽车站", 96, 38),
    ("九江—景德镇", "九江汽车站", "景德镇汽车站", 154, 56),
    ("宜春—萍乡", "宜春汽车站", "萍乡汽车站", 108, 42),
    ("上饶—鹰潭", "上饶汽车站", "鹰潭汽车站", 92, 34),
]
DRIVERS = ["张建国", "李卫东", "王海涛", "刘海峰", "周明", "吴晓东", "陈志强", "黄伟"]
PLATES = ["赣ANW176", "赣AD6580", "赣F73768", "赣F00611D", "赣AJC017", "赣A22918", "赣D31866", "赣E09201"]
TICKET_TYPES = ["全票", "半票", "优惠票"]

def gen_detail(path, days=19, rows_per_day=16):
    start = datetime.date(2026, 12, 1)
    head = ["日期", "线路", "发车时间", "班次", "票种", "售票张数", "售票金额",
            "退票张数", "退票金额", "检票张数", "驾驶员", "车牌"]
    out = [head]
    for d in range(days):
        day = start + datetime.timedelta(days=d)
        weekend = day.weekday() >= 5
        for _ in range(rows_per_day):
            line, a, b, km, price = random.choice(LINES)
            hour = random.choice([6, 7, 8, 9, 10, 11, 13, 14, 15, 16, 17, 18, 19])
            minute = random.choice([0, 10, 20, 30, 40, 50])
            bus = "%02d:%02d" % (hour, minute)
            ttype = random.choices(TICKET_TYPES, weights=[82, 9, 9])[0]
            base = 42 if "赣州" in line else (24 if "九江" in line else 16)
            tickets = max(3, int(random.gauss(base * (1.15 if weekend else 1.0), base * 0.28)))
            factor = 0.5 if ttype == "半票" else (0.9 if ttype == "优惠票" else 1.0)
            amount = round(tickets * price * factor, 2)
            refund_t = 0 if random.random() > 0.14 else random.randint(1, 4)
            refund_a = round(refund_t * price * factor, 2)
            checked = max(0, tickets - refund_t - (0 if random.random() > 0.05 else random.randint(1, 3)))
            out.append([day.isoformat(), line, bus, line[:2] + bus.replace(":", ""),
                        ttype, tickets, amount, refund_t, refund_a, checked,
                        random.choice(DRIVERS), random.choice(PLATES)])
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        csv.writer(f).writerows(out)
    return len(out) - 1

def gen_minimal(path):
    """最简四列，用于验证字段最少时也能跑通。"""
    start = datetime.date(2026, 11, 20)
    head = ["日期", "线路", "售票张数", "售票金额"]
    out = [head]
    for d in range(14):
        day = start + datetime.timedelta(days=d)
        for line, a, b, km, price in LINES[:5]:
            tickets = random.randint(20, 90)
            out.append([day.isoformat(), line, tickets, round(tickets * price, 2)])
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        csv.writer(f).writerows(out)
    return len(out) - 1

if __name__ == "__main__":
    s = os.path.join(BASE, "售票明细_示例.csv")
    m = os.path.join(BASE, "精简字段_示例.csv")
    n1 = gen_detail(s)
    n2 = gen_minimal(m)
    print(s, n1, "行")
    print(m, n2, "行")
