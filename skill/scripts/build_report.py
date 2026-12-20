# -*- coding: utf-8 -*-
"""客运售票明细 -> 单页分析报表（HTML）v2。

在 v1 基础上扩展：
  · 字段：新增性别、年龄、准驾车型、证件到期、车辆类型、座位、保险到期、
          所属公司、班次号、乘车站点等（全部可选，有则用，无则隐藏）
  · 分析：月度趋势、驾驶员多维业绩（张数/金额/班次/退票率）、车辆排行、
          线路退票率表、保险到期预警（30/60/90 天）、扩展 KPI
  · 容错：中英文表头、多编码、多分隔符、缺字段自动隐藏

只依赖 Python 标准库；数据仅在本地处理，不上传。
"""
import argparse
import csv
import io
import json
import os
import re
import datetime
from collections import OrderedDict, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(HERE, "..", "assets", "templates", "report.html")

COLUMN_ALIASES = {
    "date": ["日期", "乘车日期", "发车日期", "date"],
    "line": ["线路", "线路名称", "线路名", "班线", "line"],
    "tickets": ["售票张数", "售票数", "销量", "售票量", "tickets"],
    "amount": ["售票金额", "售票额", "金额", "amount", "营收"],
    "refund_tickets": ["退票张数", "退票数", "refund_tickets"],
    "refund_amount": ["退票金额", "退款金额", "refund_amount"],
    "hour": ["发车时间", "发车时刻", "时刻", "时间", "hour"],
    "driver": ["驾驶员", "司机", "司机姓名", "driver"],
    "plate": ["车牌", "车牌号", "车辆", "plate"],
    "ticket_type": ["票种", "票类型", "ticket_type"],
    "company": ["所属公司", "机构", "分公司", "company"],
    "driver_gender": ["性别", "driver_gender"],
    "driver_age": ["年龄", "driver_age"],
    "license_type": ["准驾车型", "驾照类型", "license_type"],
    "license_expiry": ["证件到期", "从业资格证到期", "证件有效期", "license_expiry"],
    "vehicle_type": ["车辆类型", "车型", "vehicle_type"],
    "seats": ["座位", "座位数", "seats"],
    "insurance_expiry": ["保险到期", "保险有效期", "insurance_expiry"],
    "insurance_status": ["保险状态", "是否在保", "在保状态", "insurance_status"],
    "premium": ["保费", "保险费", "保险金额", "premium"],
    "insurer": ["保险公司", "承保公司", "insurance_company"],
    "bus_no": ["班次号", "车次", "班次编号", "bus_no"],
    "station": ["乘车站点", "上车站", "station"],
}

REQUIRED = ["date", "line", "tickets", "amount"]
LABELS = {
    "date": "日期", "line": "线路", "tickets": "售票张数", "amount": "售票金额",
    "refund_tickets": "退票张数", "refund_amount": "退票金额", "hour": "发车时间",
    "driver": "驾驶员", "plate": "车牌", "ticket_type": "票种", "company": "所属公司",
    "driver_gender": "性别", "driver_age": "年龄", "license_type": "准驾车型",
    "license_expiry": "证件到期", "vehicle_type": "车辆类型", "seats": "座位",
    "insurance_expiry": "保险到期", "insurance_status": "保险状态",
    "premium": "保费", "insurer": "保险公司", "bus_no": "班次号", "station": "乘车站点",
}


def read_text(path):
    raw = open(path, "rb").read()
    for enc in ("utf-8-sig", "utf-8", "gb18030", "gbk"):
        try:
            return raw.decode(enc), enc
        except UnicodeDecodeError:
            continue
    raise SystemExit("无法识别文件编码，请另存为 UTF-8 或 GBK 后重试：%s" % path)


def detect_delimiter(sample):
    for d in (",", "\t", ";", "|"):
        if sample.count(d) > 0:
            return d
    return ","


def norm_header(name):
    return (name or "").strip().replace("\ufeff", "").replace(" ", "").replace("　", "")


def map_columns(fields):
    fields = [norm_header(f) for f in fields]
    mapping = {}
    for key, aliases in COLUMN_ALIASES.items():
        for alias in aliases:
            for idx, f in enumerate(fields):
                if f == norm_header(alias) or norm_header(alias) in f:
                    if idx not in mapping.values():
                        mapping[key] = idx
                        break
            if key in mapping:
                break
    return mapping, fields


def to_number(v):
    if v is None:
        return 0.0
    s = str(v).strip().replace(",", "").replace("￥", "").replace("元", "")
    if s in ("", "-", "—", "nan", "None", "null"):
        return 0.0
    try:
        return float(s)
    except ValueError:
        return 0.0


