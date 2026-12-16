"""Check the fixed walkthrough against a separate calculation over the input samples."""

from contextlib import closing
import json
from pathlib import Path
import sqlite3
import subprocess
import sys


def main() -> None:
    feed = Path(__file__).with_name("input.jsonl").read_bytes()
    output = subprocess.check_output([sys.executable, "-m", "interview"], input=feed)
    responses = iter(output.splitlines())
    matched = 0

    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE TABLE samples (station TEXT, temp REAL, ts INTEGER)")
        for sequence, event in enumerate(map(json.loads, feed.splitlines()), 1):
            if event["type"] == "sample":
                db.execute(
                    "INSERT INTO samples VALUES (:stationName, :temperature, :timestamp)", event
                )
                continue

            as_of, = db.execute("SELECT MAX(ts) FROM samples").fetchone()
            if as_of is None:
                continue
            expected = {"type": event["command"], "asOf": as_of}
            if event["command"] == "snapshot":
                rows = db.execute(
                    "SELECT station, MAX(temp), MIN(temp) FROM samples GROUP BY station"
                )
                expected["stations"] = {s: {"high": high, "low": low} for s, high, low in rows}
            elif event["command"] == "reset":
                db.execute("DELETE FROM samples")
            else:
                raise SystemExit(f"Unexpected control at input {sequence}")

            line = next(responses, None)
            if line is None:
                raise SystemExit(f"Missing response for input {sequence}")
            if json.loads(line) != expected:
                raise SystemExit(
                    f"Mismatch at input {sequence}. Expected {expected}, got {line.decode()}"
                )
            matched += 1

    if next(responses, None) is not None:
        raise SystemExit("Unexpected extra response")
    print(f"All {matched} walkthrough responses matched the SQLite calculation.")


if __name__ == "__main__":
    main()
