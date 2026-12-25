"""Run the unit tests side by side, one worker per CPU. scripts/check.py runs it.

Every test makes its own temporary folder, and its own bus, tmux server or port where it needs one,
so they don't get in each other's way. To run just some of them, use `python3 -m unittest discover`.
"""

import multiprocessing
import os
import sys
import time
import unittest
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# tests/ first: it has the longest ones, which would leave the other workers idle at the end
TESTS = (("tests", "test_*.py"), ("scripts", "test_dotfiles.py"))


def flatten(suite):
    for test in suite:
        if isinstance(test, unittest.TestSuite):
            yield from flatten(test)
        else:
            yield test


def find_tests():
    found = []
    for folder, pattern in TESTS:
        if (ROOT / folder).is_dir():
            # a new loader each time: discover() remembers the first folder as the top one
            found += flatten(unittest.TestLoader().discover(str(ROOT / folder), pattern))
    return found


def run_one(number):
    """Run one test in a worker, which was forked with the list already loaded."""
    test = TESTS_FOUND[number]
    result = unittest.TestResult()
    test.run(result)
    problems = [(kind, str(broken), trace) for kind, entries in
                (("ERROR", result.errors), ("FAIL", result.failures)) for broken, trace in entries]
    problems += [("UNEXPECTED SUCCESS", str(broken), "") for broken in result.unexpectedSuccesses]
    return problems, [(str(skipped), reason) for skipped, reason in result.skipped]


def results():
    if "fork" not in multiprocessing.get_all_start_methods():     # Windows
        yield from map(run_one, range(len(TESTS_FOUND)))
        return
    workers = min(os.cpu_count() or 1, len(TESTS_FOUND)) or 1
    with ProcessPoolExecutor(workers, multiprocessing.get_context("fork")) as pool:
        futures = [pool.submit(run_one, number) for number in range(len(TESTS_FOUND))]
        for test, future in zip(TESTS_FOUND, futures):
            try:
                yield future.result()
            except Exception as error:     # a worker died, which also ends the tests after it
                yield [("ERROR", str(test), f"{type(error).__name__}: {error}\n")], []


def main():
    start = time.monotonic()
    failed = skipped = 0
    for problems, skips in results():
        for kind, name, trace in problems:
            print(f"{'=' * 70}\n{kind}: {name}\n{'-' * 70}\n{trace}")
        for name, reason in skips:
            print(f"SKIP {name}: {reason}")
        failed += bool(problems)
        skipped += len(skips)
    print(f"Ran {len(TESTS_FOUND)} tests in {time.monotonic() - start:.3f}s")
    print(f"FAILED ({failed} tests, skipped={skipped})" if failed else f"OK (skipped={skipped})")
    return int(bool(failed) or not TESTS_FOUND)


TESTS_FOUND = []
if __name__ == "__main__":
    TESTS_FOUND += find_tests()
    sys.exit(main())
