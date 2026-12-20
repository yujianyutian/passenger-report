# -*- coding: utf-8 -*-
"""客运售票明细 -> 单页分析报表（HTML）。

用法：
    python build_report.py --input 售票明细.csv --output 报表.html --title "12月售票分析"

只依赖 Python 标准库，不需要安装第三方包；数据仅在本地处理，不上传。
"""
import argparse
import csv
import io
import json
import os
import sys
import datetime
from collections import OrderedDict, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(HERE, "..", "templates", "report.html")

# 列名容错：中英文、常见别名均可识别
COLUMN_ALIASES = {
    "date": ["日期", "乘车日期", "发车日期", "date", "日期(date)"],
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
}

REQUIRED = ["date", "line", "tickets", "amount"]
LABELS = {
    "date": "日期", "line": "线路", "tickets": "售票张数", "amount": "售票金额",
    "refund_tickets": "退票张数", "refund_amount": "退票金额", "hour": "发车时间",
    "driver": "驾驶员", "plate": "车牌", "ticket_type": "票种", "company": "所属公司",
}


def read_text(path):
    """自动识别常见编码：UTF-8(含 BOM) / GBK。"""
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
    """把实际表头映射到标准字段。"""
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
    s = str(v).strip().replace(",", "").replace("￥", "").replace("¥", "").replace("元", "")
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
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d", "%Y年%m月%d日", "%Y-%m-%d %H:%M:%S", "%Y/%m/%d %H:%M:%S"):
        try:
            return datetime.datetime.strptime(s, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    # 兜底：截取前 10 位
    if len(s) >= 10 and s[4] in "-/.":
        return s[:10].replace("/", "-").replace(".", "-")
    return s


def load_rows(path):
    text, enc = read_text(path)
    first_line = text.split("\n", 1)[0]
    delim = detect_delimiter(first_line)
    reader = csv.reader(io.StringIO(text), delimiter=delim)
    rows = list(reader)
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


def build_payload(data, title, source_name, limit=120, mapping=None):
    by_day = defaultdict(lambda: [0.0, 0.0, 0.0, 0.0])
    by_line = defaultdict(float)
    by_hour = defaultdict(float)
    by_driver = defaultdict(float)
    by_type = defaultdict(float)
    total_t = total_a = ref_t = ref_a = check_t = 0.0
    has_refund = has_hour = has_driver = has_type = False
    dates = []

    for rec in data:
        d = norm_date(rec.get("date"))
        line = (rec.get("line") or "未标注线路").strip()
        t = to_number(rec.get("tickets"))
        a = to_number(rec.get("amount"))
        total_t += t
        total_a += a
        by_day[d][0] += t
        by_day[d][1] += a
        by_line[line] += a
        if d:
            dates.append(d)
        rt = rec.get("refund_tickets")
        ra = rec.get("refund_amount")
        if rt is not None or ra is not None:
            has_refund = True
            by_day[d][2] += to_number(rt)
            by_day[d][3] += to_number(ra)
            ref_t += to_number(rt)
            ref_a += to_number(ra)
        hv = rec.get("hour")
        if hv:
            has_hour = True
            h = str(hv).strip()[:2]
            hh = int(h) if h.isdigit() else None
            if hh is not None:
                by_hour[hh] += t
        dv = (rec.get("driver") or "").strip()
        if dv:
            has_driver = True
            by_driver[dv] += a
        tv = (rec.get("ticket_type") or "").strip()
        if tv:
            has_type = True
            by_type[tv] += a

    day_keys = sorted([d for d in by_day if d])

    def top_pairs(dct, n=8):
        pairs = sorted(dct.items(), key=lambda kv: kv[1], reverse=True)[:n]
        return {"labels": [p[0] for p in pairs], "values": [round(p[1], 2) for p in pairs]}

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
    ])
    payload["hasRefund"] = has_refund
    payload["daily"] = {
        "labels": day_keys,
        "tickets": [round(by_day[d][0], 0) for d in day_keys],
        "amount": [round(by_day[d][1], 2) for d in day_keys],
        "refund": [round(by_day[d][2], 0) for d in day_keys],
    }
    payload["lineTop"] = top_pairs(by_line, 10)
    payload["hourDist"] = None
    if has_hour:
        hours = sorted(by_hour.keys())
        payload["hourDist"] = {
            "labels": ["%d时" % h for h in hours],
            "values": [round(by_hour[h], 0) for h in hours],
        }
    payload["driverTop"] = top_pairs(by_driver, 8) if has_driver else None
    payload["typeShare"] = top_pairs(by_type, 6) if has_type else None

    # 明细预览：只保留源文件实际存在的列
    preview_keys_all = ["date", "line", "hour", "ticket_type", "tickets", "amount",
                        "refund_tickets", "refund_amount", "driver", "plate"]
    mapping = mapping or {k: 0 for k in preview_keys_all}
    preview_keys = [k for k in preview_keys_all if k in mapping]
    preview_cols = [LABELS.get(k, k) for k in preview_keys]
    rows = []
    for rec in data[:limit]:
        rows.append([str(rec.get(k, "") or "") for k in preview_keys])
    payload["preview"] = {"cols": preview_cols, "rows": rows, "limit": limit, "total": len(data)}
    return payload


def render(payload, template_path):
    with open(template_path, "r", encoding="utf-8") as f:
        tpl = f.read()
    data_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    html = (tpl.replace("{{TITLE}}", payload["title"])
               .replace("{{DATA}}", data_json)
               .replace("{{GENERATED}}", payload["generated"]))
    return html


def main():
    ap = argparse.ArgumentParser(description="把客运售票明细 CSV 生成单页分析报表（HTML）")
    ap.add_argument("--input", required=True, help="输入 CSV 路径（UTF-8 或 GBK）")
    ap.add_argument("--output", default="报表.html", help="输出 HTML 路径")
    ap.add_argument("--title", default="", help="报表标题，默认取文件名")
    ap.add_argument("--limit", type=int, default=120, help="明细预览行数，默认 120")
    args = ap.parse_args()

    if not os.path.exists(args.input):
        raise SystemExit("找不到输入文件：%s" % args.input)

    data, fields, mapping, enc = load_rows(args.input)
    title = args.title or os.path.splitext(os.path.basename(args.input))[0] + " 分析报表"
    payload = build_payload(data, title, os.path.basename(args.input), args.limit, mapping)
    html = render(payload, TEMPLATE)

    out = args.output
    os.makedirs(os.path.dirname(os.path.abspath(out)) or ".", exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write(html)

    k = payload["kpis"]
    print("已完成：%s" % os.path.abspath(out))
    print("识别编码：%s；数据行：%d；日期范围：%s ~ %s" % (
        enc, payload["rowCount"], payload["dateRange"][0] or "-", payload["dateRange"][1] or "-"))
    print("售票：%.0f 张 / %.2f 元；退票：%.0f 张 / %.2f 元；客单价 %.2f 元" % (
        k["tickets"], k["amount"], k["refundTickets"], k["refundAmount"], k["avgPrice"]))
    print("已用列：%s" % "、".join("%s←%s" % (LABELS[k2], fields[v]) for k2, v in mapping.items()))


if __name__ == "__main__":
    main()
