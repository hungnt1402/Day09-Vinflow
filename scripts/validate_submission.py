#!/usr/bin/env python3
"""
Offline submission validator script.
Validates output directory or ZIP against all deterministic rules.
Exits non-zero on any error. Prints errors as JSON Pointer/path.

Usage:
  python scripts/validate_submission.py --output output/
  python scripts/validate_submission.py --output output/ --input input/input.zip

Owner: Nguyễn Xuân Quân (M4) — Package T40
"""
from __future__ import annotations

import argparse
import json
import sys
import zipfile
from pathlib import Path

# Add src to path for standalone execution
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from vinflow.validation.output_verifier import verify_output_directory, verify_case_output


def validate_zip(zip_path: str) -> list[dict]:
    """Validate a ZIP file contains exactly 50 JSON files, no extras."""
    issues = []
    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            names = [n for n in zf.namelist() if not n.endswith("/")]
            expected = {f"EC_{i:03d}.json" for i in range(1, 51)}

            # Normalize: strip any single prefix directory
            basenames = set()
            for n in names:
                base = Path(n).name
                basenames.add(base)

            extra = basenames - expected
            missing = expected - basenames

            if missing:
                issues.append({"path": "/zip", "type": "missing", "files": sorted(missing)})
            if extra:
                issues.append({"path": "/zip", "type": "extra", "files": sorted(extra)})

            # Validate each JSON inside ZIP
            for n in names:
                base = Path(n).name
                if base in expected:
                    try:
                        raw = zf.read(n).decode("utf-8")
                        data = json.loads(raw)
                        report = verify_case_output(data, base)
                        if not report.passed:
                            for iss in report.issues:
                                if iss.severity == "error":
                                    issues.append({
                                        "file": base,
                                        "path": iss.path,
                                        "type": iss.issue_type,
                                        "message": iss.message,
                                    })
                    except (json.JSONDecodeError, UnicodeDecodeError) as e:
                        issues.append({"file": base, "path": "/", "type": "parse_error", "message": str(e)})
    except zipfile.BadZipFile as e:
        issues.append({"path": "/zip", "type": "bad_zip", "message": str(e)})

    return issues


def main():
    parser = argparse.ArgumentParser(description="Validate submission output")
    parser.add_argument("--output", required=True, help="Path to output directory")
    parser.add_argument("--archive", help="Path to ZIP archive to validate")
    parser.add_argument("--input", help="Path to input ZIP (for cross-validation)")
    args = parser.parse_args()

    total_errors = 0

    # Validate output directory
    print(f"=== Validating output directory: {args.output} ===")
    reports = verify_output_directory(args.output)
    for r in reports:
        if not r.passed:
            total_errors += sum(1 for i in r.issues if i.severity == "error")
            for iss in r.issues:
                if iss.severity == "error":
                    print(f"  ERROR [{r.filename}] {iss.path}: {iss.message}")

    passed = sum(1 for r in reports if r.passed and r.case_id != "DIRECTORY")
    total_cases = sum(1 for r in reports if r.case_id != "DIRECTORY")
    print(f"\n  Cases: {passed}/{total_cases} passed")

    # Validate ZIP if provided
    if args.archive:
        print(f"\n=== Validating ZIP: {args.archive} ===")
        zip_issues = validate_zip(args.archive)
        total_errors += len(zip_issues)
        for iss in zip_issues:
            print(f"  ERROR {iss}")

    # Summary
    print(f"\n{'=' * 40}")
    if total_errors == 0:
        print("✅ PASS — All validations passed")
        sys.exit(0)
    else:
        print(f"❌ FAIL — {total_errors} error(s) found")
        sys.exit(1)


if __name__ == "__main__":
    main()
