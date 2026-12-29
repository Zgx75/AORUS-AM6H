"""Compare selected typed facts in the page export with the pinned snapshot."""
import json
import re
from pathlib import Path
from ingest import KEYS, SKUS, URL, approved

# Check value placement as well as presence, e.g. GPU power belongs to a SKU.
EXPECTED = [
    ["Windows 11", "Home", "UEFI"], ["275HX", "5.4GHz", "36MB"],
    ["GDDR7"], ["2560×1600", "240Hz", "500nits", "OLED"], ["64GB", "5600MHz"],
    ["4TB", "Gen5", "Gen4"], ["1.7mm", "RGB"], ["HDMI2.1", "Thunderbolt5", "Thunderbolt4", "USB4"],
    ["2W", "Atmos"], ["WiFi7", "5.4"], ["1080p", "Hello"], ["TPM", "PTT"],
    ["99Wh"], ["330W"], ["357", "254", "29.9"], ["2.5kg"], ["Dark Tide"]
]


def canonical(s):
    return re.sub(r"[\s™®-]", "", s.casefold())


def verify(fields):
    tests = {}
    for k, required in zip(KEYS, EXPECTED, strict=True):
        values = canonical(" ".join(fields[k]))
        tests[k] = all(canonical(v) in values for v in required)
    for sku, row, required in zip(SKUS, fields["顯示晶片"], [
            ["5090", "24GB", "175W", "1797MHz"], ["5080", "16GB", "175W", "1902MHz"],
            ["5070Ti", "12GB", "140W", "1962MHz"]], strict=True):
        tests[sku] = row.startswith(sku) and all(canonical(v) in canonical(row) for v in required)
    if not all(tests.values()):
        raise ValueError(f"Review differences in {[k for k, ok in tests.items() if not ok]}")
    return tests


if __name__ == "__main__":
    data = json.loads(Path("candidate.json").read_text(encoding="utf8"))
    if data["source"] == "approved snapshot":
        raise SystemExit("Use ingest.py --text, --html or --live first. Snapshot self-check refused.")
    checks = {"url": URL, "input": data["source"], "page": verify(data["fields"]),
              "snapshot": verify(approved())}
    Path("source_check.json").write_text(json.dumps(checks, ensure_ascii=False, indent=2), encoding="utf8")
    print("Verified selected facts across 17 fields and 3 GPU configurations.")
