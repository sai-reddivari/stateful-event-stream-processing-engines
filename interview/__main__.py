"""Stream JSON messages. Use --record for local input and output ledgers."""

import argparse
from contextlib import closing, nullcontext
import json
from pathlib import Path
import sys
from typing import Any, Iterator

from . import weather
from .ledger import Recorder


RECORDINGS = Path(__file__).parent.parent / ".weather-runs"


def generate_input(recorder: Recorder | None = None) -> Iterator[dict[str, Any]]:
    for line in sys.stdin:
        if recorder is not None:
            recorder.record_input(line)
        yield json.loads(line)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--record", action="store_true",
        help="Record each input and response under .weather-runs/<run-id>/ (local only).",
    )
    args = parser.parse_args()
    recording = closing(Recorder(RECORDINGS)) if args.record else nullcontext()
    with recording as recorder:
        for response in weather.process_events(generate_input(recorder)):
            print(json.dumps(response), flush=True)
            if recorder is not None:
                recorder.record_output(response)
            # Release a potentially large snapshot before waiting for the next control.
            del response


if __name__ == "__main__":
    main()
