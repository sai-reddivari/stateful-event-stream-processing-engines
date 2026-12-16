"""Behavior at the generator boundary."""

from typing import Any, Iterator

import pytest

from . import weather


SNAPSHOT = {"type": "control", "command": "snapshot"}
RESET = {"type": "control", "command": "reset"}


def sample(name: str, timestamp: int, temperature: float) -> dict[str, Any]:
    return {
        "type": "sample",
        "stationName": name,
        "timestamp": timestamp,
        "temperature": temperature,
    }


def test_no_response_until_a_control_follows_a_valid_sample() -> None:
    assert not list(weather.process_events([]))
    assert not list(weather.process_events([SNAPSHOT, RESET]))
    assert not list(weather.process_events([sample("A", 1, 5)]))


def test_interleaved_stations_and_non_extreme_latest_sample() -> None:
    events = [
        sample("A", 1, -10.5),
        sample("B", 2, 0),
        sample("A", 3, -8),
        sample("A", 4, -12),
        sample("A", 5, -9),
        SNAPSHOT,
    ]
    assert list(weather.process_events(events)) == [
        {
            "type": "snapshot",
            "asOf": 5,
            "stations": {"A": {"high": -8, "low": -12}, "B": {"high": 0, "low": 0}},
        }
    ]


def test_repeated_extremes_advance_as_of_without_changing_the_range() -> None:
    events = [
        sample("A", 1, 10), sample("A", 2, 10), SNAPSHOT,
        sample("A", 3, 15), sample("A", 4, 15), sample("A", 5, 10), SNAPSHOT,
    ]
    assert list(weather.process_events(events)) == [
        {"type": "snapshot", "asOf": 2, "stations": {"A": {"high": 10, "low": 10}}},
        {"type": "snapshot", "asOf": 5, "stations": {"A": {"high": 15, "low": 10}}},
    ]


def test_interleaved_streams_keep_independent_station_state() -> None:
    first = weather.process_events([sample("A", 1, 50), SNAPSHOT, RESET])
    second = weather.process_events([sample("A", 2, 10), SNAPSHOT, sample("A", 3, 20), SNAPSHOT])

    assert next(first)["stations"]["A"] == {"high": 50, "low": 50}
    assert next(second)["stations"]["A"] == {"high": 10, "low": 10}
    assert next(first) == {"type": "reset", "asOf": 1}
    assert next(second) == {
        "type": "snapshot", "asOf": 3, "stations": {"A": {"high": 20, "low": 10}}
    }


def test_empty_controls_and_reset_boundaries() -> None:
    events = [
        RESET, SNAPSHOT, sample("A", 0, 100), sample("B", 1, 40), RESET,
        RESET, SNAPSHOT, sample("A", 2, 20), SNAPSHOT,
    ]
    assert list(weather.process_events(events)) == [
        {"type": "reset", "asOf": 1},
        {"type": "snapshot", "asOf": 2, "stations": {"A": {"high": 20, "low": 20}}},
    ]


def test_snapshots_are_independent_in_both_directions() -> None:
    responses = weather.process_events([
        sample("A", 0, 5), SNAPSHOT, SNAPSHOT, sample("A", 1, 6), SNAPSHOT, RESET,
    ])
    first = next(responses)
    assert first["asOf"] == 0
    first["stations"]["A"]["low"] = -99
    second, third, _ = responses
    assert first["stations"] == {"A": {"high": 5, "low": -99}}
    assert second["stations"] == {"A": {"high": 5, "low": 5}}
    assert third["stations"] == {"A": {"high": 6, "low": 5}}


def test_consumption_stops_at_each_response() -> None:
    consumed: list[dict[str, Any]] = []

    def stream() -> Iterator[dict[str, Any]]:
        for event in (sample("A", 1, 5), SNAPSHOT, RESET):
            consumed.append(event)
            yield event

    responses = weather.process_events(stream())
    assert not consumed
    assert next(responses)["type"] == "snapshot"
    assert len(consumed) == 2
    assert next(responses) == {"type": "reset", "asOf": 1}
    assert next(responses, None) is None


def test_unknown_type_raises_when_reached_even_without_samples() -> None:
    responses = weather.process_events([{"type": "unexpected"}])
    with pytest.raises(ValueError, match=r"unexpected.*Please verify input\."):
        next(responses)


def test_unknown_type_after_a_snapshot_raises_only_when_consumed() -> None:
    responses = weather.process_events([sample("A", 1, 5), SNAPSHOT, {"type": "other"}])
    assert next(responses)["type"] == "snapshot"
    with pytest.raises(ValueError, match=r"other.*Please verify input\."):
        next(responses)


def test_unknown_command_with_samples() -> None:
    events = [sample("A", 1, 1), {"type": "control", "command": "unexpected"}]
    with pytest.raises(ValueError, match="unexpected"):
        list(weather.process_events(events))


@pytest.mark.parametrize(
    "field,value",
    [
        ("stationName", "  "),
        ("stationName", None),
        ("timestamp", True),
        ("timestamp", 2.5),
        ("temperature", None),
        ("temperature", False),
        ("temperature", "40"),
        ("temperature", float("nan")),
        ("temperature", float("inf")),
    ],
)
def test_bad_sample_is_reported_and_skipped(field, value, caplog) -> None:
    invalid = sample("B", 2, 100)
    invalid[field] = value
    events = [sample("A", 1, 5), invalid, SNAPSHOT, sample("A", 3, 5), RESET]
    assert list(weather.process_events(events)) == [
        {"type": "snapshot", "asOf": 1, "stations": {"A": {"high": 5, "low": 5}}},
        {"type": "reset", "asOf": 3},
    ]
    assert field in caplog.text


def test_missing_field_does_not_initialize_state(caplog) -> None:
    incomplete: dict[str, Any] = {"type": "sample", "stationName": "A", "timestamp": 1}
    events = [incomplete, RESET]
    assert not list(weather.process_events(events))
    assert "temperature" in caplog.text
