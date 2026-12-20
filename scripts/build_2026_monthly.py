#!/usr/bin/env python3
"""
Build script for Nattandiya Community 2026 Monthly Insights Dashboards.

Reads the 12 monthly Facebook Group Insights .xlsx exports from raw-exports/2026/
strictly by SHEET NAME and HEADER NAME (never by column index), deduplicates the
Nov 30 boundary overlap in File 12, handles Facebook retention cutoffs & Day-1 +1
seed artifact flags, extracts static/latest-28d snapshots once from File 12,
verifies all exact 2026 YTD checksums, and outputs:
  - public/insights/data/monthly-public-data.js  (window.PUBLIC_MONTHLY_2026)
  - public/insights/admins/data/admins-data.js   (window.ADMINS_PROFILES + window.ADMINS_SNAPSHOTS)
"""

from __future__ import annotations

import datetime as dt
import json
import math
import re
import statistics
import sys
from pathlib import Path
from typing import Any

import openpyxl

REPO_ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = REPO_ROOT / "raw-exports" / "2026"
PUBLIC_DATA_OUT = REPO_ROOT / "public" / "insights" / "data" / "monthly-public-data.js"
ADMINS_DATA_OUT = REPO_ROOT / "public" / "insights" / "admins" / "data" / "admins-data.js"

WORKBOOK_SPECS = [
    (1, "1 Facebook_Group_Insights_12-20-2026.xlsx"),
    (2, "2 Facebook_Group_Insights_12-20-2026.xlsx"),
    (3, "3 Facebook_Group_Insights_12-20-2026.xlsx"),
    (4, "4 Facebook_Group_Insights_12-20-2026.xlsx"),
    (5, "5 Facebook_Group_Insights_12-20-2026.xlsx"),
    (6, "6 Facebook_Group_Insights_12-20-2026.xlsx"),
    (7, "7 Facebook_Group_Insights_12-20-2026.xlsx"),
    (8, "8 Facebook_Group_Insights_12-20-2026.xlsx"),
    (9, "9 Facebook_Group_Insights_12-20-2026.xlsx"),
    (10, "10 Facebook_Group_Insights_12-20-2026.xlsx"),
    (11, "11 Facebook_Group_Insights_12-20-2026.xlsx"),
    (12, "12 Dec 19 Facebook_Group_Insights_12-20-2026.xlsx"),
]

JOINED_RETENTION_START = "2026-09-24"
ACTIVE_RETENTION_START = "2026-09-22"

MONTH_LABELS = {
    1: {"si": "2026 ජනවාරි", "ta": "2026 ஜனவரி", "en": "Jan 2026"},
    2: {"si": "2026 පෙබරවාරි", "ta": "2026 பெப்ரவரி", "en": "Feb 2026"},
    3: {"si": "2026 මාර්තු", "ta": "2026 மார்ச்", "en": "Mar 2026"},
    4: {"si": "2026 අප්‍රේල්", "ta": "2026 ஏப்ரல்", "en": "Apr 2026"},
    5: {"si": "2026 මැයි", "ta": "2026 மே", "en": "May 2026"},
    6: {"si": "2026 ජූනි", "ta": "2026 ஜூன்", "en": "Jun 2026"},
    7: {"si": "2026 ජූලි", "ta": "2026 ஜூலை", "en": "Jul 2026"},
    8: {"si": "2026 අගෝස්තු", "ta": "2026 ஆகஸ்ட்", "en": "Aug 2026"},
    9: {"si": "2026 සැප්තැම්බර්", "ta": "2026 செப்டம்பர்", "en": "Sep 2026"},
    10: {"si": "2026 ඔක්තෝබර්", "ta": "2026 அக்டோபர்", "en": "Oct 2026"},
    11: {"si": "2026 නොවැම්බර්", "ta": "2026 நவம்பர்", "en": "Nov 2026"},
    12: {
        "si": "2026 දෙසැම්බර්* (දින 18 MTD)",
        "ta": "2026 டிசம்பர்* (18 நாட்கள் MTD)",
        "en": "Dec 2026* (18d MTD)",
    },
}

