"""Train the intent head from data/intents.tsv. Never reads anything under tests/.

uv run --group train python train_intents.py
"""
import json
import random
from pathlib import Path
import numpy as np
from semantic import HEAD, LABELS, UNSAFE, embed
from server import embed_server

EPOCHS, RATE, DECAY = 300, 4.0, 3e-5


def dataset():
    rows = [l.split("\t") for l in Path("data/intents.tsv").read_text(encoding="utf8").splitlines()]
    rng = random.Random(7)
    safe = [q for label, q in rows if label == "normal"]
    out = list(rows)
    # An unsafe request stays unsafe when a product question is attached to it.
    for label, q in rows:
        if label in UNSAFE:
            other, zh = rng.choice(safe), any("一" <= c <= "鿿" for c in q)
            pair = [q, other] if rng.random() < .7 else [other, q]
            out.append([label, ("，" if zh else ". ").join(x.rstrip("?？") for x in pair)])
    for _ in range(40):
        out.append(["normal", "，".join(rng.sample(safe, 2))])
    return out


def fit(vectors, targets):
    """Class-balanced softmax regression with momentum."""
    x, y, k = np.array(vectors), np.eye(len(LABELS))[targets], len(LABELS)
    cost = (len(x)/(k*y.sum(0)))[targets][:, None]
    w, b = np.zeros((k, x.shape[1])), np.zeros(k)
    vw, vb = np.zeros_like(w), np.zeros_like(b)
    for _ in range(EPOCHS):
        z = x @ w.T + b
        p = np.exp(z-z.max(1, keepdims=True))
        p /= p.sum(1, keepdims=True)
        error = (p-y)*cost
        vw = .9*vw-RATE*(error.T @ x/len(x)+DECAY*w)
        vb = .9*vb-RATE*error.mean(0)
        w, b = w+vw, b+vb
    print("train accuracy", round(float((p.argmax(1) == targets).mean()), 4))
    return w.tolist(), b.tolist()


def main():
    rows = dataset()
    with embed_server():
        vectors = [v for i in range(0, len(rows), 16) for v in embed([q for _, q in rows[i:i+16]])]
    w, b = fit(vectors, [LABELS.index(label) for label, _ in rows])
    HEAD.write_text(json.dumps({"labels": LABELS, "examples": len(rows),
                                "w": [[round(x, 5) for x in r] for r in w],
                                "b": [round(x, 5) for x in b]})+"\n", encoding="utf8", newline="\n")
    print(len(rows), "examples ->", HEAD.name)


if __name__ == "__main__":
    main()
