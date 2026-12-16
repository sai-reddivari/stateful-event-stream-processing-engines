"""Best-effort local JSON Lines recording, independent of event processing."""

import json
import logging
from pathlib import Path
from typing import Any, TextIO
from uuid import uuid4


LOGGER = logging.getLogger(__name__)


class Recorder:
    """Write ordered inputs and responses for one run. Stop recording on disk errors."""

    def __init__(self, directory: Path) -> None:
        self.run_id = uuid4().hex
        self._input_sequence = 0
        self._output_sequence = 0
        self._files: dict[str, TextIO] = {}
        try:
            run = directory / self.run_id
            run.mkdir(parents=True)
            for name in ("input", "output"):
                self._files[name] = (run / f"{name}.jsonl").open("x", encoding="utf-8")
        except OSError as error:
            self._disable(error)

    def record_input(self, line: str) -> None:
        self._input_sequence += 1
        self._write("input", self._input_sequence, raw=line)

    def record_output(self, response: dict[str, Any]) -> None:
        # A control yields its response before the generator reads the next input.
        self._output_sequence += 1
        self._write(
            "output", self._output_sequence, inputSequence=self._input_sequence, response=response
        )

    def _write(self, name: str, sequence: int, **fields: object) -> None:
        if not self._files:
            return
        entry = {"runId": self.run_id, "sequence": sequence, **fields}
        try:
            self._files[name].write(json.dumps(entry) + "\n")
        except OSError as error:
            self._disable(error)

    def _disable(self, error: OSError) -> None:
        LOGGER.warning("Recording disabled for run %s: %s", self.run_id, error)
        self.close()

    def close(self) -> None:
        for stream in self._files.values():
            try:
                stream.close()
            except OSError as error:
                LOGGER.warning("Incomplete ledger for run %s: %s", self.run_id, error)
        self._files.clear()
