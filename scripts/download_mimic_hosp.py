#!/usr/bin/env python3
"""Download labevents.csv.gz from PhysioNet with resumable range chunks."""

from __future__ import annotations

import argparse
import concurrent.futures
from html.parser import HTMLParser
import math
import os
from pathlib import Path
import threading
import time
from urllib.parse import urljoin

import requests
from requests.adapters import HTTPAdapter


LABEVENTS_URL = "https://physionet.org/files/mimiciv/3.1/hosp/labevents.csv.gz"
LARGE_FILE = "labevents.csv.gz"
CHUNK_THREADS = 12
DEFAULT_USER_AGENT = "CHTR-MIMIC-downloader/1.0"
LOGIN_URL = "https://physionet.org/login/"
RETRYABLE_STATUS_CODES = {408, 429, 500, 502, 503, 504}


def load_dotenv(path: Path) -> None:
    if not path.is_file():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


class LoginFormParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.form_action = ""
        self.fields: dict[str, str] = {}
        self.in_login_form = False
        self.form_found = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag == "form" and not self.form_found and (attributes.get("method") or "get").lower() == "post":
            self.form_action = attributes.get("action") or ""
            self.in_login_form = True
            self.form_found = True
        elif tag == "input" and self.in_login_form:
            name = attributes.get("name")
            if name:
                self.fields[name] = attributes.get("value") or ""

    def handle_endtag(self, tag: str) -> None:
        if tag == "form" and self.in_login_form:
            self.in_login_form = False


def login_session(username: str, password: str) -> requests.Session:
    session = requests.Session()
    session.headers.update({"User-Agent": "Mozilla/5.0 Chrome/124.0.0.0 Safari/537.36"})
    session.mount("https://", HTTPAdapter(pool_connections=CHUNK_THREADS, pool_maxsize=CHUNK_THREADS, max_retries=0))
    with session.get(LOGIN_URL, timeout=60) as login_page:
        login_page.raise_for_status()
        parser = LoginFormParser()
        parser.feed(login_page.text)
        if not parser.form_found or "csrfmiddlewaretoken" not in parser.fields:
            raise RuntimeError("Could not find the expected PhysioNet login form")
        form_data = parser.fields.copy()
        form_data.update({"username": username, "password": password})
        form_url = urljoin(login_page.url, parser.form_action or login_page.url)
        previous_session_id = session.cookies.get("sessionid")
    with session.post(form_url, data=form_data, headers={"Referer": login_page.url}, timeout=60, allow_redirects=False) as response:
        session_id = session.cookies.get("sessionid")
        if response.status_code not in (301, 302, 303, 307, 308) or not session_id or session_id == previous_session_id:
            raise RuntimeError(f"Login failed: HTTP_{response.status_code}")
    return session


def format_bytes(value: int) -> str:
    size = float(value)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if size < 1024 or unit == "TiB":
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{value} B"


class Progress:
    def __init__(self, output_dir: Path) -> None:
        self.output_dir = output_dir
        self.lock = threading.Lock()
        self.transferred = 0
        self.started = time.monotonic()

    def add(self, amount: int) -> None:
        with self.lock:
            self.transferred += amount

    def snapshot(self) -> tuple[int, int]:
        with self.lock:
            return self.transferred, int(time.monotonic() - self.started)

    def part_bytes(self) -> int:
        return sum(path.stat().st_size for path in self.output_dir.glob("*.part.*") if path.is_file())


def make_session(cookies: requests.cookies.RequestsCookieJar) -> requests.Session:
    session = requests.Session()
    session.headers.update({"User-Agent": DEFAULT_USER_AGENT})
    session.cookies.update(cookies)
    session.mount("https://", HTTPAdapter(pool_connections=1, pool_maxsize=1, max_retries=0))
    return session


def delay_for(response: requests.Response | None, attempt: int, base: float) -> float:
    retry_after = response.headers.get("Retry-After") if response is not None else None
    if retry_after and retry_after.isdigit():
        return min(float(retry_after), 120.0)
    return min(base * (2 ** (attempt - 1)), 120.0)


