"""Evidence sanitization (design Phase 20). REDACT secrets, HASH people, ALLOW system identifiers."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

POLICY_FILE = Path(__file__).parent / "sanitize_policy.json"


class Policy:
    def __init__(self, raw: dict[str, Any]):
        self.redact_keys = [re.compile(p, re.IGNORECASE) for p in raw["redactKeys"]]
        self.redact_values = [re.compile(p) for p in raw["redactValuePatterns"]]
        self.hash_keys = [re.compile(p, re.IGNORECASE) for p in raw["hashKeys"]]
        self.hash_values = [re.compile(p) for p in raw["hashValuePatterns"]]


def load_policy(path: Path = POLICY_FILE) -> Policy:
    return Policy(json.loads(path.read_text()))


def _hash(value: Any) -> str:
    return "HASH:" + hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()[:12]


def _clean_string(text: str, policy: Policy) -> str:
    for rx in policy.redact_values:
        text = rx.sub(lambda m: (m.group(1) if m.lastindex else "") + "[REDACTED]", text)
    for rx in policy.hash_values:
        text = rx.sub(lambda m: _hash(m.group(0)), text)
    return text


def sanitize(value: Any, policy: Policy | None = None) -> Any:
    policy = policy or load_policy()
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            if any(rx.search(k) for rx in policy.redact_keys):
                out[k] = "[REDACTED]"
            elif any(rx.search(k) for rx in policy.hash_keys) and v not in (None, ""):
                out[k] = v if isinstance(v, str) and v.startswith("HASH:") else _hash(v)
            else:
                out[k] = sanitize(v, policy)
        return out
    if isinstance(value, list):
        return [sanitize(v, policy) for v in value]
    if isinstance(value, str):
        return _clean_string(value, policy)
    return value


def find_unsanitized(value: Any, policy: Policy | None = None, path: str = "$") -> list[str]:
    """Return paths that still hold REDACT/HASH-class content. Used to gate committed fixtures."""
    policy = policy or load_policy()
    hits = []
    if isinstance(value, dict):
        for k, v in value.items():
            child = f"{path}.{k}"
            if any(rx.search(k) for rx in policy.redact_keys) and v != "[REDACTED]":
                hits.append(child)
            elif any(rx.search(k) for rx in policy.hash_keys) and v not in (None, "") \
                    and not (isinstance(v, str) and v.startswith("HASH:")):
                hits.append(child)
            else:
                hits += find_unsanitized(v, policy, child)
    elif isinstance(value, list):
        for i, v in enumerate(value):
            hits += find_unsanitized(v, policy, f"{path}[{i}]")
    elif isinstance(value, str):
        if _clean_string(value, policy) != value:
            hits.append(path)
    return hits
