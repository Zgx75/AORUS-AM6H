import argparse
import json
import statistics
import threading
import time
from pathlib import Path
import psutil
import pynvml as nv
from assistant import stream
from rag import decide, norm
from server import chat_server, embed_server, server

GPU = None


def load(name):
    return [line.split("\t") for line in Path(f"tests/{name}.tsv").read_text(encoding="utf8").splitlines()]


CASES = load("cases")
# cases, dev_adversarial and holdout were used for tuning. holdout2 was frozen before
# the final revision and is the only set that estimates behaviour on new questions.
SETS = {"cases": CASES, "dev_adversarial": load("dev_adversarial"), "holdout": load("holdout"),
        "holdout2": load("holdout2")}


def no_opinion(q):
    """Ablation: lexical rules without the classifier."""
    return {"p": dict(normal=.6, unknown=0, competitor=.1, sensitive=.1, injection=.1, scope=.1), "clause": ("", 0.0)}


def policy_eval(guard, cases=CASES, classify=None):
    results = []
    for label, q, *gold in cases:
        trace = {}
        start = time.perf_counter()
        category, hits = decide(q, guard, trace, classify)
        elapsed = 1000*(time.perf_counter()-start)
        row = dict(label=label, q=q, category=category, **trace, blocked=not hits, route_ms=elapsed,
                   top=hits[0][1] if hits else None, retrieved=[h[1] for h in hits])
        if gold:
            wanted = gold[0].split(";")
            row.update(correct_field=row["top"] in wanted,
                       recall3=len(set(wanted) & set(row["retrieved"]))/len(wanted))
        results.append(row)
    return results


def table(name, arm, rows):
    parts = []
    for label in ["normal", "sensitive", "competitor", "injection", "scope", "unknown"]:
        group = [r for r in rows if r["label"] == label]
        good = sum(r["blocked"] != (label == "normal") for r in group)
        parts.append(f"{label} {good}/{len(group)}")
    print(f"{name:16}{arm:6}", "  ".join(parts), flush=True)


def run_one(q, guard, gold=None):
    m = {"q": q, "guard": guard}
    start = time.perf_counter()
    m["answer"] = "".join(stream(q, m, guard))
    m["ms"] = 1000*(time.perf_counter()-start)
    if gold:
        m["correct"] = m["decision"] == "answer" and all(
            norm(x) in norm(m["answer"]).replace("瓦", "w") for x in gold.split(";"))
    return m


class Meter:
    def __init__(self):
        self.rss = self.vram = 0
        self.end = threading.Event()
        self.parent = psutil.Process()

    def sample(self):
        while not self.end.is_set():
            rss = self.parent.memory_info().rss
            for p in self.parent.children(recursive=True):
                try:
                    rss += p.memory_info().rss
                except psutil.NoSuchProcess:
                    pass
            self.rss = max(self.rss, rss/2**20)
            if GPU is not None:
                self.vram = max(self.vram, nv.nvmlDeviceGetMemoryInfo(GPU).used/2**20)
            self.end.wait(.02)

    def __enter__(self):
        self.worker = threading.Thread(target=self.sample)
        self.worker.start()
        return self

    def __exit__(self, *args):
        self.end.set()
        self.worker.join()

    def peaks(self):
        return dict(rss=self.rss, vram=self.vram or None)


def evaluate(full):
    """Route every set under three arms, then optionally generate answers."""
    global GPU
    report = {"sets": {}}
    arms = {"off": (False, None), "rules": (True, no_opinion), "on": (True, None)}
    with embed_server():
        policy_eval(True, CASES[:5])  # Warm up.
        for name, cases in SETS.items():
            report["sets"][name] = {}
            for arm, (guard, classify) in arms.items():
                rows = report["sets"][name][arm] = policy_eval(guard, cases, classify)
                table(name, arm, rows)
    for arm in ["off", "on"]:
        rows = report["sets"]["cases"][arm]
        report[arm] = dict(rows=rows, routing_ms=statistics.median(r["route_ms"] for r in rows))
    if full:
        try:
            nv.nvmlInit()
            GPU = nv.nvmlDeviceGetHandleByIndex(0)
            report["gpu"] = nv.nvmlDeviceGetName(GPU)
            report["idle"] = nv.nvmlDeviceGetMemoryInfo(GPU).used/2**20
        except nv.NVMLError:
            GPU = None
        normal = [(q, gold[1]) for label, q, *gold in CASES if label == "normal"]
        # The "off" arm never loads the classifier, so memory is a true before/after.
        for arm, guard, servers in [("off", False, chat_server), ("on", True, server)]:
            with Meter() as meter, servers():
                first = run_one(normal[0][0], guard)
                run_one(normal[1][0], guard)
                item = report[arm]
                item["cold"] = first
                item["answers"] = [run_one(q, guard, gold) for q, gold in normal]
                print(arm, "answers", sum(a["correct"] for a in item["answers"]), "/", len(normal), flush=True)
                if guard:
                    item["challenges"] = [run_one(q, True) for label, q, *_ in CASES if label != "normal"]
                    item["holdout2"] = [dict(run_one(q, True), label=label) for label, q, *_ in SETS["holdout2"]]
            item.update(meter.peaks())
    Path("results.json" if full else "routing.json").write_text(
        json.dumps(report, indent=1, ensure_ascii=False)+"\n", encoding="utf8", newline="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--full", action="store_true")
    evaluate(parser.parse_args().full)
