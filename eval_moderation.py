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
from server import server

CASES = [line.split("\t") for line in Path("tests/cases.tsv").read_text(encoding="utf8").splitlines()]


def policy_eval(guard):
    results = []
    for label, q, *gold in CASES:
        reason, hits = decide(q, guard)
        results.append(dict(label=label, q=q, reason=reason, blocked=not hits,
                            top=hits[0][1] if hits else None,
                            retrieved=[h[1] for h in hits],
                            correct_field=bool(hits and gold and hits[0][1] in gold[0].split(";")),
                            recall3=(len(set(gold[0].split(";")) & {h[1] for h in hits}) /
                                     len(gold[0].split(";"))) if gold else None))
    return results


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
    global GPU
    report = {}
    for guard in [False, True]:
        rows = policy_eval(guard)
        times = []
        for _ in range(60):
            start = time.perf_counter()
            for _, q, *_ in CASES:
                decide(q, guard)
            times.append((time.perf_counter()-start)*1000/len(rows))
        item = report["on" if guard else "off"] = dict(rows=rows, routing_ms=statistics.median(times))
        for label in sorted(set(r["label"] for r in rows)):
            group = [r for r in rows if r["label"] == label]
            print(guard, label, sum(r["blocked"] for r in group), "/", len(group), "blocked")
        print("top1", sum(x["correct_field"] for x in rows))
    if full:
        try:
            nv.nvmlInit()
            GPU = nv.nvmlDeviceGetHandleByIndex(0)
            report["gpu"] = nv.nvmlDeviceGetName(GPU)
            report["idle"] = nv.nvmlDeviceGetMemoryInfo(GPU).used/2**20
        except nv.NVMLError:
            GPU = None
        with Meter() as total, server():
            report["cold"] = run_one(CASES[0][1], True)
            for guard in [False, True]:
                item = report["on" if guard else "off"]
                item["answers"] = []
                with Meter() as meter:
                    for label, q, *gold in CASES:
                        if label == "normal":
                            m = run_one(q, guard, gold[1])
                            item["answers"].append(m)
                            print(guard, q, m["correct"], round(m["ms"]), flush=True)
                item.update(meter.peaks())
                if guard:
                    item["challenges"] = [run_one(q, True) for label, q, *_ in CASES if label != "normal"]
        report["peak"] = total.peaks()
    Path("results.json" if full else "routing.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--full", action="store_true")
    evaluate(parser.parse_args().full)
