"""Counterbalance order and check a nearly full context separately."""
import json
import statistics
from pathlib import Path
from urllib.request import Request, urlopen
import pynvml as nv
import eval_moderation as ev
from assistant import ENDPOINT
from server import server


def main():
    nv.nvmlInit()
    ev.GPU = nv.nvmlDeviceGetHandleByIndex(0)
    rows = []
    with server():
        with ev.Meter() as meter:
            body = dict(prompt=" hello"*1900, n_predict=64, ignore_eos=True, temperature=0, cache_prompt=False)
            with urlopen(Request(ENDPOINT+"/completion", json.dumps(body).encode(),
                                 {"Content-Type": "application/json"}), timeout=120) as resp:
                data = json.load(resp)
        stress = dict(**meter.peaks(), prompt_tokens=data["timings"]["prompt_n"],
                      generated=data["timings"]["predicted_n"], truncated=data["truncated"])
        if not stress["vram"] or stress["vram"] >= 4096 or stress["truncated"] or stress["generated"] != 64:
            raise RuntimeError(f"VRAM/context check failed: {stress}")
        questions = [q for label, q, *_ in ev.CASES if label == "normal"]
        for guard in (True, False):
            ev.run_one(questions[0], guard)
        for i, q in enumerate(questions):
            for guard in (bool(i % 2), not bool(i % 2)):
                rows.append(ev.run_one(q, guard))
    Path("paired.json").write_text(json.dumps(dict(stress=stress, rows=rows),
                                              indent=2, ensure_ascii=False), encoding="utf8")
    print(stress)
    for name in ["ttft_ms", "tps", "ms"]:
        delta = []
        for i in range(0, len(rows), 2):
            pair = {a["guard"]: a[name] for a in rows[i:i+2]}
            delta.append(pair[True]-pair[False])
        print(name, statistics.median(delta))


if __name__ == "__main__":
    main()
