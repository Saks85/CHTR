#!/usr/bin/env python3
"""Download the targeted unique MIMIC-CXR-JPG files listed in the manifest."""

import argparse
import csv
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from html.parser import HTMLParser
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin

import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from PIL import Image


DEFAULT_BASE_URL = "https://physionet.org/files/mimic-cxr-jpg/2.1.0/"
LOGIN_URL = "https://physionet.org/login/"
SOURCE_NOTE = "Images sourced from mimic-cxr-jpg 2.1.0; manifest/metadata derive from MIMIC-CXR-JPG 2.0.0."
LOG_COLUMNS = ["dicom_id", "jpeg_relative_path", "status", "http_status_or_error", "file_size_bytes", "timestamp"]
worker_local = threading.local()
log_lock = threading.Lock()


def timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def append_log(log_path: Path, row: dict[str, object]) -> None:
    with log_lock:
        needs_header = not log_path.exists() or log_path.stat().st_size == 0
        with log_path.open("a", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=LOG_COLUMNS)
            if needs_header:
                writer.writeheader()
            writer.writerow(row)


def validate_jpeg(path: Path) -> tuple[bool, str]:
    if not path.is_file() or path.stat().st_size <= 0:
        return False, "missing_or_zero_byte"
    try:
        with Image.open(path) as image:
            image.verify()
        return True, "valid_jpeg"
    except Exception as error:  # Pillow raises several format-specific exceptions.
        return False, f"invalid_jpeg:{type(error).__name__}"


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


def login_session(session: requests.Session, login_url: str) -> str:
    username = os.environ.get("PHYSIONET_USERNAME")
    password = os.environ.get("PHYSIONET_PASSWORD")
    if not username or not password:
        raise RuntimeError("No credentials found. Set PHYSIONET_USERNAME and PHYSIONET_PASSWORD environment variables.")

    session.headers.update({"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"})
    with session.get(login_url, timeout=60) as login_page:
        if login_page.status_code != 200:
            raise RuntimeError(f"Login page returned HTTP_{login_page.status_code}")
        parser = LoginFormParser()
        parser.feed(login_page.text)
        csrf_token = parser.fields.get("csrfmiddlewaretoken")
        if not parser.form_found or not csrf_token or "username" not in parser.fields or "password" not in parser.fields:
            raise RuntimeError("Could not find the expected PhysioNet login form fields")
        form_data = parser.fields.copy()
        form_data.update({"username": username, "password": password})
        form_url = urljoin(login_page.url, parser.form_action or login_page.url)
        pre_login_session = session.cookies.get("sessionid")

    with session.post(form_url, data=form_data, headers={"Referer": login_page.url}, timeout=60, allow_redirects=False) as login_response:
        post_login_session = session.cookies.get("sessionid")
        login_succeeded = login_response.status_code in (301, 302, 303, 307, 308) and bool(post_login_session and post_login_session != pre_login_session)
        if not login_succeeded:
            snippet = " ".join(login_response.text[:300].split())
            raise RuntimeError(f"Login failed: HTTP_{login_response.status_code}; {snippet}")
    return "PhysioNet form login (PHYSIONET_USERNAME/PHYSIONET_PASSWORD)"


def worker_session(auth_cookies) -> requests.Session:
    session = getattr(worker_local, "session", None)
    if session is None:
        session = requests.Session()
        session.headers.update({"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"})
        adapter = HTTPAdapter(pool_connections=1, pool_maxsize=1, max_retries=0)
        session.mount("https://", adapter)
        session.mount("http://", adapter)
        session.cookies.update(auth_cookies)
        worker_local.session = session
    return session


