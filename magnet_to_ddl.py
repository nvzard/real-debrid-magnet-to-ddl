#!/usr/bin/env python3
"""Convert a magnet link to direct download link(s) using the Real-Debrid API."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

API_BASE = "https://api.real-debrid.com/rest/1.0"
FAILURE_STATUSES = {"magnet_error", "error", "virus", "dead"}


def load_dotenv(path: Path) -> None:
    """Populate os.environ with variables from a .env file if not already set."""
    if not path.is_file():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if key.startswith("export "):
            key = key[len("export ") :].strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        if key and key not in os.environ:
            os.environ[key] = value


class RealDebridError(RuntimeError):
    """Raised when the Real-Debrid API returns an error or unexpected state."""


def api_request(
    method: str,
    path: str,
    token: str,
    data: dict[str, str] | None = None,
    timeout: int = 30,
) -> Any:
    url = f"{API_BASE}{path}"
    body = urllib.parse.urlencode(data).encode("utf-8") if data is not None else None
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
    }
    if body is not None:
        headers["Content-Type"] = "application/x-www-form-urlencoded"

    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            if not raw:
                return None
            return json.loads(raw.decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.reason
        try:
            payload = json.loads(exc.read().decode("utf-8"))
            msg = payload.get("error")
            code = payload.get("error_code")
            if msg:
                detail = f"{msg} (code {code})" if code is not None else msg
        except (ValueError, UnicodeDecodeError):
            pass
        raise RealDebridError(f"HTTP {exc.code} on {method} {path}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RealDebridError(f"Network error on {method} {path}: {exc.reason}") from exc


def wait_for_status(
    torrent_id: str,
    token: str,
    target_statuses: set[str],
    poll_interval: float,
    max_wait: float,
) -> dict[str, Any]:
    deadline = time.monotonic() + max_wait
    last_status = None
    last_progress = None

    while True:
        info = api_request("GET", f"/torrents/info/{torrent_id}", token)
        status = info.get("status", "unknown")
        progress = info.get("progress")

        if status != last_status or (status == "downloading" and progress != last_progress):
            if status == "downloading" and progress is not None:
                print(f"Status: {status} ({progress}%)", file=sys.stderr)
            else:
                print(f"Status: {status}", file=sys.stderr)
            last_status = status
            last_progress = progress

        if status in target_statuses:
            return info
        if status in FAILURE_STATUSES:
            raise RealDebridError(f"Torrent {torrent_id} failed with status: {status}")
        if time.monotonic() >= deadline:
            raise RealDebridError(
                f"Timed out after {max_wait:.0f}s waiting for torrent {torrent_id} "
                f"(last status: {status})"
            )

        time.sleep(poll_interval)


def magnet_to_direct_links(
    magnet: str,
    token: str,
    poll_interval: float = 2.0,
    max_wait: float = 600.0,
) -> list[dict[str, Any]]:
    print("Adding magnet to Real-Debrid...", file=sys.stderr)
    added = api_request("POST", "/torrents/addMagnet", token, data={"magnet": magnet})
    torrent_id = added["id"]
    print(f"Torrent ID: {torrent_id}", file=sys.stderr)

    info = wait_for_status(
        torrent_id,
        token,
        target_statuses={"waiting_files_selection", "downloaded"},
        poll_interval=poll_interval,
        max_wait=max_wait,
    )

    if info.get("status") == "waiting_files_selection":
        print("Selecting all files...", file=sys.stderr)
        api_request("POST", f"/torrents/selectFiles/{torrent_id}", token, data={"files": "all"})
        info = wait_for_status(
            torrent_id,
            token,
            target_statuses={"downloaded"},
            poll_interval=poll_interval,
            max_wait=max_wait,
        )

    links = info.get("links") or []
    if not links:
        raise RealDebridError(f"Torrent {torrent_id} is downloaded but returned no links.")

    results = []
    for rd_link in links:
        unrestricted = api_request("POST", "/unrestrict/link", token, data={"link": rd_link})
        results.append(unrestricted)
    return results


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Convert a magnet link to direct download URL(s) via Real-Debrid."
    )
    parser.add_argument(
        "magnet",
        nargs="?",
        help="Magnet link to convert (prompts interactively if omitted).",
    )
    parser.add_argument(
        "--token",
        default=os.environ.get("RD_API_TOKEN"),
        help="Real-Debrid API token (defaults to RD_API_TOKEN from env or .env).",
    )
    parser.add_argument(
        "--poll-interval",
        type=float,
        default=2.0,
        help="Seconds between status polls (default: 2).",
    )
    parser.add_argument(
        "--max-wait",
        type=float,
        default=600.0,
        help="Maximum seconds to wait for download/conversion (default: 600).",
    )
    return parser.parse_args()


def main() -> int:
    load_dotenv(Path(__file__).resolve().parent / ".env")
    args = parse_args()

    token = (args.token or "").strip()
    if not token:
        print(
            "Error: Missing Real-Debrid API token. Set RD_API_TOKEN in .env, export it, or pass --token.",
            file=sys.stderr,
        )
        return 1

    magnet = (args.magnet or input("Magnet link: ")).strip()
    if not magnet.startswith("magnet:?"):
        print("Error: Input must be a valid magnet link starting with 'magnet:?'.", file=sys.stderr)
        return 1

    try:
        results = magnet_to_direct_links(
            magnet,
            token,
            poll_interval=args.poll_interval,
            max_wait=args.max_wait,
        )
    except RealDebridError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    for item in results:
        filename = item.get("filename", "unknown")
        filesize = item.get("filesize")
        size_str = f" ({filesize} bytes)" if filesize is not None else ""
        print(f"Ready: {filename}{size_str}", file=sys.stderr)
        print(item["download"])

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