def download_sequential(
    url: str,
    output_dir: Path,
    cookies: requests.cookies.RequestsCookieJar,
    retries: int,
    timeout: tuple[float, float],
    backoff: float,
    progress: Progress,
) -> tuple[str, int, str]:
    filename = url.rsplit("/", 1)[-1]
    destination = output_dir / filename
    partial = destination.with_name(filename + ".part")
    downloaded = partial.stat().st_size if partial.exists() else 0
    session = make_session(cookies)
    try:
        for attempt in range(1, retries + 1):
            response = None
            try:
                headers = {"Range": f"bytes={downloaded}-"} if downloaded else {}
                response = session.get(url, headers=headers, stream=True, timeout=timeout)
                if response.status_code == 416 and downloaded:
                    partial.replace(destination)
                    return "success", downloaded, filename
                if response.status_code not in (200, 206):
                    raise requests.HTTPError(f"HTTP {response.status_code}", response=response)
                append = downloaded > 0 and response.status_code == 206
                if not append:
                    downloaded = 0
                with partial.open("ab" if append else "wb") as output:
                    for chunk in response.iter_content(chunk_size=2 * 1024 * 1024):
                        if chunk:
                            output.write(chunk)
                            downloaded += len(chunk)
                            progress.add(len(chunk))
                partial.replace(destination)
                return "success", downloaded, filename
            except (requests.RequestException, OSError) as error:
                retryable = response is None or response.status_code in RETRYABLE_STATUS_CODES
                if not retryable or attempt == retries:
                    raise RuntimeError(f"{filename}: {error}") from error
                time.sleep(delay_for(response, attempt, backoff))
            finally:
                if response is not None:
                    response.close()
    finally:
        session.close()
    raise RuntimeError(f"{filename}: exhausted retries")


def get_file_size(url: str, cookies: requests.cookies.RequestsCookieJar) -> int:
    session = make_session(cookies)
    try:
        response = session.head(url, allow_redirects=True, timeout=30)
        response.raise_for_status()
        return int(response.headers.get("Content-Length", "0"))
    finally:
        session.close()


def download_range(
    url: str,
    start: int,
    end: int,
    chunk_path: Path,
    cookies: requests.cookies.RequestsCookieJar,
    retries: int,
    timeout: tuple[float, float],
    backoff: float,
    progress: Progress,
) -> int:
    expected_size = end - start + 1
    for attempt in range(1, retries + 1):
        session = None
        response = None
        try:
            downloaded = chunk_path.stat().st_size if chunk_path.exists() else 0
            if downloaded >= expected_size:
                if downloaded == expected_size:
                    return expected_size
                raise RuntimeError(
                    f"chunk {chunk_path} is larger than expected: "
                    f"{downloaded} > {expected_size} bytes"
                )

            current_start = start + downloaded
            session = make_session(cookies)
            response = session.get(
                url,
                headers={"Range": f"bytes={current_start}-{end}"},
                stream=True,
                timeout=timeout,
            )
            if response.status_code not in (200, 206):
                raise RuntimeError(
                    f"expected HTTP 206 for range {current_start}-{end}, "
                    f"got HTTP {response.status_code}"
                )
            if response.status_code == 200 and downloaded:
                raise RuntimeError(
                    f"server returned HTTP 200 instead of a partial response "
                    f"while resuming bytes {current_start}-{end}"
                )

            append = response.status_code == 206 and downloaded > 0
            position = start + downloaded
            with chunk_path.open("ab" if append else "wb") as output:
                for chunk in response.iter_content(chunk_size=1024 * 1024):
                    if chunk:
                        output.write(chunk)
                        position += len(chunk)
                        progress.add(len(chunk))
            if position != end + 1:
                raise RuntimeError(f"short range response for bytes {start}-{end}: received {position - start}")
            return position - start
        except (requests.RequestException, OSError, RuntimeError) as error:
            retryable = (
                response is None
                or response.status_code in RETRYABLE_STATUS_CODES
                or response.status_code in (200, 206)
            )
            if not retryable:
                raise RuntimeError(f"range {start}-{end}: {error}") from error
            if attempt == retries:
                raise RuntimeError(f"range {start}-{end}: {error}") from error
            time.sleep(delay_for(response, attempt, backoff))
        finally:
            if response is not None:
                response.close()
            if session is not None:
                session.close()
    raise RuntimeError(f"range {start}-{end}: exhausted retries")


