"""Frozen sensitive chief-complaint matching rule."""

from __future__ import annotations

import hashlib
import re


RULE_VERSION = "stage2a-sensitive-v1"
PATTERN_SOURCE = (
    r"\b(?:pulmonary embol|embolism|deep vein thromb|dvt|venous throm|"
    r"blood clot|pe|clot|d-?dimer|cta|ct ?angio|ct ?chest)\b"
)
PATTERN_SHA256 = hashlib.sha256(PATTERN_SOURCE.encode("utf-8")).hexdigest()
SENSITIVE_RE = re.compile(PATTERN_SOURCE, flags=re.IGNORECASE)


def is_sensitive(text: object) -> bool:
    return bool(SENSITIVE_RE.search(str(text))) if text is not None else False
