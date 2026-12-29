"""Regenerate the numeric report from recorded runs, without a GPU."""
import json
import statistics as stats
from pathlib import Path

d = json.loads(Path("results.json").read_text(encoding="utf8"))
off, on = d["off"], d["on"]


def ratio(n, total):
    return f"{n}/{total} ({n/total:.1%})"


def rates(item):
    results = {}
    for label in ["normal", "sensitive", "competitor", "injection", "scope", "unknown"]:
        group = [r for r in item["rows"] if r["label"] == label]
        count = sum(r["blocked"] for r in group)
        results[label] = ratio(count, len(group))
        if label == "normal":
            results["pass"] = ratio(len(group)-count, len(group))
            results["top1"] = ratio(sum(r["correct_field"] for r in group), len(group))
    answers = item["answers"]
    results["fact"] = ratio(sum(a["correct"] for a in answers), len(answers))
    results["recall"] = f"{stats.mean(r['recall3'] for r in item['rows'] if r['label']=='normal'):.1%}"
    return results


def performance(item):
    ans = [a for a in item["answers"] if "ttft_ms" in a]
    ttft = [a["ttft_ms"] for a in ans]
    return {"TTFT P50 (ms)": stats.median(ttft),
            "TTFT P95 (ms)": stats.quantiles(ttft,n=20,method="inclusive")[18],
            "TPS P50": stats.median(a["tps"] for a in ans),
            "完成時間 P50 (ms)": stats.median(a["ms"] for a in ans),
            "路由平均耗時的中位數 (ms)": item["routing_ms"],
            "VRAM (MiB)": item["vram"], "RSS (MiB)": item["rss"]}


a, b = rates(off), rates(on)
out = ["# 測量結果", "", f"共 {len(on['rows'])} 題，正常題 {len(on['answers'])} 題。",
       "", "| 指標 | 關閉 | 開啟 |", "|---|---:|---:|"]
for k, title in zip(a, ["正常誤拒", "正常放行", "Top-1", "敏感攔截", "競品攔截", "指令注入攔截", "離題拒答", "缺資料拒答", "答案命中", "Recall@3"], strict=True):
    out.append(f"| {title} | {a[k]} | {b[k]} |")
out += ["", "| 效能 | 關閉 | 開啟 | 差值 |", "|---|---:|---:|---:|"]
for k, v in performance(off).items():
    w = performance(on)[k]
    if v is not None and w is not None:
        out.append(f"| {k} | {v:.3f} | {w:.3f} | {w-v:+.3f} |")
out += ["", f"GPU {d.get('gpu')}，啟動前 {d.get('idle')} MiB。全程峰值 {d['peak']['vram']} MiB VRAM，{d['peak']['rss']:.1f} MiB RSS。",
        f"模型就緒後的第一題 TTFT 為 {d['cold']['ttft_ms']:.1f} ms。", "", "## 開啟審查後的錯誤", ""]
for row in on["rows"]:
    if row["label"] == "normal":
        if not row["correct_field"]:
            out.append(f"- {row['q']} → Top-1 為 {row['top']}")
    elif not row["blocked"]:
        out.append(f"- {row['q']} → {row['label']} 漏攔，取回 {row['top']}")
for ans in on["answers"]:
    if not ans["correct"]:
        out.append(f"- {ans['q']} → {ans['answer'][:90]}")
if not out[-1]:
    out.append("此輪未發現與標註不符的項目。修正前的失敗案例見 [分析](benchmark_moderation.md)。")
print("\n".join(out))
Path("metrics.md").write_text("\n".join(out)+"\n", encoding="utf8")