def download_large_file(
    url: str,
    output_dir: Path,
    cookies: requests.cookies.RequestsCookieJar,
    retries: int,
    timeout: tuple[float, float],
    backoff: float,
    progress: Progress,
) -> tuple[str, int, str]:
    filename = url.rsplit("/", 1)[-1]
    partial = output_dir / (filename + ".part")
    file_size = get_file_size(url, cookies)
    if file_size <= 0:
        raise RuntimeError(f"Could not determine size for {filename}")
    chunk_size = math.ceil(file_size / CHUNK_THREADS)
    ranges = [
        (start, min(start + chunk_size - 1, file_size - 1))
        for start in range(0, file_size, chunk_size)
    ]
    chunk_jobs = []
    for index, (start, end) in enumerate(ranges):
        chunk_path = output_dir / f"{filename}.part.{index:02d}"
        if chunk_path.is_file() and chunk_path.stat().st_size == end - start + 1:
            progress.add(0)
            continue
        chunk_jobs.append((index, start, end, chunk_path))
    with concurrent.futures.ThreadPoolExecutor(max_workers=CHUNK_THREADS) as executor:
        futures = [
            executor.submit(download_range, url, start, end, chunk_path, cookies, retries, timeout, backoff, progress)
            for _, start, end, chunk_path in chunk_jobs
        ]
        for future in futures:
            future.result()
    with partial.open("wb") as output:
        for index, (start, end) in enumerate(ranges):
            chunk_path = output_dir / f"{filename}.part.{index:02d}"
            if not chunk_path.is_file() or chunk_path.stat().st_size != end - start + 1:
                raise RuntimeError(f"missing or incomplete chunk {index} for {filename}")
            with chunk_path.open("rb") as chunk:
                while data := chunk.read(4 * 1024 * 1024):
                    output.write(data)
    partial.replace(output_dir / filename)
    for index in range(len(ranges)):
        (output_dir / f"{filename}.part.{index:02d}").unlink()
    return "success", file_size, filename


def main() -> None:
    global CHUNK_THREADS
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path("mimic-iv-3.1") / "hosp")
    parser.add_argument("--env-file", type=Path, default=Path(".env"))
    parser.add_argument("--chunk-threads", type=int, default=CHUNK_THREADS, help="Parallel authenticated streams for labevents.")
    parser.add_argument("--retries", type=int, default=6)
    parser.add_argument("--progress-seconds", type=int, default=30)
    parser.add_argument("--connect-timeout", type=float, default=30)
    parser.add_argument("--read-timeout", type=float, default=300)
    parser.add_argument("--backoff-seconds", type=float, default=5)
    args = parser.parse_args()
    if not 1 <= args.chunk_threads <= 16:
        parser.error("--chunk-threads must be between 1 and 16")

    load_dotenv(args.env_file)
    username = os.environ.get("PHYSIONET_USERNAME")
    password = os.environ.get("PHYSIONET_PASSWORD")
    if not username or not password:
        raise SystemExit("Missing PHYSIONET_USERNAME or PHYSIONET_PASSWORD in .env or the environment.")
    args.output_dir.mkdir(parents=True, exist_ok=True)

    print("Authenticating with PhysioNet...", flush=True)
    session = login_session(username, password)
    cookies = session.cookies.copy()
    session.close()
    print("Authentication succeeded.", flush=True)

    progress = Progress(args.output_dir)
    print(f"Starting {LARGE_FILE} with {args.chunk_threads} authenticated range streams.", flush=True)
    try:
        CHUNK_THREADS = args.chunk_threads
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(download_large_file, LABEVENTS_URL, args.output_dir, cookies, args.retries, (args.connect_timeout, args.read_timeout), args.backoff_seconds, progress)
            while not future.done():
                time.sleep(args.progress_seconds)
                transferred, elapsed = progress.snapshot()
                print(
                    f"Progress: transferred this run {format_bytes(transferred)}; "
                    f"chunk files on disk {format_bytes(progress.part_bytes())}; "
                    f"current rate {format_bytes(int(transferred / max(elapsed, 1)))}/s.",
                    flush=True,
                )
            result = future.result()
        transferred, elapsed = progress.snapshot()
        print(f"Finished {result[2]} ({format_bytes(result[1])}); transferred {format_bytes(transferred)} in {elapsed}s.", flush=True)
    except Exception as error:
        transferred, elapsed = progress.snapshot()
        print(f"FAILED {LARGE_FILE}: {error}; transferred {format_bytes(transferred)} in {elapsed}s.", flush=True)
        raise SystemExit(1) from error


if __name__ == "__main__":
    main()
