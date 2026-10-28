"""Frozen Stage 2A v3 sensitive chief-complaint rule."""

from __future__ import annotations

import hashlib
import re


RULE_VERSION = "stage2a-sensitive-v3"
PATTERN_SOURCE = (
    r"\b(?:pulmonary embol\w*|embol\w*|thromb\w*|venous throm\w*|"
    r"clot\w*|d[- ]?dimer\w*|ddimer\w*|ct ?angio\w*|angio\w*|"
    r"ct ?chest\w*|pe|cta|ctpa|dvt|vte|v/?q|wells\w*)\b"
)
PATTERN_SHA256 = hashlib.sha256(PATTERN_SOURCE.encode("utf-8")).hexdigest()
SENSITIVE_RE = re.compile(PATTERN_SOURCE, flags=re.IGNORECASE)


def is_sensitive(text: object) -> bool:
    return bool(SENSITIVE_RE.search(str(text))) if text is not None else False
