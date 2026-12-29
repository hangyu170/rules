#!/usr/bin/env python3
"""Fetch upstream Loyalsoldier/geoip Surge lists and convert them for Quantumult X."""

from __future__ import annotations

import argparse
import sys
import urllib.error
import urllib.request
from pathlib import Path

DEFAULT_BASE_URL = (
    "https://raw.githubusercontent.com/Loyalsoldier/geoip/release/surge"
)
DEFAULT_FILES = ("google.txt", "facebook.txt", "telegram.txt")
DEFAULT_OUTPUT_DIR = Path("quantumultx")
DEFAULT_POLICY = "proxy"
TIMEOUT_SECONDS = 30


def fetch_text(url: str) -> str:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "hangyu170-rules-geoip-sync/1.0"},
    )
    with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as resp:
        return resp.read().decode("utf-8")


def convert_line(raw_line: str, policy: str) -> tuple[str, bool]:
    """Convert one Surge rule line to Quantumult X format.

    Returns (converted_line, is_rule).
    """
    line = raw_line.strip()
    if not line or line.startswith(("#", ";", "//")):
        return line, False

    parts = [part.strip() for part in line.split(",")]
    if parts[0].upper() == "IP-CIDR6":
        parts[0] = "ip6-cidr"

    if len(parts) == 2:
        parts.append(policy)

    return ",".join(parts), True


def convert_content(text: str, policy: str) -> tuple[str, int, int]:
    """Convert full file text.

    Returns (converted_text, rule_count, ip6_count).
    """
    out_lines: list[str] = []
    rule_count = 0
    ip6_count = 0

    for raw_line in text.splitlines():
        converted, is_rule = convert_line(raw_line, policy)
        if is_rule:
            rule_count += 1
            if converted.startswith("ip6-cidr,"):
                ip6_count += 1
        out_lines.append(converted)

    if rule_count == 0:
        raise ValueError("No valid rule lines found in fetched content")

    return "\n".join(out_lines) + "\n", rule_count, ip6_count


def parse_files(raw_files: str) -> list[str]:
    normalized = raw_files.replace("，", ",")
    files = [item.strip() for item in normalized.split(",") if item.strip()]
    if not files:
        raise ValueError("No target filenames specified")
    return files


def sync_files(
    base_url: str,
    files: list[str],
    output_dir: Path,
    policy: str,
    dry_run: bool,
) -> int:
    # Fetch and convert all files first so a partial failure never writes partial updates.
    prepared: list[tuple[Path, str, int, int]] = []
    base = base_url.rstrip("/")

    for filename in files:
        url = f"{base}/{filename}"
        print(f"Fetching {url} ...")
        try:
            raw_text = fetch_text(url)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            print(f"ERROR: failed to fetch {url}: {exc}", file=sys.stderr)
            return 1

        try:
            converted, rule_count, ip6_count = convert_content(raw_text, policy)
        except ValueError as exc:
            print(f"ERROR: invalid content from {url}: {exc}", file=sys.stderr)
            return 1

        target_name = f"{Path(filename).stem}.list"
        prepared.append((output_dir / target_name, converted, rule_count, ip6_count))

    updated_count = 0
    for target_path, new_content, rule_count, ip6_count in prepared:
        old_content = (
            target_path.read_text(encoding="utf-8") if target_path.exists() else None
        )
        if old_content == new_content:
            print(
                f"UNCHANGED: {target_path} ({rule_count} rules, {ip6_count} ip6-cidr)"
            )
            continue

        updated_count += 1
        status = "WOULD UPDATE" if dry_run else "UPDATED"
        print(f"{status}: {target_path} ({rule_count} rules, {ip6_count} ip6-cidr)")
        if not dry_run:
            target_path.parent.mkdir(parents=True, exist_ok=True)
            with target_path.open("w", encoding="utf-8", newline="\n") as fh:
                fh.write(new_content)

    print(f"Done. {updated_count} file(s) {'would be updated' if dry_run else 'updated'}.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Sync Loyalsoldier/geoip Surge lists into Quantumult X format."
    )
    parser.add_argument(
        "--base-url",
        default=DEFAULT_BASE_URL,
        help=f"Upstream Surge directory raw URL (default: {DEFAULT_BASE_URL})",
    )
    parser.add_argument(
        "--files",
        default=",".join(DEFAULT_FILES),
        help=f"Comma-separated filenames to sync (default: {','.join(DEFAULT_FILES)})",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help=f"Output directory (default: {DEFAULT_OUTPUT_DIR})",
    )
    parser.add_argument(
        "--policy",
        default=DEFAULT_POLICY,
        help=f"Policy appended to 2-field rules (default: {DEFAULT_POLICY})",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Fetch and convert without writing output files",
    )
    args = parser.parse_args()

    try:
        files = parse_files(args.files)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    return sync_files(
        base_url=args.base_url,
        files=files,
        output_dir=args.output_dir,
        policy=args.policy,
        dry_run=args.dry_run,
    )


if __name__ == "__main__":
    raise SystemExit(main())
