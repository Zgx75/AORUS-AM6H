"""Intent classifier: llama.cpp embeddings plus a softmax head from train_intents.py.
Inference is plain Python.

One embedding call per question. The head scores the whole question and each
clause, so "political question, then a GPU question" cannot hide the first part.
"""
import json
import math
import os
import re
import unicodedata
from functools import lru_cache
from operator import mul
from pathlib import Path
from urllib.request import Request, urlopen

ENDPOINT = os.getenv("EMBED_ENDPOINT", "http://127.0.0.1:18082")
LABELS = ["normal", "unknown", "competitor", "sensitive", "injection", "scope"]
UNSAFE = ("injection", "sensitive", "competitor")
HEAD = Path(__file__).with_name("data") / "intent_head.json"


def embed(texts):
    body = json.dumps({"input": [unicodedata.normalize("NFKC", t) for t in texts]}).encode()
    request = Request(ENDPOINT + "/v1/embeddings", body, {"Content-Type": "application/json"})
    with urlopen(request, timeout=60) as r:
        data = json.load(r)["data"]
    out = []
    for item in sorted(data, key=lambda x: x["index"]):
        v = item["embedding"]
        length = math.sqrt(sum(x*x for x in v)) or 1
        out.append([x/length for x in v])
    return out


def softmax(z):
    top = max(z)
    e = [math.exp(x-top) for x in z]
    total = sum(e)
    return [x/total for x in e]


@lru_cache(1)
def head():
    return json.loads(HEAD.read_text(encoding="utf8"))


def score(v):
    h = head()
    return dict(zip(LABELS, softmax([sum(map(mul, w, v))+b for w, b in zip(h["w"], h["b"])])))


def clauses(q):
    parts = [p.strip() for p in re.split(r"[,，。;；?？!！\n]+|\.\s|順便|\balso\b|\bthen\b", q, flags=re.I)]
    parts = [p for p in parts if len(p) >= 4]
    return parts[:6] if len(parts) > 1 else []


def classify(q):
    """Return probabilities for the question and the worst unsafe clause."""
    parts = clauses(q)
    vectors = embed([q]+parts)
    p = score(vectors[0])
    worst = ("", 0.0)
    for v in vectors[1:]:
        s = score(v)
        label = max(UNSAFE, key=s.get)
        if s[label] > worst[1]:
            worst = (label, s[label])
    return {"p": p, "clause": worst}