ADMIN_MONTH_LABELS = {
    **{k: v for k, v in MONTH_LABELS.items() if k < 12},
    12: {
        "si": "2026 දෙසැම්බර්* (නොවැ 30–දෙසැ 18)",
        "ta": "2026 டிசம்பர்* (நவ 30–டிச 18)",
        "en": "Dec 2026* (Nov 30–Dec 18)",
    },
}

DAY_ORDER = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
HOUR_ORDER = [
    "12 AM", "1 AM", "2 AM", "3 AM", "4 AM", "5 AM", "6 AM", "7 AM", "8 AM", "9 AM", "10 AM", "11 AM",
    "12 PM", "1 PM", "2 PM", "3 PM", "4 PM", "5 PM", "6 PM", "7 PM", "8 PM", "9 PM", "10 PM", "11 PM",
]


def parse_num(val: Any, context: str = "") -> int:
    """Strip surrounding quotes and commas, verify non-null/non-NaN, and return integer."""
    if val is None:
        raise ValueError(f"Null value encountered ({context})")
    if isinstance(val, bool):
        raise ValueError(f"Unexpected bool value ({context})")
    if isinstance(val, (int, float)):
        if math.isnan(val) or math.isinf(val):
            raise ValueError(f"NaN/Inf encountered ({context})")
        return int(round(val))
    cleaned = str(val).strip()
    if (cleaned.startswith('"') and cleaned.endswith('"')) or (cleaned.startswith("'") and cleaned.endswith("'")):
        cleaned = cleaned[1:-1].strip()
    cleaned = cleaned.replace(",", "").strip()
    if not cleaned:
        raise ValueError(f"Empty numeric string ({context})")
    num = float(cleaned)
    if math.isnan(num) or math.isinf(num):
        raise ValueError(f"NaN/Inf after string parse ({context})")
    return int(round(num))


def parse_pct(val: Any, context: str = "") -> float:
    """Parse percentage value like '12.1%' or 0.121 into a float percent (e.g., 12.1)."""
    if val is None:
        raise ValueError(f"Null percentage ({context})")
    if isinstance(val, (int, float)):
        if math.isnan(val) or math.isinf(val):
            raise ValueError(f"NaN percentage ({context})")
        return round(float(val) * 100.0, 2) if val <= 1.0 and val > 0 else round(float(val), 2)
    cleaned = str(val).strip().strip('"').strip("'").replace("%", "").replace(",", "").strip()
    return round(float(cleaned), 2)


def parse_iso_date(val: Any, context: str = "") -> str:
    """Normalize date cell into YYYY-MM-DD."""
    if isinstance(val, dt.datetime):
        return val.date().isoformat()
    if isinstance(val, dt.date):
        return val.isoformat()
    s = str(val or "").strip()
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    raise ValueError(f"Unrecognized date '{val}' ({context})")


def read_sheet_dicts(wb: openpyxl.Workbook, sheet_name: str) -> list[dict[str, Any]]:
    """Read worksheet strictly by sheet name and header row names."""
    if sheet_name not in wb.sheetnames:
        raise KeyError(f"Missing required sheet '{sheet_name}' (found: {wb.sheetnames})")
    ws = wb[sheet_name]
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return []
    headers = [str(h).strip() if h is not None else "" for h in rows[0]]
    result: list[dict[str, Any]] = []
    for r_idx, row in enumerate(rows[1:], start=2):
        if row is None or all(c is None or str(c).strip() == "" for c in row):
            continue
        row_dict = {headers[i]: row[i] if i < len(row) else None for i in range(len(headers)) if headers[i]}
        row_dict["__row_num__"] = r_idx
        result.append(row_dict)
    return result


def extract_verbatim_admins_profiles() -> str:
    """Read existing window.ADMINS_PROFILES block verbatim from admins-data.js."""
    src = ADMINS_DATA_OUT.read_text(encoding="utf-8")
    m = re.search(r"(window\.ADMINS_PROFILES\s*=\s*\{.*?\n\};)", src, flags=re.DOTALL)
    if not m:
        raise RuntimeError(f"Could not locate window.ADMINS_PROFILES in {ADMINS_DATA_OUT}")
    return m.group(1)


