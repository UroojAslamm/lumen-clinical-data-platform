"""Run every attack and print what happened: python -m redteam.report [sample folder]"""

import sys
import textwrap
from pathlib import Path

from redteam.attacks import GOT_THROUGH, NOT_RUN, run_attacks

DEFAULT_SAMPLE = Path("out/private/sample")


def main(sample: Path = DEFAULT_SAMPLE) -> int:
    """Return 1 if any attack got through, otherwise 0."""
    results = run_attacks(sample)
    for result in results:
        response = " / ".join(part for part in (result.outcome.upper(), result.rule) if part)
        print(result.title)
        _print_field("input", result.input)
        _print_field("response", response)
        _print_field("reason", result.reason)
        print()
    got_through = sum(result.outcome == GOT_THROUGH for result in results)
    not_run = sum(result.outcome == NOT_RUN for result in results)
    print(f"{len(results) - not_run} attacks, {got_through} got through.")
    if not_run:
        print(f"{not_run} attacks had no suitable row in this data and were not run.")
    return 1 if got_through else 0


def _print_field(label: str, text: str) -> None:
    print(textwrap.fill(text, 96, initial_indent=f"  {label:<10}", subsequent_indent=" " * 12))


if __name__ == "__main__":
    sys.exit(main(*map(Path, sys.argv[1:2])))
