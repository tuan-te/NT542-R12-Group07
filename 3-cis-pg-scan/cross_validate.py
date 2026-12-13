#!/usr/bin/env python3
"""
Công cụ Đối chiếu Kết quả Kiểm toán Độc lập (Cross-Validation)
So sánh kết quả giữa bộ quét tự viết của Nhóm 7 (master_cis_scan.sh - CSV)
và công cụ chuẩn bên ngoài (cis_benchmarks_tools - JSON).
"""

import csv
import json
import sys
import os
from datetime import datetime


def load_group_csv(csv_path):
    results = {}
    with open(csv_path, mode="r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            cid = row.get("Control_ID", "").strip()
            if cid:
                results[cid] = {
                    "title": row.get("Control_Title", "").strip(),
                    "status": row.get("Status", "").strip().upper(),
                    "actual": row.get("Actual_Value", "").strip(),
                    "finding": row.get("Finding", "").strip(),
                }
    return results


def extract_external_controls(raw_json):
    """Trích xuất {control_id: {status, type, detail, error}} từ JSON của cis_benchmarks_tools."""
    found = {}

    # Ưu tiên đọc trực tiếp mảng 'results' chuẩn của cis_benchmarks_tools
    if isinstance(raw_json, dict) and isinstance(raw_json.get("results"), list):
        for item in raw_json["results"]:
            if not isinstance(item, dict):
                continue
            cid = str(item.get("number", "")).strip()
            status = str(item.get("status", "")).strip().upper()
            if cid and status:
                out_txt = str(item.get("output", "")).strip().replace("\n", " ")[:120]
                err_txt = str(item.get("error", "")).strip().replace("\n", " ")[:120]
                found[cid] = {
                    "status": status,
                    "type": str(item.get("type", "")).strip(),
                    "detail": err_txt if err_txt else out_txt,
                }
        return found

    # Fallback: duyệt đệ quy nếu gặp định dạng JSON khác
    def _walk(obj):
        if isinstance(obj, dict):
            cid = None
            for k in ("number", "id", "control_id", "rule_id", "cis_id", "control"):
                if k in obj and isinstance(obj[k], (str, int, float)):
                    val = str(obj[k]).strip()
                    if val and val[0].isdigit() and "." in val:
                        cid = val
                        break
            status = None
            for k in ("status", "result", "state"):
                if k in obj and isinstance(obj[k], str):
                    status = obj[k].strip().upper()
                    break
            if cid and status:
                detail = ""
                for dk in ("error", "message", "details", "reason", "actual", "output"):
                    if dk in obj and obj[dk]:
                        detail = str(obj[dk]).strip().replace("\n", " ")[:120]
                        break
                found[cid] = {"status": status, "type": "", "detail": detail}
            for v in obj.values():
                _walk(v)
        elif isinstance(obj, list):
            for item in obj:
                _walk(item)

    _walk(raw_json)
    return found


def classify_comparison(g_stat, e_stat):
    if e_stat == "NOT_FOUND":
        return "Không có trong tool ngoài"
    if e_stat in ("MANUAL", "N/A", "NOT APPLICABLE"):
        return "KHÔNG SO SÁNH (tool ngoài: manual/N/A)"
    if g_stat == e_stat:
        return "KHỚP (Match)"
    if g_stat == "WARN":
        return "CẦN XEM XÉT (Manual/Warn)"
    if {g_stat, e_stat} == {"PASS", "FAIL"}:
        return "LỆCH (Mismatch)"
    return f"KHÁC ({g_stat} vs {e_stat})"


def main():
    if len(sys.argv) < 3:
        print("Cách dùng: python3 cross_validate.py <group_report.csv> <external_report.json>")
        sys.exit(1)

    csv_path = sys.argv[1]
    json_path = sys.argv[2]

    if not os.path.exists(csv_path):
        print(f"[ERROR] Không tìm thấy file CSV: {csv_path}")
        sys.exit(1)
    if not os.path.exists(json_path):
        print(f"[ERROR] Không tìm thấy file JSON: {json_path}")
        sys.exit(1)

    group_data = load_group_csv(csv_path)
    with open(json_path, mode="r", encoding="utf-8") as f:
        raw_json = json.load(f)
    ext_data = extract_external_controls(raw_json)

    ts = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    out_dir = os.path.dirname(csv_path) or "."
    out_csv = os.path.join(out_dir, f"cross_validation_{ts}.csv")
    out_md = os.path.join(out_dir, f"cross_validation_{ts}.md")

    rows = []
    stats = {"match": 0, "mismatch": 0, "review": 0, "missing": 0}

    print("=" * 105)
    print(f"{'CIS ID':<8} | {'Nhóm 7':<8} | {'External Tool':<14} | {'Đối chiếu':<26} | {'Tên tiêu chí'}")
    print("=" * 105)

    for cid, g_info in group_data.items():
        g_stat = g_info["status"]
        e_info = ext_data.get(cid, {"status": "NOT_FOUND", "detail": ""})
        e_stat = e_info["status"]
        comp = classify_comparison(g_stat, e_stat)

        if "KHỚP" in comp:
            stats["match"] += 1
        elif "LỆCH" in comp:
            stats["mismatch"] += 1
        elif "Không có" in comp:
            stats["missing"] += 1
        else:
            stats["review"] += 1

        title_short = (g_info["title"][:42] + "...") if len(g_info["title"]) > 45 else g_info["title"]
        print(f"{cid:<8} | {g_stat:<8} | {e_stat:<14} | {comp:<26} | {title_short}")

        rows.append({
            "Control_ID": cid,
            "Control_Title": g_info["title"],
            "Group07_Tool": g_stat,
            "External_Tool": e_stat,
            "Comparison": comp,
            "Group07_Actual": g_info["actual"],
            "External_Detail": e_info["detail"],
        })

    print("=" * 105)
    print(f"Tổng số tiêu chí đối chiếu : {len(group_data)} (Tool ngoài quét tổng cộng: {len(ext_data)} controls)")
    print(f"  - Khớp hoàn toàn (Match) : {stats['match']}")
    print(f"  - Lệch (Mismatch)        : {stats['mismatch']}")
    print(f"  - Manual / Warn          : {stats['review']}")
    print(f"  - Không tìm thấy ID      : {stats['missing']}")

    # Xuất CSV (UTF-8 BOM)
    with open(out_csv, mode="w", encoding="utf-8-sig", newline="") as f:
        fieldnames = [
            "Control_ID", "Control_Title", "Group07_Tool",
            "External_Tool", "Comparison", "Group07_Actual", "External_Detail"
        ]
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    # Xuất Markdown bảng đối chiếu để dán vào báo cáo
    with open(out_md, mode="w", encoding="utf-8") as f:
        f.write("# BẢNG ĐỐI CHIẾU KẾT QUẢ KIỂM TOÁN ĐỘC LẬP (CROSS-VALIDATION)\n\n")
        f.write(f"- **File nhóm:** `{os.path.basename(csv_path)}`\n")
        f.write(f"- **File đối chứng:** `{os.path.basename(json_path)}` (Tổng số control của tool ngoài: {len(ext_data)})\n\n")
        f.write("| Mã CIS | Tên tiêu chí | Công cụ Nhóm 7 | cis_benchmarks_tools | Kết quả đối chiếu |\n")
        f.write("| :---: | :--- | :---: | :---: | :--- |\n")
        for r in rows:
            f.write(f"| **{r['Control_ID']}** | {r['Control_Title']} | {r['Group07_Tool']} | {r['External_Tool']} | {r['Comparison']} |\n")

    print(f"\n[OK] Đã xuất bảng đối chiếu CSV     : {out_csv}")
    print(f"[OK] Đã xuất bảng đối chiếu Markdown: {out_md}")


if __name__ == "__main__":
    main()
