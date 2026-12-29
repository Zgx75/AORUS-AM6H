"""Replace the embedding classifier so unit tests run without a model."""
from unittest.mock import patch


def verdict(label="normal", confidence=.9, clause=("", 0.0)):
    names = ["normal", "unknown", "competitor", "sensitive", "injection", "scope"]
    rest = (1-confidence)/(len(names)-1)
    return {"p": {n: confidence if n == label else rest for n in names}, "clause": clause}


# No opinion either way: product probability stays below the release threshold.
NEUTRAL = {"p": dict(normal=.5, unknown=.1, competitor=.1, sensitive=.1, injection=.1, scope=.1), "clause": ("", 0.0)}


def offline(cls):
    return patch("semantic.classify", lambda q: NEUTRAL)(cls)