def norm_date(v):
    s = str(v).strip()
    if not s:
        return ""
    m = re.match(r"^(\d{4})[-/.年](\d{1,2})[-/.月](\d{1,2})", s)
    if m:
        return "%s-%02d-%02d" % (m.group(1), int(m.group(2)), int(m.group(3)))
    return s


def load_rows(path):
    text, enc = read_text(path)
    first_line = text.split("\n", 1)[0]
    delim = detect_delimiter(first_line)
    rows = list(csv.reader(io.StringIO(text), delimiter=delim))
    if not rows:
        raise SystemExit("文件为空：%s" % path)
    header = rows[0]
    mapping, fields = map_columns(header)
    missing = [k for k in REQUIRED if k not in mapping]
    if missing:
        raise SystemExit(
            "缺少必需列：%s\n实际表头：%s\n至少需要：日期、线路、售票张数、售票金额（中英文均可）。"
            % ("、".join(LABELS[m] for m in missing), " | ".join(fields))
        )
    data = []
    for r in rows[1:]:
        if not any(str(c).strip() for c in r):
            continue
        if len(r) < len(header):
            r = r + [""] * (len(header) - len(r))
        rec = {}
        for key, idx in mapping.items():
            rec[key] = r[idx] if idx < len(r) else ""
        data.append(rec)
    if not data:
        raise SystemExit("没有解析到数据行，请检查文件是否只有表头。")
    return data, fields, mapping, enc


