"""Single source of truth for MIMIC-IV-Ext-PE de-identified timestamps."""

from datetime import datetime
import re

import pandas as pd


EXT_PE_TIME_PATTERN = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{2}) (\d{1,2}):(\d{1,2})$")


def parse_ext_pe_datetime(value: object) -> datetime:
    match = EXT_PE_TIME_PATTERN.match(str(value).strip())
    if not match:
        raise ValueError(f"Invalid Ext-PE timestamp: {value!r}")
    month, day, year, hour, minute = (int(part) for part in match.groups())
    mapped_year = 2200 + year if year <= 9 else 2100 + year
    return datetime(mapped_year, month, day, hour, minute)


def parse_ext_pe_timestamp(value: object) -> pd.Timestamp:
    return pd.Timestamp(parse_ext_pe_datetime(value))


def raw_ext_pe_year(value: object) -> int:
    match = EXT_PE_TIME_PATTERN.match(str(value).strip())
    if not match:
        raise ValueError(f"Invalid Ext-PE timestamp: {value!r}")
    return int(match.group(3))