# -*- coding: utf-8 -*-
"""BOSS直聘爬虫岗位数据 -> Excel 导出
数据源:
  - jobs_all.json              列表数据(薪资/公司规模/区域/福利等)
  - det_*.json / detail_auto_results.json   详情数据(JD/地址/经纬度)
  按 encryptJobId 合并,输出带筛选/冻结/换行的 xlsx。
"""
import glob
import json
import os
import re
import sys

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "BOSS直聘-广州-爬虫岗位.xlsx")

COLUMNS = [
    ("职位名称", 18),
    ("薪资", 11),
    ("薪资下限(K)", 10),
    ("薪资上限(K)", 10),
    ("公司名称", 18),
    ("公司规模", 11),
    ("公司地址", 34),
    ("区域", 14),
    ("融资阶段", 11),
    ("公司行业", 15),
    ("经验要求", 9),
    ("学历要求", 9),
    ("技能标签", 26),
    ("福利", 30),
    ("HR", 14),
    ("招聘人数", 9),
    ("职位描述(JD)", 80),
    ("经度", 10),
    ("纬度", 10),
    ("职位链接", 14),
]

WRAP_COLS = {"技能标签", "福利", "职位描述(JD)", "公司地址", "区域"}
SAL_RE = re.compile(r"(\d+)(?:-(\d+))?K")


def parse_salary(desc):
    """'12-20K' -> (12, 20); '15-25K·14薪' -> (15, 25)"""
    if not desc:
        return None, None
    m = SAL_RE.search(str(desc))
    if not m:
        return None, None
    lo = int(m.group(1))
    hi = int(m.group(2)) if m.group(2) else lo
    return lo, hi


def load_list_jobs():
    p = os.path.join(HERE, "jobs_all.json")
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def load_details():
    """合并所有详情文件(det_*.json / batch_detail_*.json 为 {details:[]};detail_auto_results.json 为裸数组)"""
    details = {}
    patterns = ["det_*.json", "batch_detail_*.json", "detail_auto_results.json"]
    for pat in patterns:
        for p in glob.glob(os.path.join(HERE, pat)):
            try:
                with open(p, encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, list):
                    items = data
                else:
                    items = data.get("details", [])
                for d in items:
                    if d.get("encryptJobId"):
                        details[d["encryptJobId"]] = d
            except (OSError, json.JSONDecodeError, AttributeError):
                continue
    return details


def build_row(lst, det):
    det = det or {}
    salary = lst.get("salaryDesc") or ""
    lo, hi = parse_salary(salary)
    area = " ".join(x for x in [lst.get("areaDistrict"), lst.get("businessDistrict")] if x)
    skills = "、".join(filter(None, [
        "、".join(lst.get("skills") or []),
        "、".join(det.get("showSkills") or []),
        "、".join(lst.get("jobLabels") or []),
    ]))
    welfare = "、".join(lst.get("welfareList") or [])
    hr = " ".join(x for x in [
        det.get("bossName") or lst.get("bossName"),
        det.get("bossTitle") or lst.get("bossTitle"),
    ] if x)
    link = f"https://www.zhipin.com/job_detail/{lst.get('encryptJobId', '')}.html"
    gps = det.get("lon") or (lst.get("gps") or {}).get("longitude") or ""
    gps_lat = det.get("lat") or (lst.get("gps") or {}).get("latitude") or ""
    jd = (det.get("jd") or "").strip()

    return [
        lst.get("jobName") or "",
        salary, lo, hi,
        det.get("brandName") or lst.get("brandName") or "",
        det.get("scaleName") or lst.get("brandScaleName") or "",
        det.get("address") or area or "",
        area,
        det.get("stageName") or lst.get("brandStageName") or "",
        det.get("industryName") or lst.get("brandIndustry") or "",
        lst.get("jobExperience") or "",
        lst.get("jobDegree") or "",
        skills, welfare, hr,
        det.get("recruitmentCountDesc") or "",
        jd, gps, gps_lat, link,
    ]


def main():
    jobs = load_list_jobs()
    if not jobs:
        print("jobs_all.json 为空,先采集列表")
        sys.exit(1)
    details = load_details()
    print(f"列表 {len(jobs)} 条,详情 {len(details)} 条")

    wb = Workbook()
    ws = wb.active
    ws.title = "广州爬虫岗位"

    header_fill = PatternFill("solid", fgColor="4472C4")
    header_font = Font(color="FFFFFF", bold=True)
    wrap = Alignment(wrap_text=True, vertical="top")

    for col, (name, width) in enumerate(COLUMNS, 1):
        cell = ws.cell(row=1, column=col, value=name)
        cell.fill = header_fill
        cell.font = header_font
        ws.column_dimensions[get_column_letter(col)].width = width
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(COLUMNS))}1"

    rows = []
    missing_jd = 0
    for lst in jobs:
        det = details.get(lst.get("encryptJobId"))
        if det is None:
            missing_jd += 1
        rows.append(build_row(lst, det))
    # 按薪资下限降序,薪资缺失排最后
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
    print(f"已导出 {len(rows)} 个职位 -> {OUT}")
    if missing_jd:
        print(f"提示: {missing_jd} 个职位无 JD(securityId 失效或已下线),仅含列表数据")


if __name__ == "__main__":
    main()
