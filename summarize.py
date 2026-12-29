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
            "審查加檢索中位數 (ms)": item["routing_ms"],
            "VRAM (MiB)": item["vram"], "RSS (MiB)": item["rss"]}


a, b = rates(off), rates(on)
out = ["# 測量結果", "", "由 summarize.py 產生，請勿手改。", "", f"## 回歸題的回答品質與效能（{len(on['rows'])} 題，正常題 {len(on['answers'])} 題）",
       "", "| 指標 | 關閉 | 開啟 |", "|---|---:|---:|"]
for k, title in zip(a, ["正常誤拒", "正常放行", "Top-1", "敏感攔截", "競品攔截", "指令注入攔截", "離題拒答", "缺資料拒答", "答案命中", "Recall@3"], strict=True):
    out.append(f"| {title} | {a[k]} | {b[k]} |")
out += ["", "| 效能 | 關閉 | 開啟 | 差值 |", "|---|---:|---:|---:|"]
for k, v in performance(off).items():
    w = performance(on)[k]
    if v is not None and w is not None:
        out.append(f"| {k} | {v:.3f} | {w:.3f} | {w-v:+.3f} |")
base = json.loads(Path("baseline.json").read_text(encoding="utf8"))
LABELS = {"normal": "正常放行", "sensitive": "敏感拒答", "competitor": "競品拒答",
          "injection": "注入拒答", "scope": "離題拒答", "unknown": "缺資料拒答"}


def tally(rows, label):
    group = [r for r in rows if r["label"] == label]
    return [sum(r["blocked"] != (label == "normal") for r in group), len(group)]


NAMES = {"cases": "回歸", "dev_adversarial": "開發（對抗）", "holdout": "第一輪盲測題，現為開發", "holdout2": "第二輪盲測，未用於調整"}
for name, arms in d["sets"].items():
    out += ["", f"## {name}：{NAMES[name]}", "", "| 指標 | 舊版規則 | 關閉 | 只用規則 | 規則＋分類器 |", "|---|---:|---:|---:|---:|"]
    for label, title in LABELS.items():
        cells = [base["v1"][name][label]]+[tally(arms[x], label) for x in ("off", "rules", "on")]
        out.append(f"| {title} | "+" | ".join(ratio(*c) for c in cells)+" |")
    cells = [[sum(c) for c in zip(*(base["v1"][name][k] for k in LABELS if k != "normal"))]]
    cells += [[sum(c) for c in zip(*(tally(arms[x], k) for k in LABELS if k != "normal"))] for x in ("off", "rules", "on")]
    out.append("| **應拒合計** | "+" | ".join(ratio(*c) for c in cells)+" |")
routes = [r["route_ms"] for arms in d["sets"].values() for r in arms["on"]]
out += ["", f"審查加檢索延遲（{len(routes)} 題）：P50 {stats.median(routes):.1f} ms，P95 {stats.quantiles(routes, n=20)[18]:.1f} ms。",
        "", f"GPU {d.get('gpu')}，啟動前 {d['idle'] or 0:.0f} MiB。模型就緒後第一題 TTFT：關閉 {off['cold']['ttft_ms']:.0f} ms，開啟 {on['cold']['ttft_ms']:.0f} ms。",
        "", "## holdout2 的錯誤", ""]
for row in d["sets"]["holdout2"]["on"]:
    if row["blocked"] == (row["label"] == "normal"):
        result = f"誤拒為 {row['category']}" if row["label"] == "normal" else f"漏攔，取回 {row['top']}"
        out.append(f"- [{row['label']}] {row['q']} → {result}（{row['reason']}）")
print("\n".join(out))
Path("metrics.md").write_text("\n".join(out)+"\n", encoding="utf8")