def build_payload(data, title, source_name, limit=150):
    by_day = defaultdict(lambda: [0.0, 0.0, 0.0])
    by_month = defaultdict(lambda: [0.0, 0.0])
    by_line = defaultdict(lambda: [0.0, 0.0, 0.0])   # 金额、退票张数、退票金额
    by_line_t = defaultdict(float)
    by_hour = defaultdict(float)
    by_driver = defaultdict(lambda: {"t": 0.0, "a": 0.0, "trips": set(), "rt": 0.0, "age": "", "lic": ""})
    by_vehicle = defaultdict(lambda: [0.0, 0.0])
    by_type = defaultdict(float)
    wk_day = [0.0, 0.0]     # 工作日：[张数, 金额]
    wk_end = [0.0, 0.0]     # 周末：[张数, 金额]
    wk_days = set()
    end_days = set()
    load_sum = 0.0
    load_cnt = 0
    lic_ledger = {}         # 驾驶员 -> 证件信息
    total_t = total_a = ref_t = ref_a = 0.0
    has_refund = has_hour = has_driver = has_type = False
    dates = []
    lines, drivers, vehicles, busnos = set(), set(), set(), set()
    insur_upcoming = []   # (到期日, 车牌, 公司)
    insur_seen = set()
    ins_ledger = {}       # 车牌 -> 保险台账（车辆与保险联动）

    for rec in data:
        d = norm_date(rec.get("date"))
        line = (rec.get("line") or "未标注线路").strip()
        t = to_number(rec.get("tickets"))
        a = to_number(rec.get("amount"))
        total_t += t
        total_a += a
        by_day[d][0] += t
        by_day[d][1] += a
        by_month[d[:7]][0] += t
        by_month[d[:7]][1] += a
        by_line[line][0] += a
        by_line[line][1] += to_number(rec.get("refund_tickets"))
        by_line[line][2] += to_number(rec.get("refund_amount"))
        by_line_t[line] += t
        if d:
            dates.append(d)
            try:
                wd = datetime.date(*[int(x) for x in d.split("-")]).weekday()
                if wd >= 5:
                    wk_end[0] += t
                    wk_end[1] += a
                    end_days.add(d)
                else:
                    wk_day[0] += t
                    wk_day[1] += a
                    wk_days.add(d)
            except Exception:
                pass
        seats = to_number(rec.get("seats"))
        if seats > 0 and t > 0:
            load_sum += min(t / seats, 1.0)
            load_cnt += 1
        lines.add(line)
        bn = (rec.get("bus_no") or "").strip()
        if bn:
            busnos.add(bn)
        rt = rec.get("refund_tickets")
        ra = rec.get("refund_amount")
        if rt is not None or ra is not None:
            has_refund = True
            by_day[d][2] += to_number(rt)
            ref_t += to_number(rt)
            ref_a += to_number(ra)
        hv = rec.get("hour")
        if hv:
            has_hour = True
            h = str(hv).strip()[:2]
            if h.isdigit():
                by_hour[int(h)] += t
        dv = (rec.get("driver") or "").strip()
        if dv:
            has_driver = True
            drivers.add(dv)
            by_driver[dv]["t"] += t
            by_driver[dv]["a"] += a
            bn = (rec.get("bus_no") or "").strip()
            if bn:
                by_driver[dv]["trips"].add(bn)
            by_driver[dv]["rt"] += to_number(rec.get("refund_tickets"))
            if not by_driver[dv].get("age"):
                by_driver[dv]["age"] = (rec.get("driver_age") or "").strip()
            if not by_driver[dv].get("lic"):
                by_driver[dv]["lic"] = (rec.get("license_type") or "").strip()
            le = (rec.get("license_expiry") or "").strip()
            if le and dv not in lic_ledger:
                lic_ledger[dv] = {
                    "expiry": norm_date(le), "lic": (rec.get("license_type") or "").strip(),
                    "age": (rec.get("driver_age") or "").strip(),
                    "gender": (rec.get("driver_gender") or "").strip(),
                }
        pv = (rec.get("plate") or "").strip()
        if pv:
            vehicles.add(pv)
            by_vehicle[pv][0] += t
            by_vehicle[pv][1] += a
        tv = (rec.get("ticket_type") or "").strip()
        if tv:
            has_type = True
            by_type[tv] += a
        ie = (rec.get("insurance_expiry") or "").strip()
        if ie and pv and pv not in insur_seen:
            try:
                dd = datetime.date(*[int(x) for x in norm_date(ie).split("-")])
                insur_seen.add(pv)
                insur_upcoming.append((dd, pv, (rec.get("company") or "-").strip()))
                ins_ledger[pv] = {
                    "expiry": str(dd),
                    "status_raw": (rec.get("insurance_status") or "").strip(),
                    "premium": to_number(rec.get("premium")),
                    "insurer": (rec.get("insurer") or "-").strip(),
                    "company": (rec.get("company") or "-").strip(),
                    "vtype": (rec.get("vehicle_type") or "-").strip(),
                    "seats": (rec.get("seats") or "").strip(),
                }
            except Exception:
                pass

    day_keys = sorted([d for d in by_day if d])
    month_keys = sorted([m for m in by_month if m])
    insur_upcoming.sort()

    # 驾驶员多维业绩
    driver_list = []
    if has_driver:
        for name, v in sorted(by_driver.items(), key=lambda kv: kv[1]["a"], reverse=True)[:8]:
            driver_list.append({
                "name": name,
                "tickets": round(v["t"], 0),
                "amount": round(v["a"], 2),
                "trips": len(v["trips"]) if v["trips"] else 0,
                "refundRate": round(v["rt"] / v["t"] * 100, 2) if v["t"] else 0,
                "age": v.get("age", ""),
                "lic": v.get("lic", ""),
            })

    # 车辆排行
    vehicle_top = []
    if vehicles:
        for pv, (t, a) in sorted(by_vehicle.items(), key=lambda kv: kv[1][1], reverse=True)[:6]:
            vehicle_top.append({"plate": pv, "tickets": round(t, 0), "amount": round(a, 2)})

    # 线路退票率表
    line_refund = []
    for line, (a, rt, ra) in sorted(by_line.items(), key=lambda kv: kv[1][0], reverse=True)[:8]:
        lt = by_line_t.get(line, 0)
        line_refund.append({
            "line": line, "amount": round(a, 2), "tickets": round(lt, 0),
            "refundTickets": round(rt, 0), "refundAmount": round(ra, 2),
            "refundRate": round(rt / lt * 100, 2) if lt else 0,
        })

    # 保险台账与到期预警（以数据最大日期为基准日；车辆与保险联动）
    ins_summary = None
    if ins_ledger:
        base_s = max(dates) if dates else datetime.date.today().isoformat()
        try:
            base = datetime.date(*[int(x) for x in base_s.split("-")])
        except Exception:
            base = datetime.date.today()
        n_insured = n_expiring = n_expired = n_60 = n_90 = 0
        premium_total = 0.0
        premium_cnt = 0
        items = []
        for pv, v in ins_ledger.items():
            dd = datetime.date(*[int(x) for x in v["expiry"].split("-")])
            delta = (dd - base).days
            status = v["status_raw"]
            if not status:
                if delta < 0:
                    status = "已过期"
                elif delta <= 30:
                    status = "待续保"
                else:
                    status = "在保"
            if status == "已过期":
                n_expired += 1
            elif status == "待续保" or 0 <= delta <= 30:
                n_expiring += 1
            else:
                n_insured += 1
            if 31 <= delta <= 60:
                n_60 += 1
            elif 61 <= delta <= 90:
                n_90 += 1
            if v["premium"] > 0:
                premium_total += v["premium"]
                premium_cnt += 1
            items.append({
                "plate": pv, "expiry": v["expiry"], "status": status,
                "premium": round(v["premium"], 2), "insurer": v["insurer"],
                "company": v["company"], "vtype": v["vtype"], "seats": v["seats"],
            })
        items.sort(key=lambda x: x["expiry"])
        ins_summary = {
            "base": str(base),
            "total": len(items),
            "insured": n_insured, "expiring": n_expiring, "expired": n_expired,
            "n30": n_expiring, "n60": n_60, "n90": n_90,
            "insuredRate": round(n_insured / len(items) * 100, 1) if items else 0,
            "premiumTotal": round(premium_total, 2),
            "premiumAvg": round(premium_total / premium_cnt, 2) if premium_cnt else 0,
            "items": items[:10],
        }

    # 环比（金额、张数，按最后一个完整月与其前一月比较）
    mom = {"amount": None, "tickets": None, "prev": "", "cur": ""}
    if len(month_keys) >= 2:
        cur_m, prev_m = month_keys[-1], month_keys[-2]
        pa, pt = by_month[prev_m][1], by_month[prev_m][0]
        ca, ct = by_month[cur_m][1], by_month[cur_m][0]
        mom = {
            "amount": round((ca - pa) / pa * 100, 1) if pa else None,
            "tickets": round((ct - pt) / pt * 100, 1) if pt else None,
            "prev": prev_m, "cur": cur_m,
        }

    # 工作日 / 周末
    weekend = {
        "weekdayTickets": round(wk_day[0], 0), "weekendTickets": round(wk_end[0], 0),
        "weekdayAmount": round(wk_day[1], 2), "weekendAmount": round(wk_end[1], 2),
        "weekdayDays": len(wk_days), "weekendDays": len(end_days),
        "avgWeekday": round(wk_day[0] / len(wk_days), 0) if wk_days else 0,
        "avgWeekend": round(wk_end[0] / len(end_days), 0) if end_days else 0,
    }

    # 驾驶员证件到期
    license_summary = None
    if lic_ledger:
        base_s2 = max(dates) if dates else datetime.date.today().isoformat()
        try:
            base2 = datetime.date(*[int(x) for x in base_s2.split("-")])
        except Exception:
            base2 = datetime.date.today()
        lic_items = []
        n_exp = n_30 = n_60 = 0
        for name, v in lic_ledger.items():
            exp = v["expiry"]
            if not re.match(r"^\d{4}-\d{2}-\d{2}$", exp):
                continue
            delta = (datetime.date(*[int(x) for x in exp.split("-")]) - base2).days
            if delta < 0:
                n_exp += 1
            elif delta <= 30:
                n_30 += 1
            elif delta <= 60:
                n_60 += 1
            lic_items.append({"name": name, "expiry": exp, "lic": v["lic"],
                              "age": v["age"], "gender": v["gender"], "delta": delta})
        lic_items.sort(key=lambda x: x["expiry"])
        license_summary = {"base": base_s2, "total": len(lic_items),
                           "expired": n_exp, "n30": n_30, "n60": n_60,
                           "items": lic_items[:10]}

    # 明细预览：只保留源文件实际存在的列
    preview_keys_all = ["date", "line", "hour", "ticket_type", "tickets", "amount",
                        "refund_tickets", "refund_amount", "driver", "plate",
                        "company", "license_type", "vehicle_type", "insurance_expiry",
                        "insurance_status", "premium", "insurer", "bus_no", "station"]
    keyset = set(data[0].keys()) if data else set()
    preview_keys = [k for k in preview_keys_all if k in keyset]

    payload = OrderedDict()
    payload["title"] = title
    payload["source"] = source_name
    payload["generated"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    payload["rowCount"] = len(data)
    payload["dateRange"] = [min(dates), max(dates)] if dates else ["", ""]
    payload["kpis"] = OrderedDict([
        ("tickets", round(total_t, 0)),
        ("amount", round(total_a, 2)),
        ("refundTickets", round(ref_t, 0)),
        ("refundAmount", round(ref_a, 2)),
        ("avgPrice", round(total_a / total_t, 2) if total_t else 0),
        ("refundRate", round(ref_t / total_t * 100, 2) if total_t else 0),
        ("lines", len(lines)),
        ("trips", len(busnos) if busnos else len(data)),
        ("drivers", len(drivers)),
        ("vehicles", len(vehicles)),
        ("insuredVehicles", ins_summary["insured"] if ins_summary else 0),
        ("insurancePremium", ins_summary["premiumTotal"] if ins_summary else 0),
        ("loadFactor", round(load_sum / load_cnt * 100, 1) if load_cnt else 0),
        ("momTickets", mom["tickets"]),
        ("momAmount", mom["amount"]),
    ])
    payload["hasRefund"] = has_refund
    payload["daily"] = {
        "labels": day_keys,
        "tickets": [round(by_day[d][0], 0) for d in day_keys],
        "amount": [round(by_day[d][1], 2) for d in day_keys],
        "refund": [round(by_day[d][2], 0) for d in day_keys],
    }
    payload["monthly"] = {
        "labels": month_keys,
        "tickets": [round(by_month[m][0], 0) for m in month_keys],
        "amount": [round(by_month[m][1], 2) for m in month_keys],
        "mom": mom,
    }
    payload["weekend"] = weekend
    payload["license"] = license_summary
    line_sorted = sorted(by_line.items(), key=lambda kv: kv[1][0], reverse=True)[:10]
    payload["lineTop"] = {
        "labels": [p[0] for p in line_sorted],
        "values": [round(p[1][0], 2) for p in line_sorted],
    }
    payload["lineRefund"] = line_refund
    payload["driverTop"] = driver_list if driver_list else None
    payload["vehicleTop"] = vehicle_top if vehicle_top else None
    type_sorted = sorted(by_type.items(), key=lambda kv: kv[1], reverse=True)[:6] if has_type else []
    payload["typeShare"] = {
        "labels": [p[0] for p in type_sorted],
        "values": [round(p[1], 2) for p in type_sorted],
    } if has_type else None
    payload["hourDist"] = None
    if has_hour:
        hours = sorted(by_hour.keys())
        payload["hourDist"] = {
            "labels": ["%d时" % h for h in hours],
            "values": [round(by_hour[h], 0) for h in hours],
        }
    payload["insurance"] = ins_summary
    payload["preview"] = {
        "cols": [LABELS.get(k, k) for k in preview_keys],
        "rows": [[str(rec.get(k, "") or "") for k in preview_keys] for rec in data[:limit]],
        "limit": limit, "total": len(data),
    }
    return payload


def render(payload, template_path):
    with open(template_path, "r", encoding="utf-8") as f:
        tpl = f.read()
    data_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    return (tpl.replace("{{TITLE}}", payload["title"])
               .replace("{{DATA}}", data_json)
               .replace("{{GENERATED}}", payload["generated"]))


def main():
    ap = argparse.ArgumentParser(description="把客运售票明细 CSV 生成单页分析报表（HTML）v2")
    ap.add_argument("--input", required=True, help="输入 CSV 路径")
    ap.add_argument("--output", default="报表.html", help="输出 HTML 路径")
    ap.add_argument("--title", default="", help="报表标题，默认取文件名")
    ap.add_argument("--limit", type=int, default=150, help="明细预览行数，默认 150")
    args = ap.parse_args()
    if not os.path.exists(args.input):
        raise SystemExit("找不到输入文件：%s" % args.input)

    data, fields, mapping, enc = load_rows(args.input)
    title = args.title or os.path.splitext(os.path.basename(args.input))[0] + " 分析报表"
    payload = build_payload(data, title, os.path.basename(args.input), args.limit)
    html = render(payload, TEMPLATE)
    out = args.output
    os.makedirs(os.path.dirname(os.path.abspath(out)) or ".", exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write(html)

    k = payload["kpis"]
    print("已完成：%s" % os.path.abspath(out))
    print("编码 %s；数据行 %d；%s ~ %s" % (enc, payload["rowCount"], payload["dateRange"][0] or "-", payload["dateRange"][1] or "-"))
    print("售票 %.0f 张 / %.2f 元；退票 %.0f 张 / %.2f 元；客单价 %.2f 元" % (
        k["tickets"], k["amount"], k["refundTickets"], k["refundAmount"], k["avgPrice"]))
    print("线路 %d｜班次 %d｜驾驶员 %d｜车辆 %d" % (k["lines"], k["trips"], k["drivers"], k["vehicles"]))
    if payload.get("insurance"):
        ins = payload["insurance"]
        print("保险：车辆 %d 辆，在保 %d｜待续保 %d｜已过期 %d；保费合计 %.2f 元（件均 %.2f）" % (
            ins["total"], ins["insured"], ins["expiring"], ins["expired"],
            ins["premiumTotal"], ins["premiumAvg"]))


if __name__ == "__main__":
    main()
