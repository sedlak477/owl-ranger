import os
import subprocess
import sys

import pytest

import measure


class SilentOWL:
    """Stands in for an OWL that is connected but never answers."""

    def __init__(self, port, **kwargs):
        self.led_calls = []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def set_LED(self, on):
        self.led_calls.append(on)
        raise TimeoutError("No response from the OWL within 10.0 s")


def run_main(monkeypatch, tmp_path, *argv):
    monkeypatch.setattr(sys, "argv", ["measure.py", "--out", str(tmp_path), *argv])
    measure.main()


def test_timeout_becomes_startup_error(monkeypatch, tmp_path):
    monkeypatch.setattr(measure, "OWL", SilentOWL)
    with pytest.raises(measure.StartupError, match="did not respond within 10 s"):
        run_main(monkeypatch, tmp_path, "--owl-port", "/dev/fake")
    # No orphaned in-progress files
    assert os.listdir(tmp_path) == []


def test_missing_port_becomes_startup_error(monkeypatch, tmp_path):
    with pytest.raises(measure.StartupError, match="Could not open the OWL on /dev/does-not-exist"):
        run_main(monkeypatch, tmp_path, "--owl-port", "/dev/does-not-exist")


def test_cli_prints_error_without_traceback(tmp_path):
    result = subprocess.run(
        [sys.executable, "measure.py", "--owl-port", "/dev/does-not-exist", "--out", str(tmp_path)],
        capture_output=True, text=True, cwd=os.path.dirname(os.path.dirname(__file__)),
    )
    assert result.returncode == 1
    assert "Could not open the OWL" in result.stderr
    assert "Traceback" not in result.stderr
