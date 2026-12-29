"""Run a real zero-offload fallback without changing system settings."""
import json
import os
import re
from pathlib import Path
import pynvml as nv
import eval_moderation as ev
from server import server


def main():
    os.environ["DEVICE"] = "none"
    try:
        nv.nvmlInit()
        ev.GPU = nv.nvmlDeviceGetHandleByIndex(0)
    except nv.NVMLError:
        ev.GPU = None
    cases = [ev.CASES[i] for i in (0, 1, 2, 4)]
    with ev.Meter() as meter, server():
        rows = [ev.run_one(q, True, expected) for _, q, _, expected in cases]
    log = Path("server.log").read_text(encoding="utf8", errors="replace")
    proof = re.findall(r"offloaded \d+/\d+ layers to GPU|CPU KV buffer size = +[\d.]+ MiB", log)
    if not any(s.startswith("offloaded 0/") for s in proof) or not all(a["correct"] for a in rows):
        raise RuntimeError("CPU fallback not verified. Check server.log")
    result = dict(log=proof, peaks=meter.peaks(), answers=rows)
    Path("cpu.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf8")
    print(proof, meter.peaks(), len(rows), "answers OK")


if __name__ == "__main__":
    main()
