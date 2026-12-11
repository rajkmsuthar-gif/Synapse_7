import argparse
import sys
from pathlib import Path

# I run this straight from project archives; leave their files alone.
sys.dont_write_bytecode = True

from checks import review
from intelligence import analyze
from inventory import collect
from render import report_text


def make_parser():
    parser = argparse.ArgumentParser(
        description="Look over a project folder before you open it.",
        epilog="Example: python repocheck.py samples/good",
    )
    parser.add_argument(
        "folder",
        type=Path,
        help="path to a folder or checked-out repository",
    )

    parser.add_argument(
        "--full",
        action="store_true",
        help="show the complete path lists in the report",
    )
    return parser


def folder_arg(parser, path):
    try:
        root = path.resolve(strict=True)
    except (OSError, RuntimeError):
        parser.error(f"cannot find folder {path}")
    if not root.is_dir():
        parser.error(f"expected a folder, got {path}")
    return root


def main(argv=None):
    parser = make_parser()
    args = parser.parse_args(argv)
    root = folder_arg(parser, args.folder)
    try:
        inventory = collect(root)
    except OSError as exc:
        print(f"Could not scan {root}: {exc.strerror or type(exc).__name__}", file=sys.stderr)
        return 1

    results = review(inventory)
    try:
        print(report_text(results, full=args.full))
        intelligence = analyze(results)

        print("\nPrioritized Review")
        print("-" * 40)

        for issue in intelligence["findings"]:
            print(f"[{issue['severity'].upper()}] {issue['title']}")

            for evidence in (issue["evidence"] if args.full else issue["evidence"][:10]):
                print(f"  Evidence: {evidence}")

            print(f"  Action: {issue['recommendation']}")

        print("\nRecommended next action:")
        print(intelligence["next_action"])
    except BrokenPipeError:
        return 1
    # TODO: maybe add a switch for use in a script.
    return 1 if inventory.problems else 0


if __name__ == "__main__":
    sys.exit(main())
