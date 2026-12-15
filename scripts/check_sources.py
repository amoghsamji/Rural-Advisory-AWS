"""
Check that the official sources behind every scheme rule still say what the rules say.

    python scripts/check_sources.py              # re-download each official page/PDF, save the report
    python scripts/check_sources.py --offline    # only prove the watched phrases are in the saved copies
    python scripts/check_sources.py --archive    # also capture an archive.org snapshot where none is recorded

Exit code 1 when a watched figure is missing from a live official page (the scheme's figures are then
withheld by the app until someone re-verifies the rules and updates the rule file and saved copy).
The app runs the same check on a timer when SOURCE_CHECK_ENABLED=true.
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.sources import checker  # noqa: E402
from app.sources.status import all_statuses  # noqa: E402


def _print_statuses(report):
    print("\nScheme status:")
    for st in all_statuses(report=report):
        line = f"  {st['scheme']:<7} {st['status']:<15} verified {st['last_verified_on']}, review by {st['review_by']}"
        if st["valid_until"]:
            line += f", valid until {st['valid_until']}"
        print(line)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--offline", action="store_true", help="check the saved copies only (no network)")
    parser.add_argument("--archive", action="store_true", help="capture archive.org snapshots that are missing")
    parser.add_argument("--report", help="where to write the report (default: SOURCE_CHECK_REPORT_PATH or the baseline)")
    args = parser.parse_args()

    if args.offline:
        problems = checker.check_saved_copies()
        for sid, missing in problems.items():
            print(f"{sid}: phrases not in the saved copy: {missing}")
        print("Saved copies: OK" if not problems else "Saved copies: PROBLEMS")
        return 1 if problems else 0

    previous = checker.load_report(args.report) if args.report else checker.load_report()
    report = checker.run_check(previous=previous)
    path = checker.save_report(report, args.report)
    print(f"Report written to {path}\n")
    for sid, entry in report["results"].items():
        note = entry.get("error") or (f"missing: {entry['missing_phrases']}" if entry.get("missing_phrases") else "")
        print(f"  {sid:<34} {entry['result']:<27} {note}")
    _print_statuses(report)

    if args.archive:
        manifest = checker.load_manifest()
        for src in manifest["sources"]:
            if src.get("url_type") == "EXACT_DOCUMENT" and not src.get("archive_url"):
                snap = checker.wayback_save(src["source_url"]) or checker.wayback_lookup(src["source_url"])
                src["archive_url"] = snap
                src["archive_checked_on"] = checker.now_iso()[:10]
                print(f"  archived {src['source_id']}: {snap}")
                time.sleep(8)
        with open(checker.MANIFEST_PATH, "w", encoding="utf-8") as f:
            json.dump(manifest, f, ensure_ascii=False, indent=2)
            f.write("\n")

    missing = [sid for sid, e in report["results"].items() if e.get("result") == checker.RESULT_FACTS_MISSING]
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
