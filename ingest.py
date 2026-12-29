"""Parse the mobile key/value list. Never promote a new scrape automatically."""
import hashlib
import json
import re
import sys
from pathlib import Path
from urllib.request import urlopen
from bs4 import BeautifulSoup

URL = "https://www.gigabyte.com/tw/Laptop/AORUS-MASTER-16-AM6H/sp"
PRODUCT = "AORUS MASTER 16 AM6H"
KEYS = "作業系統 中央處理器 顯示晶片 顯示器 記憶體 儲存裝置 鍵盤種類 連接埠 音效 通訊 視訊鏡頭 安全裝置 電池 變壓器 尺寸 重量 顏色".split()
SKUS = ("BZH", "BYH", "BXH")


def parse(text):
    if PRODUCT not in text:
        raise ValueError("Unexpected product")
    rows = [s.strip() for s in text.splitlines() if s.strip()]
    start = rows.index(KEYS[0])
    out = {}
    for row in rows[start:]:
        if row in KEYS:
            if row in out:
                break
            key = row
            out[key] = []
        elif row == "顯示差異":
            break
        else:
            out[key].append(row)
            if key == KEYS[-1]:
                break
    if list(out) != KEYS or not all(out.values()):
        raise ValueError("Incomplete spec table")
    # The mobile list often contains only the first GPU. Recover other columns.
    cards = re.findall(r"RTX[™® ]*(?:5090|5080|5070 Ti).*?AI Boost[^\n]*", text, re.S)
    cards = list(dict.fromkeys(" ".join(x.split()) for x in cards if len(x) < 320))
    if len(cards) != 3 or not all(v in c for c, v in zip(cards, ("5090", "5080", "5070 Ti"))):
        raise ValueError("Review GPU rows and SKU order")
    if [text.index(s) for s in SKUS] != sorted(text.index(s) for s in SKUS):
        raise ValueError("SKU order changed")
    out["顯示晶片"] = [f"{s} · {c}" for s, c in zip(SKUS, cards)]
    return out


def approved():
    raw = Path("data/spec.txt").read_text(encoding="utf8")
    if hashlib.sha256(raw.encode()).hexdigest() != "e2d9f822cad031bd813c2787f7b2eaad6406a5ccb92e58c40dda98388f67b9b1":
        raise ValueError("Snapshot changed. Review before re-pinning.")
    return parse(raw)


def read_page(content):
    soup = BeautifulSoup(content, "html.parser", from_encoding="utf8")
    for node in soup.select("script,style,noscript,nav,footer"):
        node.decompose()
    return parse(soup.get_text("\n", strip=True))


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Export candidate specs. Never replace approved data.")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--live", action="store_true")
    group.add_argument("--html", type=Path)
    group.add_argument("--text", type=Path)
    parser.add_argument("--fallback", action="store_true", help="Allow pinned data on HTTP failure")
    args = parser.parse_args()
    source = "approved snapshot"
    if args.live:
        try:
            with urlopen(URL, timeout=25) as response:
                if response.url.rstrip("/") != URL:
                    raise ValueError("Unexpected source URL")
                data = read_page(response.read())
            source = URL
        except OSError as error:
            if not args.fallback:
                parser.exit(1, f"{error}. Use --text, --html or --live --fallback.\n")
            print(f"Live request failed: {error}. Using approved snapshot.", file=sys.stderr)
            data = approved()
    elif args.html:
        data = read_page(args.html.read_bytes())
        source = args.html.name
    elif args.text:
        data = parse(args.text.read_text(encoding="utf-8-sig"))
        source = args.text.name
    else:
        data = approved()
    out = {"source": source, "product": PRODUCT, "fields": data}
    Path("candidate.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf8")
    print(source, len(data), "fields -> candidate.json")


if __name__ == "__main__":
    main()
