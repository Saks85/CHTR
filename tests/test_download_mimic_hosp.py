from __future__ import annotations

from pathlib import Path
import sys
from unittest.mock import Mock, patch

import requests


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from download_mimic_hosp import Progress, download_range  # noqa: E402


def make_response(status_code: int, body: bytes) -> Mock:
    response = Mock()
    response.status_code = status_code
    response.headers = {}
    response.iter_content.return_value = [body]
    return response


def test_download_range_resumes_partial_chunk(tmp_path: Path) -> None:
    chunk_path = tmp_path / "labevents.csv.gz.part.00"
    chunk_path.write_bytes(b"abc")
    response = make_response(206, b"def")
    session = Mock()
    session.get.return_value = response
    progress = Progress(tmp_path)

    with patch("download_mimic_hosp.make_session", return_value=session):
        downloaded = download_range(
            "https://example.test/file",
            100,
            105,
            chunk_path,
            Mock(),
            retries=1,
            timeout=(1, 1),
            backoff=0,
            progress=progress,
        )

    assert downloaded == 6
    assert chunk_path.read_bytes() == b"abcdef"
    assert session.get.call_args.kwargs["headers"] == {"Range": "bytes=103-105"}


def test_download_range_writes_new_chunk(tmp_path: Path) -> None:
    chunk_path = tmp_path / "labevents.csv.gz.part.00"
    response = make_response(206, b"abcdef")
    session = Mock()
    session.get.return_value = response
    progress = Progress(tmp_path)

    with patch("download_mimic_hosp.make_session", return_value=session):
        downloaded = download_range(
            "https://example.test/file",
            100,
            105,
            chunk_path,
            Mock(),
            retries=1,
            timeout=(1, 1),
            backoff=0,
            progress=progress,
        )

    assert downloaded == 6
    assert chunk_path.read_bytes() == b"abcdef"
    assert session.get.call_args.kwargs["headers"] == {"Range": "bytes=100-105"}


def test_download_range_resumes_after_incomplete_response(tmp_path: Path) -> None:
    chunk_path = tmp_path / "labevents.csv.gz.part.00"
    first_response = make_response(206, b"")

    def incomplete_body():
        yield b"abc"
        raise requests.exceptions.ChunkedEncodingError("incomplete response")

    first_response.iter_content.return_value = incomplete_body()
    second_response = make_response(206, b"def")
    session = Mock()
    session.get.side_effect = [first_response, second_response]
    progress = Progress(tmp_path)

    with patch("download_mimic_hosp.make_session", return_value=session):
        downloaded = download_range(
            "https://example.test/file",
            100,
            105,
            chunk_path,
            Mock(),
            retries=2,
            timeout=(1, 1),
            backoff=0,
            progress=progress,
        )

    assert downloaded == 6
    assert chunk_path.read_bytes() == b"abcdef"
    assert [call.kwargs["headers"] for call in session.get.call_args_list] == [
        {"Range": "bytes=100-105"},
        {"Range": "bytes=103-105"},
    ]
