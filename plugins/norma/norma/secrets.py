"""SecretGuard: decides whether a piece of text may be persisted.

Layers: known values from the project's .env files and secret-named
environment variables, provider token formats, credential assignments and flags, and
high-entropy strings. Findings name the rule that tripped, never the matched value.
"""
from __future__ import annotations

import math
import os
import re
from pathlib import Path
from typing import Dict, Iterable, List, Mapping, Optional

SECRET_NAME = re.compile(
    r"(?i)(api[_-]?key|secret|token|passw(or)?d|passwd|pwd|credential|auth|private[_-]?key|access[_-]?key|session[_-]?key|cookie|dsn)"
)

TOKEN_PATTERNS = [
    ("anthropic/openai key", re.compile(r"sk-(?:ant-)?[A-Za-z0-9_-]{20,}")),
    ("github token", re.compile(r"\b(?:ghp|gho|ghs|ghu|ghr)_[A-Za-z0-9]{30,}")),
    ("github token", re.compile(r"github_pat_[A-Za-z0-9_]{30,}")),
    ("npm token", re.compile(r"\bnpm_[A-Za-z0-9]{30,}")),
    ("aws key id", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("slack token", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}")),
    ("slack webhook", re.compile(r"hooks\.slack\.com/services/[A-Za-z0-9/]+")),
    ("google api key", re.compile(r"\bAIza[0-9A-Za-z_-]{30,}")),
    ("stripe key", re.compile(r"\b(?:sk|rk|pk)_(?:live|test)_[A-Za-z0-9]{16,}")),
    ("private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}")),
    ("credentials in url", re.compile(r"[a-z][a-z0-9+.-]*://[^/\s:@]+:[^/\s@]+@")),
    ("bearer token", re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{16,}")),
    ("basic auth", re.compile(r"(?i)\bbasic\s+[A-Za-z0-9+/=]{16,}")),
]

# NAME=value, NAME: value, "name": "value" where NAME looks like a credential.
ASSIGNMENT = re.compile(
    r"""(?ix)
    (?P<name>[A-Z0-9_.-]*(?:api[_-]?key|secret|token|passw(?:or)?d|passwd|pwd|credential|private[_-]?key|access[_-]?key|auth[_-]?key)[A-Z0-9_.-]*)
    ["']?\s*[:=]\s*["']?
    (?P<value>[^\s"',;]+)
    """
)
# --password x, --token=x, -p is too ambiguous to include.
FLAG = re.compile(
    r"(?i)--(?:[a-z-]*)(?:password|passwd|token|secret|api-key|apikey|auth)(?:[a-z-]*)(?:=|\s+)(?P<value>[^\s\"']+)"
)
CANDIDATE = re.compile(r"[A-Za-z0-9+/_=.-]{24,}")
HEX = re.compile(r"\b[0-9a-fA-F]{32,}\b")

ENV_FILE = re.compile(r"^\.env(\..+)?$")
ENV_EXAMPLE = re.compile(r"\.(example|sample|template|dist|defaults?)$")
ENV_LINE = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_.-]*)\s*[=:]\s*(.*?)\s*$")
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build", ".next", "target", ".norma"}
MIN_KNOWN_LEN = 6


def is_placeholder(value: str) -> bool:
    v = value.strip().strip("\"'`")
    if not v:
        return True
    if v[0] in "$<{[%" or v.startswith("process.env") or v.startswith("os.environ"):
        return True
    if len(set(v.lower())) <= 2:  # xxxxxx, ******, ......
        return True
    if v.lower() in {"null", "none", "true", "false", "changeme", "redacted", "placeholder", "example", "your-key", "dummy"}:
        return True
    return False


def shannon(s: str) -> float:
    counts: Dict[str, int] = {}
    for ch in s:
        counts[ch] = counts.get(ch, 0) + 1
    n = len(s)
    return -sum(c / n * math.log2(c / n) for c in counts.values())


def looks_random(token: str) -> bool:
    t = token.strip("=.-_/")
    if len(t) < 24:
        return False
    if "/" in t or t.count(".") >= 2 or t.count("-") >= 3:  # paths, dotted names, kebab words: judge long parts alone
        return any(_random_chars(p) for p in re.split(r"[/.\-]", t) if len(p) >= 20)
    return _random_chars(t)


def _random_chars(t: str) -> bool:
    classes = sum(bool(re.search(p, t)) for p in (r"[a-z]", r"[A-Z]", r"[0-9]"))
    if classes < 3:
        return False
    digits = sum(ch.isdigit() for ch in t)
    return shannon(t) >= 3.8 and digits >= 3


def _read_env_values(path: Path) -> Iterable[str]:
    try:
        text = path.read_text(errors="ignore")
    except OSError:
        return []
    out = []
    for line in text.splitlines():
        if line.lstrip().startswith("#"):
            continue
        m = ENV_LINE.match(line)
        if not m:
            continue
        value = m.group(2).split(" #")[0].strip().strip("\"'")
        if len(value) >= MIN_KNOWN_LEN and not is_placeholder(value):
            out.append(value)
    return out


class SecretGuard:
    """Answers one question: may this text be persisted? `findings(text)` lists rule names that tripped."""

    def __init__(self, project_root: Path, environ: Optional[Mapping[str, str]] = None, max_depth: int = 3):
        self.root = Path(project_root)
        self.environ = os.environ if environ is None else environ
        self.max_depth = max_depth
        self._known: Optional[List[str]] = None

    def known_values(self) -> List[str]:
        if self._known is None:
            values = set()
            for path in self._env_files():
                values.update(_read_env_values(path))
            for name, value in self.environ.items():
                if SECRET_NAME.search(name) and len(value) >= MIN_KNOWN_LEN and not is_placeholder(value):
                    values.add(value)
            self._known = sorted(values, key=len, reverse=True)
        return self._known

    def _env_files(self) -> Iterable[Path]:
        root_depth = len(self.root.parts)
        for dirpath, dirnames, filenames in os.walk(self.root):
            depth = len(Path(dirpath).parts) - root_depth
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and depth < self.max_depth]
            for f in filenames:
                if ENV_FILE.match(f) and not ENV_EXAMPLE.search(f):
                    yield Path(dirpath) / f

    def findings(self, text: str) -> List[str]:
        if not text:
            return []
        found: List[str] = []
        for value in self.known_values():
            if value in text:
                found.append("known secret value (from .env or environment)")
                break
        for name, pattern in TOKEN_PATTERNS:
            if pattern.search(text):
                found.append(name)
        for m in ASSIGNMENT.finditer(text):
            if not is_placeholder(m.group("value")) and len(m.group("value")) >= 4:
                found.append("credential assignment")
                break
        for m in FLAG.finditer(text):
            if not is_placeholder(m.group("value")):
                found.append("credential flag")
                break
        if HEX.search(text):
            found.append("long hex string")
        for m in CANDIDATE.finditer(text):
            if looks_random(m.group(0)):
                found.append("high-entropy string")
                break
        return found

    def is_safe(self, text: str) -> bool:
        return not self.findings(text)
