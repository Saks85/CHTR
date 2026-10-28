"""Frozen Stage 2A v2 sensitive chief-complaint rule."""

from __future__ import annotations

import hashlib
import re


RULE_VERSION = "stage2a-sensitive-v2"
PATTERN_SOURCE = (
    r"\b(?:pulmonary embol\w*|embolism\w*|deep vein thromb\w*|"
    r"venous throm\w*|blood clot\w*|d[- ]?dimer\w*|ct ?angio\w*|"
    r"ct ?chest\w*|pe|cta|dvt|vte|clot)\b"
)
PATTERN_SHA256 = hashlib.sha256(PATTERN_SOURCE.encode("utf-8")).hexdigest()
SENSITIVE_RE = re.compile(PATTERN_SOURCE, flags=re.IGNORECASE)


def is_sensitive(text: object) -> bool:
    return bool(SENSITIVE_RE.search(str(text))) if text is not None else False
