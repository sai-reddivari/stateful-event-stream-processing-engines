"""Read weather events from stdin and write JSON responses to stdout."""

import json
import sys
from typing import Any, Iterator

from . import weather


def generate_input() -> Iterator[dict[str, Any]]:
    for line in sys.stdin:
        yield json.loads(line)


def main() -> None:
    for response in weather.process_events(generate_input()):
        print(json.dumps(response), flush=True)
        # Release the snapshot while waiting for the next input.
        del response


if __name__ == "__main__":
    main()