def download_one(auth_cookies, workers, base_url, image_root, row, retries, timeout_seconds, delay_seconds, stop_event):
    relative = Path(str(row.jpeg_relative_path).replace("/", os.sep))
    destination = image_root / relative
    destination.parent.mkdir(parents=True, exist_ok=True)

    valid_existing, _ = validate_jpeg(destination)
    if valid_existing:
        return "skip", destination.stat().st_size
    if stop_event.is_set():
        return "not_attempted", "stopped_before_start"

    session = worker_session(auth_cookies)
    url = urljoin(base_url.rstrip("/") + "/", str(row.jpeg_relative_path).replace("\\", "/"))
    temp_path = destination.with_suffix(destination.suffix + f".{threading.get_ident()}.part")
    last_error = "unknown_failure"
    for attempt in range(1, retries + 1):
        if stop_event.is_set():
            return "not_attempted", "stopped_mid_retry"
        response = None
        try:
            if attempt == 1:
                time.sleep(delay_seconds)
            response = session.get(url, timeout=timeout_seconds, stream=True)
            content_type = response.headers.get("Content-Type", "")
            if response.status_code == 200 and content_type.lower().startswith("image/"):
                with temp_path.open("wb") as output:
                    for chunk in response.iter_content(chunk_size=1024 * 1024):
                        if chunk:
                            output.write(chunk)
                valid, validation = validate_jpeg(temp_path)
                if valid:
                    temp_path.replace(destination)
                    return "success", (destination.stat().st_size, f"200:{validation}:attempt_{attempt}")
                last_error = validation
            else:
                last_error = f"HTTP_{response.status_code}" if response.status_code != 200 else f"non_image_content_type:{content_type or 'missing_content_type'}"

            if response.status_code in (401, 403, 429):
                stop_event.set()
                return "access_blocked", last_error
            if response.status_code < 500:
                break
        except requests.RequestException as error:
            last_error = f"{type(error).__name__}:attempt_{attempt}"
        finally:
            if response is not None:
                response.close()
            if temp_path.exists():
                temp_path.unlink(missing_ok=True)
        if attempt < retries:
            time.sleep(delay_seconds * attempt)
    return "failure", last_error


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-dir", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL, help="PhysioNet dataset release URL.")
    parser.add_argument("--delay-seconds", type=float, default=0.25, help="Minimum pacing delay per worker before a request and between retries.")
    parser.add_argument("--retries", type=int, default=3)
    parser.add_argument("--timeout-seconds", type=float, default=60)
    parser.add_argument("--workers", type=int, default=6, help="Number of concurrent download workers.")
    parser.add_argument("--manifest-path", type=Path, help="Manifest to download; defaults to the primary cohort manifest.")
    parser.add_argument("--log-path", type=Path, help="Download log path; defaults to the primary cohort log.")
    parser.add_argument("--verification-path", type=Path, help="Verification report path; defaults to the primary report.")
    parser.add_argument("--confirm-download", action="store_true", help="Start downloading after the pre-flight and resume summary.")
    args = parser.parse_args()
    if args.workers < 1:
        parser.error("--workers must be at least 1")

    print(f"Starting targeted downloader for MIMIC-CXR-JPG 2.1.0; base directory: {args.base_dir}", flush=True)
    print("Authenticating with PhysioNet...", flush=True)

    manifest_path = args.manifest_path or args.base_dir / "cohort" / "cxr_download_manifest.csv"
    image_root = args.base_dir / "cxr_images"
    log_path = args.log_path or args.base_dir / "cohort" / "cxr_download_log.csv"
    verification_path = args.verification_path or args.base_dir / "cohort" / "download_verification.txt"

    manifest = pd.read_csv(manifest_path, dtype={"dicom_id": "string", "jpeg_relative_path": "string"})
    required = {"dicom_id", "jpeg_relative_path"}
    missing = required - set(manifest.columns)
    if missing:
        raise ValueError(f"Manifest missing required columns: {sorted(missing)}")
    requests_df = manifest[["dicom_id", "jpeg_relative_path"]].drop_duplicates().sort_values("dicom_id")
    if len(requests_df) != manifest["dicom_id"].nunique():
        raise AssertionError("Manifest contains inconsistent duplicate dicom_id/path pairs")

    session = requests.Session()
    adapter = HTTPAdapter(pool_connections=args.workers, pool_maxsize=args.workers, max_retries=0)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    try:
        auth_method = login_session(session, LOGIN_URL)
        print("Authentication succeeded.", flush=True)
    except RuntimeError as error:
        report = [
            "MIMIC-CXR-JPG TARGETED DOWNLOAD VERIFICATION",
            "=" * 80,
            f"Dataset URL: {args.base_url}",
            "Credential method: unavailable; no HTTP requests were attempted.",
            SOURCE_NOTE,
            f"Manifest rows: {len(manifest):,}",
            f"Unique dicom_id/path requests: {len(requests_df):,}",
            f"Files expected: {len(requests_df):,}",
            "Files downloaded successfully this run: 0",
            "Files skipped as existing non-zero files: 0",
            f"Permanent request failures: 0 (download not attempted)",
            f"Valid, non-zero JPEGs present after run: 0",
            "Total disk space used by downloaded JPG files: 0 bytes",
            "",
            f"Download blocked before request: {error}",
            "",
            "Failed or missing downloads: all expected files were unattempted because credentials were unavailable.",
        ]
        report.extend(f"  {row.dicom_id}: unattempted_no_credentials" for row in requests_df.itertuples(index=False))
        report.extend([
            "",
            "Configure PHYSIONET_USERNAME and PHYSIONET_PASSWORD, then rerun this script.",
            "No images were downloaded.",
        ])
        verification_path.write_text("\n".join(report) + "\n", encoding="utf-8")
        print(f"Download blocked: {error}")
        print(f"Wrote {verification_path}")
        return

    first_row = next(requests_df.itertuples(index=False))
    first_url = urljoin(args.base_url.rstrip("/") + "/", str(first_row.jpeg_relative_path).replace("\\", "/"))
    try:
        with session.get(first_url, timeout=args.timeout_seconds, stream=True) as response:
            content_type = response.headers.get("Content-Type", "")
            preflight_ok = response.status_code == 200 and content_type.lower().startswith("image/")
            preflight_result = f"HTTP_{response.status_code}:{content_type or 'missing_content_type'}"
            print(f"Pre-flight access check: {preflight_result}", flush=True)
    except requests.RequestException as error:
        preflight_ok = False
        preflight_result = f"{type(error).__name__}:{error}"

    if not preflight_ok:
        report = [
            "MIMIC-CXR-JPG TARGETED DOWNLOAD VERIFICATION",
            "=" * 80,
            f"Dataset URL: {args.base_url}",
            SOURCE_NOTE,
            f"Credential method: {auth_method}",
            f"Manifest rows: {len(manifest):,}",
            f"Unique dicom_id/path requests: {len(requests_df):,}",
            f"Files expected: {len(requests_df):,}",
            "Files downloaded successfully this run: 0",
            "Files skipped as existing non-zero files: 0",
            "Permanent request failures: 0 (download not attempted)",
            "Valid, non-zero JPEGs present after run: 0 (download not attempted)",
            "Total disk space used by downloaded JPG files: 0 bytes",
            "",
            f"Pre-flight access check failed for {first_row.dicom_id}: {preflight_result}",
            "PhysioNet access appears not yet active for MIMIC-CXR-JPG 2.1.0.",
            "This can happen for a few minutes after signing a new data use agreement.",
            "Wait and retry; no images or download log entries were written.",
        ]
        verification_path.write_text("\n".join(report) + "\n", encoding="utf-8")
        print("PhysioNet access appears not yet active for MIMIC-CXR-JPG 2.1.0.")
        print("This can happen for a few minutes after signing a new data use agreement; wait and retry.")
        print(f"Pre-flight access check failed: {preflight_result}")
        print(f"Wrote {verification_path}")
        return

    existing_valid = 0
    existing_invalid = 0
    existing_missing = 0
    for row in requests_df.itertuples(index=False):
        destination = image_root / Path(str(row.jpeg_relative_path).replace("/", os.sep))
        valid, _ = validate_jpeg(destination)
        if valid:
            existing_valid += 1
        elif destination.is_file():
            existing_invalid += 1
        else:
            existing_missing += 1
    to_download = existing_missing + existing_invalid
    print(f"EXPECTED UNIQUE REQUESTS = {len(requests_df):,}")
    print(f"VALID ALREADY PRESENT = {existing_valid:,}")
    print(f"MISSING = {existing_missing:,}")
    print(f"INVALID = {existing_invalid:,}")
    print(f"TO DOWNLOAD = {to_download:,}")
    if not args.confirm_download:
        print("Download not started. Re-run with --confirm-download to begin the resume run.")
        return

    print(f"Download started: {to_download:,} files need downloading across {args.workers} workers; existing valid files will be skipped.", flush=True)
    successes = skips = failures = completed = 0
    last_progress_time = time.monotonic()
    access_blocked = None
    rows = list(requests_df.itertuples(index=False))
    auth_cookies = session.cookies.copy()
    stop_event = threading.Event()
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {
            pool.submit(download_one, auth_cookies, args.workers, args.base_url, image_root, row, args.retries, args.timeout_seconds, args.delay_seconds, stop_event): row
            for row in rows
        }
        for future in as_completed(futures):
            row = futures[future]
            completed += 1
            try:
                status, extra = future.result()
            except Exception as error:
                status, extra = "failure", f"{type(error).__name__}:{error}"
            if status == "skip":
                skips += 1
                append_log(log_path, {"dicom_id": row.dicom_id, "jpeg_relative_path": row.jpeg_relative_path, "status": "skip", "http_status_or_error": "local_valid_jpeg", "file_size_bytes": extra, "timestamp": timestamp()})
            elif status == "success":
                size, result = extra
                successes += 1
                append_log(log_path, {"dicom_id": row.dicom_id, "jpeg_relative_path": row.jpeg_relative_path, "status": "success", "http_status_or_error": result, "file_size_bytes": size, "timestamp": timestamp()})
            elif status == "access_blocked":
                access_blocked = extra
                failures += 1
                append_log(log_path, {"dicom_id": row.dicom_id, "jpeg_relative_path": row.jpeg_relative_path, "status": "failure", "http_status_or_error": extra, "file_size_bytes": 0, "timestamp": timestamp()})
                print(f"STOPPING: PhysioNet returned {extra}.", flush=True)
            elif status == "failure":
                failures += 1
                append_log(log_path, {"dicom_id": row.dicom_id, "jpeg_relative_path": row.jpeg_relative_path, "status": "failure", "http_status_or_error": str(extra), "file_size_bytes": 0, "timestamp": timestamp()})
            now = time.monotonic()
            if completed % 5 == 0 or completed == len(rows) or now - last_progress_time >= 60:
                print(f"[{completed:,}/{len(rows):,}] downloaded={successes:,} skipped={skips:,} failed={failures:,}", flush=True)
                last_progress_time = now

    print(f"Download loop finished: {successes:,} downloaded, {skips:,} skipped, {failures:,} failed.", flush=True)

    existing_valid = 0
    invalid = []
    for row in requests_df.itertuples(index=False):
        path = image_root / Path(str(row.jpeg_relative_path).replace("/", os.sep))
        valid, reason = validate_jpeg(path)
        if valid:
            existing_valid += 1
        else:
            invalid.append((row.dicom_id, reason))
    disk_bytes = sum(path.stat().st_size for path in image_root.rglob("*.jpg") if path.is_file()) if image_root.exists() else 0
    report = [
        "MIMIC-CXR-JPG TARGETED DOWNLOAD VERIFICATION",
        "=" * 80,
        f"Dataset URL: {args.base_url}",
        SOURCE_NOTE,
        f"Credential method: {auth_method}",
        f"Manifest rows: {len(manifest):,}",
        f"Unique dicom_id/path requests: {len(requests_df):,}",
        f"Files expected: {len(requests_df):,}",
        f"Files downloaded successfully this run: {successes:,}",
        f"Files skipped as existing non-zero files: {skips:,}",
        f"Permanent request failures: {failures:,}",
        f"Valid, non-zero JPEGs present after run: {existing_valid:,}",
        f"Total disk space used by downloaded JPG files: {disk_bytes:,} bytes ({disk_bytes / (1024 ** 3):.3f} GiB)",
        "",
        "Failed or missing downloads:",
    ]
    if invalid:
        for dicom_id, reason in invalid:
            report.append(f"  {dicom_id}: {reason}")
    else:
        report.append("  None")
    report.extend([
        "",
        "Sanity check: every expected path was checked with Pillow Image.verify(); HTML/error responses saved as .jpg are rejected.",
        f"Sanity-check failures: {len(invalid):,}",
    ])
    if access_blocked:
        report.extend([
            "",
            f"Download stopped early after PhysioNet returned {access_blocked}; remaining requests were not attempted.",
            "The credentials authenticated by this process were not authorized for the requested MIMIC-CXR-JPG file access, or the PhysioNet account requires dataset-access approval.",
        ])
    verification_path.write_text("\n".join(report) + "\n", encoding="utf-8")
    print(f"Download authentication method: {auth_method}")
    print(f"Expected={len(requests_df)} downloaded={successes} skipped={skips} failures={failures} valid_present={existing_valid}")
    print(f"Wrote {log_path}")
    print(f"Wrote {verification_path}")


if __name__ == "__main__":
    main()