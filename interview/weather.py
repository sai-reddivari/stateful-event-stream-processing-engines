"""Incremental weather summaries for one ordered stream of events."""

import logging
import math
from typing import Any, Generator, Iterable


LOGGER = logging.getLogger(__name__)


class Station:
    """Track the most recent occurrence of each extreme since the last reset."""

    __slots__ = ("high", "low", "high_at", "low_at")

    def __init__(self, temperature: float, timestamp: int) -> None:
        self.high = self.low = temperature
        self.high_at = self.low_at = timestamp

    def observe(self, temperature: float, timestamp: int) -> None:
        # A repeated reading can match both extremes.
        if temperature >= self.high:
            self.high, self.high_at = temperature, timestamp
        if temperature <= self.low:
            self.low, self.low_at = temperature, timestamp


def _read_sample(event: dict[str, Any]) -> tuple[str, int, float]:
    name = event.get("stationName")
    timestamp = event.get("timestamp")
    temperature = event.get("temperature")
    if not isinstance(name, str) or not name.strip():
        raise ValueError("stationName must be a nonempty string")
    if not isinstance(timestamp, int) or isinstance(timestamp, bool):
        raise ValueError("timestamp must be an integer")
    if not isinstance(temperature, (int, float)) or isinstance(temperature, bool):
        raise ValueError("temperature must be numeric")
    if isinstance(temperature, float) and not math.isfinite(temperature):
        raise ValueError("temperature must be finite")
    return name, timestamp, temperature


def process_events(events: Iterable[dict[str, Any]]) -> Generator[dict[str, Any], None, None]:
    """Yield independent responses in input order, retaining only the current station state."""
    stations: dict[str, Station] = {}
    as_of: int | None = None

    for sequence, event in enumerate(events, start=1):
        kind = event.get("type")
        if kind == "sample":
            try:
                name, timestamp, temperature = _read_sample(event)
            except ValueError as error:
                LOGGER.warning("Skipping sample at input %d: %s", sequence, error)
                continue

            if name in stations:
                stations[name].observe(temperature, timestamp)
            else:
                stations[name] = Station(temperature, timestamp)
            as_of = timestamp
            continue

        if kind != "control":
            raise ValueError(f"Unknown message type {kind!r}. Please verify input.")
        if as_of is None:
            continue

        command = event.get("command")
        if command == "snapshot":
            yield {
                "type": "snapshot",
                "asOf": as_of,
                "stations": {
                    name: {"high": station.high, "low": station.low}
                    for name, station in stations.items()
                },
            }
        elif command == "reset":
            response = {"type": "reset", "asOf": as_of}
            stations.clear()
            as_of = None
            yield response
        else:
            raise ValueError(f"Unknown control command {command!r}. Please verify input.")
