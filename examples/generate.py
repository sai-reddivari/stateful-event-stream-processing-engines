"""Generate a repeatable JSON Lines feed and its weather responses."""

import argparse
import json
from pathlib import Path
import random
from typing import Any, Iterator

from interview.weather import process_events


def events(count: int, seed: int) -> Iterator[dict[str, Any]]:
    """Use the event index as the simulated time in milliseconds."""
    rng = random.Random(seed)
    for index in range(count):
        draw = rng.randrange(100)
        if draw < 93:
            yield {
                "type": "sample",
                "stationName": f"station-{rng.randrange(30)}",
                "timestamp": index,
                "temperature": rng.randint(-500, 1200) / 10,
            }
        else:
            yield {"type": "control", "command": "reset" if draw == 99 else "snapshot"}


def generate(directory: Path, count: int, seed: int) -> None:
    """Save each event as the processor consumes it, then write any responses."""
    directory.mkdir(parents=True, exist_ok=True)
    with (
        (directory / "input.jsonl").open("w", encoding="utf-8") as feed,
        (directory / "output.jsonl").open("w", encoding="utf-8") as output,
    ):
        def inputs() -> Iterator[dict[str, Any]]:
            for event in events(count, seed):
                feed.write(json.dumps(event, separators=(",", ":")) + "\n")
                yield event

        for response in process_events(inputs()):
            output.write(json.dumps(response) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=25_000, help="Number of input messages")
    parser.add_argument("--seed", type=int, default=357, help="Random seed for the feed")
    args = parser.parse_args()
    if args.count < 0:
        parser.error("--count must be nonnegative")
    generate(Path(__file__).parent / "simulation", args.count, args.seed)


if __name__ == "__main__":
    main()
