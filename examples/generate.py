"""Rebuild the synthetic JSONL feed, current processor output and paired CSV."""

import argparse
import csv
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
    """Stream one row per input, including controls that produced no response."""
    directory.mkdir(parents=True, exist_ok=True)
    columns = [
        "input_sequence", "type", "command", "station_name", "timestamp_ms",
        "temperature_f", "result", "output_sequence", "as_of_ms", "station_count", "output_json",
    ]
    with (
        (directory / "input.jsonl").open("w", encoding="utf-8") as feed,
        (directory / "output.jsonl").open("w", encoding="utf-8") as output,
        (directory / "ledger.csv").open("w", encoding="utf-8", newline="") as ledger,
    ):
        writer = csv.DictWriter(ledger, fieldnames=columns)
        writer.writeheader()
        row: dict[str, Any] = {}

        def inputs() -> Iterator[dict[str, Any]]:
            for sequence, event in enumerate(events(count, seed), start=1):
                feed.write(json.dumps(event, separators=(",", ":")) + "\n")
                row.clear()
                row.update(
                    input_sequence=sequence,
                    type=event["type"],
                    command=event.get("command"),
                    station_name=event.get("stationName"),
                    timestamp_ms=event.get("timestamp"),
                    temperature_f=event.get("temperature"),
                    result="accepted" if event["type"] == "sample" else "ignored",
                )
                # The processor emits any response before it requests the next input.
                yield event
                writer.writerow(row)

        for sequence, response in enumerate(process_events(inputs()), start=1):
            output.write(json.dumps(response) + "\n")
            row.update(
                result=response["type"],
                output_sequence=sequence,
                as_of_ms=response["asOf"],
                station_count=len(response["stations"]) if "stations" in response else None,
                output_json=json.dumps(response, separators=(",", ":")),
            )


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
