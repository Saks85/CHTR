import sys
from pathlib import Path

import pytest


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from ext_pe_time import parse_ext_pe_datetime  # noqa: E402


@pytest.mark.parametrize(
    ("raw_year", "expected_year"),
    [("00", 2200), ("09", 2209), ("10", 2110), ("19", 2119), ("20", 2120), ("99", 2199)],
)
def test_v3_year_boundaries(raw_year: str, expected_year: int) -> None:
    assert parse_ext_pe_datetime(f"1/2/{raw_year} 3:04").year == expected_year