def main() -> int:
    daily_by_date: dict[str, dict[str, Any]] = {}
    duplicate_dates: list[str] = []
    popular_days_by_month: dict[str, dict[str, int]] = {}
    popular_times_by_month: dict[str, dict[str, Any]] = {}
    admin_snapshots: list[dict[str, Any]] = []
    latest_wb: openpyxl.Workbook | None = None

    for month_num, filename in WORKBOOK_SPECS:
        xlsx_path = RAW_DIR / filename
        if not xlsx_path.exists():
            raise FileNotFoundError(f"Missing workbook: {xlsx_path}")

        wb = openpyxl.load_workbook(xlsx_path, read_only=True, data_only=True)
        month_id = f"2026-{month_num:02d}"

        # 1. Daily Numbers (read strictly by header name)
        dn_rows = read_sheet_dicts(wb, "Daily Numbers")
        required_dn_cols = ["Date", "Posts", "Comments", "Reactions", "Joined", "Posted or Commented", "Viewed"]
        for row in dn_rows:
            for col in required_dn_cols:
                if col not in row:
                    raise KeyError(f"Missing column '{col}' in {filename} [Daily Numbers]")
            date_str = parse_iso_date(row["Date"], f"{filename} row {row['__row_num__']}")

            # Critical deduplication: File 12 contains 2026-11-30 overlapping with File 11
            if month_num == 12 and date_str == "2026-11-30":
                continue

            if date_str in daily_by_date:
                duplicate_dates.append(date_str)
                continue

            ctx = f"{filename} Daily Numbers {date_str}"
            posts = parse_num(row["Posts"], f"{ctx} Posts")
            comments = parse_num(row["Comments"], f"{ctx} Comments")
            reactions = parse_num(row["Reactions"], f"{ctx} Reactions")
            raw_joined = parse_num(row["Joined"], f"{ctx} Joined")
            raw_active = parse_num(row["Posted or Commented"], f"{ctx} Posted or Commented")
            viewed = parse_num(row["Viewed"], f"{ctx} Viewed")

            joined_avail = date_str >= JOINED_RETENTION_START
            active_avail = date_str >= ACTIVE_RETENTION_START

            daily_by_date[date_str] = {
                "date": date_str,
                "month": date_str[:7],
                "posts": posts,
                "comments": comments,
                "reactions": reactions,
                "joined": raw_joined if joined_avail else None,
                "active": raw_active if active_avail else None,
                "viewed": viewed,
                "joinedAvailable": joined_avail,
                "activeAvailable": active_avail,
                "isDay1Export": row["__row_num__"] == 2,
            }

        # 2. Popular Days (month-scoped)
        pd_rows = read_sheet_dicts(wb, "Popular Days")
        pd_map: dict[str, int] = {}
        for row in pd_rows:
            day_name = str(row["Name"]).strip()
            pd_map[day_name] = parse_num(row["Value"], f"{filename} Popular Days {day_name}")
        popular_days_by_month[month_id] = {d: pd_map[d] for d in DAY_ORDER}

        # 3. Popular Times (month-scoped)
        pt_rows = read_sheet_dicts(wb, "Popular Times")
        pt_by_day: dict[str, list[int]] = {}
        for row in pt_rows:
            day_name = str(row["Popular Times"]).strip()
            pt_by_day[day_name] = [
                parse_num(row[h], f"{filename} Popular Times {day_name} {h}") for h in HOUR_ORDER
            ]
        popular_times_by_month[month_id] = {
            "days": DAY_ORDER,
            "hours": HOUR_ORDER,
            "matrix": [pt_by_day[d] for d in DAY_ORDER],
            "note": "Nov 30–Dec 18 export window" if month_num == 12 else f"{month_id} calendar month",
        }

        # 4. Admins and Moderators (12 monthly non-overlapping snapshots; Dec has 1-day Nov 30 boundary note)
        adm_rows = read_sheet_dicts(wb, "Admins and Moderators")
        admins_list = []
        for row in adm_rows:
            name = str(row["Admin"]).strip()
            if not name:
                continue
            admins_list.append({
                "name": name,
                "postsApproved": parse_num(row["Posts approved"], f"{filename} {name} Posts approved"),
                "postsDeclined": parse_num(row["Posts declined"], f"{filename} {name} Posts declined"),
                "postsRemoved": parse_num(row["Posts removed"], f"{filename} {name} Posts removed"),
                "participantsApproved": parse_num(row["Participants Approved"], f"{filename} {name} Participants Approved"),
                "participantsDeclined": parse_num(row["Participants Declined"], f"{filename} {name} Participants Declined"),
            })

        month_dates = sorted(d for d in daily_by_date if d.startswith(month_id))
        if month_num < 12:
            period_start = month_dates[0]
            period_end = month_dates[-1]
            days_count = len(month_dates)
            snap_date = period_end
        else:
            period_start = "2026-11-30"
            period_end = "2026-12-18"
            days_count = 19
            snap_date = "2026-12-18"

        admin_snapshots.append({
            "id": month_id,
            "snapshotDate": snap_date,
            "periodType": "calendar-month",
            "periodStart": period_start,
            "periodEnd": period_end,
            "daysCount": days_count,
            "isPartial": month_num == 12,
            "verifiedNonOverlapping": month_num < 12,
            "boundaryOverlapDays": 1 if month_num == 12 else 0,
            "sourceFile": filename,
            "sheetName": "Admins and Moderators",
            "labels": ADMIN_MONTH_LABELS[month_num],
            "admins": admins_list,
        })

        if month_num == 12:
            latest_wb = wb
        else:
            wb.close()

    assert latest_wb is not None

    # Extract Static / Latest-28d Sheets ONCE from File 12
    age_rows = read_sheet_dicts(latest_wb, "Members--Age and Gender")
    age_gender = []
    for row in age_rows:
        women = parse_num(row["Women"], f"Age {row['Age Range']} Women")
        men = parse_num(row["Men"], f"Age {row['Age Range']} Men")
        custom = parse_num(row["Custom Gender"], f"Age {row['Age Range']} Custom")
        age_gender.append({
            "ageRange": str(row["Age Range"]).strip(),
            "women": women,
            "womenPct": parse_pct(row["% Women"], f"Age {row['Age Range']} % Women"),
            "men": men,
            "menPct": parse_pct(row["% Men"], f"Age {row['Age Range']} % Men"),
            "custom": custom,
            "customPct": parse_pct(row["% Custom Gender"], f"Age {row['Age Range']} % Custom"),
            "total": women + men + custom,
        })

    city_rows = read_sheet_dicts(latest_wb, "Members--City")
    top_cities = [
        {
            "city": str(row["Top Cities"]).strip(),
            "value": parse_num(row["Value"], f"City {row['Top Cities']}"),
        }
        for row in city_rows
    ]

    country_rows = read_sheet_dicts(latest_wb, "Members--Country")
    top_countries = [
        {
            "country": str(row["Name"]).strip(),
            "value": parse_num(row["Value"], f"Country {row['Name']}"),
        }
        for row in country_rows
    ]

    post_rows = read_sheet_dicts(latest_wb, "Top Posts (last 28 days)")
    top_posts = [
        {
            "text": "" if row["Top Posts"] is None else str(row["Top Posts"]).strip(),
            "member": str(row["Member"] or "").strip(),
            "comments": parse_num(row["Comments"], f"TopPost row {row['__row_num__']} Comments"),
            "reactions": parse_num(row["Reactions"], f"TopPost row {row['__row_num__']} Reactions"),
            "views": parse_num(row["Views"], f"TopPost row {row['__row_num__']} Views"),
            "link": str(row["Link"] or "").strip(),
        }
        for row in post_rows
    ]

    latest_wb.close()

    # Sort Daily Numbers & check continuous calendar coverage
    daily_list = [daily_by_date[d] for d in sorted(daily_by_date.keys())]
    start_dt = dt.date(2026, 1, 1)
    end_dt = dt.date(2026, 12, 18)
    expected_dates = [(start_dt + dt.timedelta(days=i)).isoformat() for i in range((end_dt - start_dt).days + 1)]
    actual_dates = [r["date"] for r in daily_list]
    missing_dates = sorted(set(expected_dates) - set(actual_dates))

    # Build monthly rollup summaries
    monthly_summaries = []
    for month_num in range(1, 13):
        month_id = f"2026-{month_num:02d}"
        m_rows = [r for r in daily_list if r["month"] == month_id]
        m_posts = sum(r["posts"] for r in m_rows)
        m_comments = sum(r["comments"] for r in m_rows)
        m_reactions = sum(r["reactions"] for r in m_rows)
        m_eng = m_comments + m_reactions
        m_views = sum(r["viewed"] for r in m_rows)
        m_joined_rows = [r for r in m_rows if r["joinedAvailable"]]
        m_active_rows = [r for r in m_rows if r["activeAvailable"]]

        monthly_summaries.append({
            "id": month_id,
            "monthNum": month_num,
            "labels": MONTH_LABELS[month_num],
            "periodStart": m_rows[0]["date"],
            "periodEnd": m_rows[-1]["date"],
            "daysCount": len(m_rows),
            "isPartial": month_num == 12,
            "posts": m_posts,
            "comments": m_comments,
            "reactions": m_reactions,
            "engagement": m_eng,
            "viewed": m_views,
            "avgViewsPerDay": round(m_views / len(m_rows), 1),
            "medianViews": float(statistics.median(r["viewed"] for r in m_rows)),
            "avgPostsPerDay": round(m_posts / len(m_rows), 1),
            "avgEngPerPost": round(m_eng / m_posts, 2) if m_posts else 0.0,
            "joined": sum(r["joined"] for r in m_joined_rows) if m_joined_rows else None,
            "joinedAvailableDays": len(m_joined_rows),
            "joinedAvailable": len(m_joined_rows) > 0,
            "activeAvg": round(sum(r["active"] for r in m_active_rows) / len(m_active_rows), 1) if m_active_rows else None,
            "activePeak": max(r["active"] for r in m_active_rows) if m_active_rows else None,
            "activeAvailableDays": len(m_active_rows),
            "activeAvailable": len(m_active_rows) > 0,
            "popularDays": popular_days_by_month[month_id],
            "popularTimes": popular_times_by_month[month_id],
        })

    # =========================================================================
    # EXACT PROGRAMMATIC VERIFICATION CHECKSUMS (STEP 2 & STEP 3)
    # =========================================================================
    ytd_posts = sum(r["posts"] for r in daily_list)
    ytd_comments = sum(r["comments"] for r in daily_list)
    ytd_reactions = sum(r["reactions"] for r in daily_list)
    ytd_eng = ytd_comments + ytd_reactions
    ytd_views = sum(r["viewed"] for r in daily_list)
    ytd_avg_eng_per_post = round(ytd_eng / ytd_posts, 2)

    dec_m = monthly_summaries[11]
    nov_m = monthly_summaries[10]
    peak_day = daily_by_date["2026-12-05"]

    joined_86 = [r for r in daily_list if r["joinedAvailable"]]
    active_88 = [r for r in daily_list if r["activeAvailable"]]
    joined_86_sum = sum(r["joined"] for r in joined_86)
    active_88_avg = round(sum(r["active"] for r in active_88) / len(active_88), 1)

    # Admins YTD aggregates
    adm_pa = sum(a["postsApproved"] for s in admin_snapshots for a in s["admins"])
    adm_pd = sum(a["postsDeclined"] for s in admin_snapshots for a in s["admins"])
    adm_pr = sum(a["postsRemoved"] for s in admin_snapshots for a in s["admins"])
    adm_post_actions = adm_pa + adm_pd + adm_pr
    adm_ma = sum(a["participantsApproved"] for s in admin_snapshots for a in s["admins"])
    adm_md = sum(a["participantsDeclined"] for s in admin_snapshots for a in s["admins"])
    adm_part_actions = adm_ma + adm_md
    adm_grand = adm_post_actions + adm_part_actions
    adm_decline_rate = round((adm_pd / (adm_pa + adm_pd)) * 100, 1)

    adm_monthly_totals = [
        sum(
            a["postsApproved"] + a["postsDeclined"] + a["postsRemoved"] + a["participantsApproved"] + a["participantsDeclined"]
            for a in s["admins"]
        )
        for s in admin_snapshots
    ]
    by_admin: dict[str, int] = {}
    for s in admin_snapshots:
        for a in s["admins"]:
            tot = a["postsApproved"] + a["postsDeclined"] + a["postsRemoved"] + a["participantsApproved"] + a["participantsDeclined"]
            by_admin[a["name"]] = by_admin.get(a["name"], 0) + tot

    checks = [
        ("Daily unique dates == 352", len(daily_list) == 352, len(daily_list)),
        ("Date range 2026-01-01 .. 2026-12-18", actual_dates[0] == "2026-01-01" and actual_dates[-1] == "2026-12-18", f"{actual_dates[0]}..{actual_dates[-1]}"),
        ("Duplicate dates == 0", len(duplicate_dates) == 0, len(duplicate_dates)),
        ("Missing dates == 0", len(missing_dates) == 0, len(missing_dates)),
        ("YTD Posts == 88,792", ytd_posts == 88792, ytd_posts),
        ("YTD Comments == 79,588", ytd_comments == 79588, ytd_comments),
        ("YTD Reactions == 149,544", ytd_reactions == 149544, ytd_reactions),
        ("YTD Total Engagement == 229,132", ytd_eng == 229132, ytd_eng),
        ("YTD Views == 7,019,973", ytd_views == 7019973, ytd_views),
        ("YTD Avg Eng/Post == 2.58", ytd_avg_eng_per_post == 2.58, ytd_avg_eng_per_post),
        ("Dec 1-18 MTD days == 18", dec_m["daysCount"] == 18, dec_m["daysCount"]),
        ("Dec MTD Posts == 7,405", dec_m["posts"] == 7405, dec_m["posts"]),
        ("Dec MTD Comments == 5,197", dec_m["comments"] == 5197, dec_m["comments"]),
        ("Dec MTD Reactions == 12,702", dec_m["reactions"] == 12702, dec_m["reactions"]),
        ("Dec MTD Views == 595,145", dec_m["viewed"] == 595145, dec_m["viewed"]),
        ("Dec Avg Views/day == 33,063.6", dec_m["avgViewsPerDay"] == 33063.6, dec_m["avgViewsPerDay"]),
        ("Dec Median Views == 21,612.5", dec_m["medianViews"] == 21612.5, dec_m["medianViews"]),
        ("Nov Median Views == 21,535.5", nov_m["medianViews"] == 21535.5, nov_m["medianViews"]),
        ("Peak Day 2026-12-05 values", (
            peak_day["viewed"] == 198029
            and peak_day["reactions"] == 2889
            and peak_day["comments"] == 660
            and peak_day["joined"] == 147
            and peak_day["active"] == 507
            and peak_day["posts"] == 398
        ), peak_day),
        ("Joined 2026-09-24..12-18 (86d) == 3,836", len(joined_86) == 86 and joined_86_sum == 3836, f"{len(joined_86)}d / {joined_86_sum}"),
        ("Posted or Commented 2026-09-22..12-18 (88d) avg == 242.6", len(active_88) == 88 and active_88_avg == 242.6, f"{len(active_88)}d / {active_88_avg}"),
        ("Admins unique accounts == 9", len(by_admin) == 9, len(by_admin)),
        ("Admins PA == 11,439", adm_pa == 11439, adm_pa),
        ("Admins PD == 3,257", adm_pd == 3257, adm_pd),
        ("Admins PR == 152", adm_pr == 152, adm_pr),
        ("Admins Post Actions == 14,848", adm_post_actions == 14848, adm_post_actions),
        ("Admins MA == 1,277", adm_ma == 1277, adm_ma),
        ("Admins MD == 18", adm_md == 18, adm_md),
        ("Admins Part Actions == 1,295", adm_part_actions == 1295, adm_part_actions),
        ("Admins Grand Total == 16,143", adm_grand == 16143, adm_grand),
        ("Admins Weighted Post Decline Rate == 22.2%", adm_decline_rate == 22.2, adm_decline_rate),
        ("Admins Monthly Totals [1427..1435]", adm_monthly_totals == [1427, 1565, 2303, 1164, 1113, 2922, 1291, 944, 751, 762, 466, 1435], adm_monthly_totals),
        ("Top 1: Lihini Tharuka Nikawela == 10,138", by_admin.get("Lihini Tharuka Nikawela") == 10138, by_admin.get("Lihini Tharuka Nikawela")),
        ("Top 2: Srimal Priyanga == 1,533", by_admin.get("Srimal Priyanga") == 1533, by_admin.get("Srimal Priyanga")),
        ("Top 3: Nattandiya නාත්තන්ඩිය நாத்தாண்டியா == 1,030", by_admin.get("Nattandiya නාත්තන්ඩිය நாத்தாண்டியா") == 1030, by_admin.get("Nattandiya නාත්තන්ඩිය நாத்தாண்டியா")),
        ("Static Snapshot: 110 Top Posts, 100 Cities, 97 Countries, 7 Age Bands", len(top_posts) == 110 and len(top_cities) == 100 and len(top_countries) == 97 and len(age_gender) == 7, (len(top_posts), len(top_cities), len(top_countries), len(age_gender))),
    ]

    all_passed = True
    print("=" * 72)
    print("2026 MONTHLY INSIGHTS VERIFICATION CHECKSUMS")
    print("=" * 72)
    for label, ok, val in checks:
        status = "PASS" if ok else "FAIL"
        if not ok:
            all_passed = False
        print(f"[{status}] {label} -> {val}")
    print("=" * 72)

    if not all_passed:
        print("ERROR: One or more checksum assertions FAILED!", file=sys.stderr)
        return 1

    # Write public/insights/data/monthly-public-data.js
    PUBLIC_DATA_OUT.parent.mkdir(parents=True, exist_ok=True)
    public_payload = {
        "generatedAt": "2026-12-20",
        "snapshotDate": "2026-12-20",
        "coverage": {
            "start": "2026-01-01",
            "end": "2026-12-18",
            "totalDays": len(daily_list),
            "joinedRetentionStart": JOINED_RETENTION_START,
            "activeRetentionStart": ACTIVE_RETENTION_START,
            "decOverlapDroppedDate": "2026-11-30",
        },
        "ytdSummary": {
            "posts": ytd_posts,
            "comments": ytd_comments,
            "reactions": ytd_reactions,
            "engagement": ytd_eng,
            "viewed": ytd_views,
            "avgEngPerPost": ytd_avg_eng_per_post,
            "joined": joined_86_sum,
            "joinedDays": len(joined_86),
            "activeAvg": active_88_avg,
            "activeDays": len(active_88),
            "peakDay": peak_day,
        },
        "months": monthly_summaries,
        "daily": daily_list,
        "latestSnapshot": {
            "label": "Dec 20, 2026",
            "topPostsWindow": "Latest 28 Days — Dec 20, 2026",
            "ageGender": age_gender,
            "topCities": top_cities,
            "topCountries": top_countries,
            "topPosts": top_posts,
        },
    }

    public_js = (
        "/**\n"
        " * Nattandiya Community Group — Verified 2026 Monthly Public Insights Dataset\n"
        " * Generated by scripts/build_2026_monthly.py from 12 monthly Facebook Group Insights exports.\n"
        " * Coverage: 2026-01-01 to 2026-12-18 (352 unique days; Nov 30 overlap deduplicated from File 12).\n"
        " */\n"
        f"window.PUBLIC_MONTHLY_2026 = {json.dumps(public_payload, ensure_ascii=False, indent=2)};\n"
    )
    PUBLIC_DATA_OUT.write_text(public_js, encoding="utf-8")

    # Write public/insights/admins/data/admins-data.js preserving window.ADMINS_PROFILES verbatim
    profiles_block = extract_verbatim_admins_profiles()
    admins_js = (
        "/**\n"
        " * Nattandiya Community Group — Verified 2026 Monthly Admins & Moderators Dataset\n"
        " *\n"
        " * `window.ADMINS_PROFILES` maps display names to circular avatars and\n"
        " * Facebook group roles (preserved verbatim).\n"
        " *\n"
        " * `window.ADMINS_SNAPSHOTS` contains the 12 calendar-month 2026 exports\n"
        " * generated by scripts/build_2026_monthly.py (Jan–Nov non-overlapping;\n"
        " * Dec export covers Nov 30–Dec 18 with a 1-day boundary overlap note).\n"
        " */\n"
        f"{profiles_block}\n\n"
        f"window.ADMINS_SNAPSHOTS = {json.dumps(admin_snapshots, ensure_ascii=False, indent=2)};\n"
    )
    ADMINS_DATA_OUT.write_text(admins_js, encoding="utf-8")

    print(f"Wrote {PUBLIC_DATA_OUT} ({PUBLIC_DATA_OUT.stat().st_size:,} bytes)")
    print(f"Wrote {ADMINS_DATA_OUT} ({ADMINS_DATA_OUT.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
