# -*- coding: utf-8 -*-
"""Java 后端岗位数据 -> Excel 导出
数据源(均为 crawler_iv8.py 产出):
  - iv8_crawl_jobs.json     列表(含 query 字段标记来源关键词)
  - iv8_crawl_details.json  详情(JD/地址/经纬度)
输出: BOSS直聘-广州-Java后端岗位.xlsx
"""
import glob
import json
import os
import sys

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from export_excel import COLUMNS, WRAP_COLS, build_row

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "BOSS直聘-广州-Java后端岗位.xlsx")
JAVA_QUERIES = {"java", "Java后端", "后端开发", "后端工程师", "Java开发", "Java架构师"}


def load_java_jobs():
    p = os.path.join(HERE, "iv8_crawl_jobs.json")
    with open(p, encoding="utf-8") as f:
        jobs = json.load(f)
    return [j for j in jobs if j.get("query") in JAVA_QUERIES]


def load_details():
    details = {}
    for pat in ["iv8_crawl_details.json", "detail_auto_results.json", "det_*.json", "batch_detail_*.json"]:
        for p in glob.glob(os.path.join(HERE, pat)):
            try:
                with open(p, encoding="utf-8") as f:
                    data = json.load(f)
                items = data if isinstance(data, list) else data.get("details", [])
                for d in items:
                    if d.get("encryptJobId"):
                        details[d["encryptJobId"]] = d
            except (OSError, json.JSONDecodeError, AttributeError):
                continue
    return details


def main():
    jobs = load_java_jobs()
    if not jobs:
        print("iv8_crawl_jobs.json 里没有 Java 关键词的职位(先跑 java_crawl30.py)")
        sys.exit(1)
    details = load_details()
    print(f"Java 岗位 {len(jobs)} 条,详情池 {len(details)} 条")

    wb = Workbook()
    ws = wb.active
    ws.title = "广州Java后端岗位"

    header_fill = PatternFill("solid", fgColor="548235")
    header_font = Font(color="FFFFFF", bold=True)
    wrap = Alignment(wrap_text=True, vertical="top")

    for col, (name, width) in enumerate(COLUMNS, 1):
        cell = ws.cell(row=1, column=col, value=name)
        cell.fill = header_fill
        cell.font = header_font
        ws.column_dimensions[get_column_letter(col)].width = width
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(COLUMNS))}1"

    rows, missing_jd = [], 0
    for lst in jobs:
        det = details.get(lst.get("encryptJobId"))
        if det is None:
            missing_jd += 1
        rows.append(build_row(lst, det))
    rows.sort(key=lambda r: (r[2] is None, -(r[2] or 0), -(r[3] or 0)))

    for r_idx, row in enumerate(rows, 2):
        for c_idx, val in enumerate(row, 1):
            cell = ws.cell(row=r_idx, column=c_idx, value=val)
            if COLUMNS[c_idx - 1][0] in WRAP_COLS:
                cell.alignment = wrap
            if COLUMNS[c_idx - 1][0] == "职位链接":
                cell.hyperlink = val
                cell.font = Font(color="0563C1", underline="single")

    wb.save(OUT)
    print(f"已导出 {len(rows)} 个 Java 岗位 -> {OUT}")
    if missing_jd:
        print(f"提示: {missing_jd} 个职位暂无 JD(本轮时长内未采到详情,重跑 java_crawl30.py 会续采)")


if __name__ == "__main__":
    main()
