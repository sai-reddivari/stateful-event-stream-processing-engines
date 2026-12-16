"""Check JSON line framing, ledger correlation and failure isolation."""

import io
import json
import sys
from pathlib import Path
from unittest.mock import mock_open, patch

import pytest

from . import __main__ as cli


STREAM = (
    '{"type":"control","command":"reset"}\n'
    '{"type":"sample","stationName":"A","timestamp":1,"temperature":-1.5}\n'
    '{"type":"control","command":"snapshot"}\n'
    '{"type":"control","command":"reset"}\n'
    '{"type":"control","command":"snapshot"}\n'
)


def run_cli(monkeypatch, capsys, directory, *, record=False, stream=STREAM) -> str:
    monkeypatch.setattr(cli, "RECORDINGS", directory)
    monkeypatch.setattr(sys, "argv", ["interview", "--record"] if record else ["interview"])
    monkeypatch.setattr(sys, "stdin", io.StringIO(stream))
    cli.main()
    return capsys.readouterr().out


def read_entries(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_recording_preserves_output_and_correlates_controls(tmp_path, monkeypatch, capsys) -> None:
    plain = run_cli(monkeypatch, capsys, tmp_path)
    assert not list(tmp_path.iterdir())
    assert plain.endswith("\n")
    assert plain.count("\n") == 2
    responses = [json.loads(line) for line in plain.splitlines()]
    assert responses == [
        {"type": "snapshot", "asOf": 1, "stations": {"A": {"high": -1.5, "low": -1.5}}},
        {"type": "reset", "asOf": 1},
    ]

    assert run_cli(monkeypatch, capsys, tmp_path, record=True) == plain
    run, = tmp_path.iterdir()
    inputs = read_entries(run / "input.jsonl")
    outputs = read_entries(run / "output.jsonl")
    assert [row["raw"] for row in inputs] == STREAM.splitlines(keepends=True)
    assert [row["sequence"] for row in inputs] == [1, 2, 3, 4, 5]
    assert [row["sequence"] for row in outputs] == [1, 2]
    assert [row["inputSequence"] for row in outputs] == [3, 4]
    assert [row["response"] for row in outputs] == responses
    assert all(row["runId"] == run.name for row in inputs + outputs)


def test_rejected_sample_stays_in_input_history_only(tmp_path, monkeypatch, capsys, caplog) -> None:
    rejected = '{"type":"sample","stationName":"A","timestamp":2,"temperature":null}\n'
    stream = (
        '{"type":"sample","stationName":"A","timestamp":1,"temperature":35}\n'
        + rejected
        + '{"type":"control","command":"snapshot"}\n'
    )
    output = run_cli(monkeypatch, capsys, tmp_path, record=True, stream=stream)
    assert "Skipping sample at input 2" in caplog.text
    assert json.loads(output) == {
        "type": "snapshot", "asOf": 1, "stations": {"A": {"high": 35, "low": 35}}
    }
    run, = tmp_path.iterdir()
    assert read_entries(run / "input.jsonl")[1]["raw"] == rejected
    response, = read_entries(run / "output.jsonl")
    assert response["inputSequence"] == 3
    assert response["response"] == json.loads(output)


def test_unavailable_storage_warns_and_continues(tmp_path, monkeypatch, capsys, caplog) -> None:
    blocked = tmp_path / "file"
    blocked.touch()
    plain = run_cli(monkeypatch, capsys, tmp_path)
    assert run_cli(monkeypatch, capsys, blocked, record=True) == plain
    assert "Recording disabled" in caplog.text


def test_disk_full_during_recording_does_not_interrupt_responses(
    tmp_path, monkeypatch, capsys, caplog
) -> None:
    plain = run_cli(monkeypatch, capsys, tmp_path)
    files = mock_open()
    files.return_value.write.side_effect = OSError("disk full")
    with patch.object(Path, "open", files):
        assert run_cli(monkeypatch, capsys, tmp_path, record=True) == plain
    assert "disk full" in caplog.text
    files.return_value.write.assert_called_once()


def test_output_write_failure_preserves_current_and_later_responses(
    tmp_path, monkeypatch, capsys, caplog
) -> None:
    stream = STREAM + (
        '{"type":"sample","stationName":"B","timestamp":2,"temperature":42.0}\n'
        '{"type":"control","command":"snapshot"}\n'
    )
    plain = run_cli(monkeypatch, capsys, tmp_path, stream=stream)
    # Record the first snapshot, fail on the reset, then expect the next snapshot on stdout.
    outputs = mock_open().return_value
    outputs.write.side_effect = [None, OSError("output disk full")]
    with patch.object(Path, "open", side_effect=[io.StringIO(), outputs]):
        assert run_cli(monkeypatch, capsys, tmp_path, record=True, stream=stream) == plain
    assert outputs.write.call_count == 2
    assert "output disk full" in caplog.text
    assert caplog.text.count("Recording disabled") == 1


def test_buffered_write_failure_at_close_is_reported(tmp_path, monkeypatch, capsys, caplog) -> None:
    plain = run_cli(monkeypatch, capsys, tmp_path)
    files = mock_open()
    files.return_value.close.side_effect = OSError("flush failed")
    with patch.object(Path, "open", files):
        assert run_cli(monkeypatch, capsys, tmp_path, record=True) == plain
    assert "Incomplete ledger" in caplog.text
    assert "flush failed" in caplog.text


def test_raw_input_survives_a_decoding_error(tmp_path, monkeypatch, capsys) -> None:
    with pytest.raises(json.JSONDecodeError):
        run_cli(monkeypatch, capsys, tmp_path, record=True, stream="bad json\n")
    run, = tmp_path.iterdir()
    assert read_entries(run / "input.jsonl")[0]["raw"] == "bad json\n"
