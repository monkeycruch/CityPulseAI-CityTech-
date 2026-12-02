"""Run a focused CityPulse unittest selection or verify a complete checkpoint suite."""
import argparse
import os
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[4]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    scope = parser.add_mutually_exclusive_group(required=True)
    scope.add_argument("--file", help="One test_*.py filename in tests/")
    scope.add_argument("--full", action="store_true")
    parser.add_argument("--match", help="Case-sensitive substring in the focused test ID")
    parser.add_argument("--expected", type=int, help="Reviewed count for the full suite")
    args = parser.parse_args()
    if Path(sys.prefix).resolve() != ROOT / ".venv":
        parser.error("Use the project .venv interpreter")
    if args.full and (args.match is not None or args.expected is None or args.expected < 1):
        parser.error("--full requires a positive --expected count and no --match")
    if args.file:
        if (args.expected is not None or Path(args.file).name != args.file or
                not args.file.startswith("test_") or not args.file.endswith(".py") or
                not (ROOT / "tests" / args.file).is_file()):
            parser.error("Use an existing test_*.py basename for focused discovery")
    os.chdir(ROOT)
    sys.path.insert(0, str(ROOT))
    scratch = ROOT / "output"
    scratch.mkdir(exist_ok=True)
    os.environ["TMPDIR"] = str(scratch)
    tempfile.tempdir = str(scratch)
    loader = unittest.TestLoader()
    suite = loader.discover("tests", pattern=args.file or "test*.py")
    if args.match:
        def matching(tests):
            for test in tests:
                if isinstance(test, unittest.TestSuite):
                    yield from matching(test)
                elif args.match in test.id():
                    yield test
        suite = unittest.TestSuite(matching(suite))
    count = suite.countTestCases()
    if not count or (args.full and count != args.expected):
        parser.exit(1, f"Unexpected discovery count: {count}; inspect the selection and baseline\n")
    result = unittest.TextTestRunner().run(suite)
    print(f"Ran {result.testsRun}; skipped {len(result.skipped)}; failures {len(result.failures)}; "
          f"errors {len(result.errors)}; expected failures {len(result.expectedFailures)}")
    return int(not (result.wasSuccessful() and result.testsRun == count and
                    not result.skipped and not result.expectedFailures))


if __name__ == "__main__":
    sys.exit(main())
