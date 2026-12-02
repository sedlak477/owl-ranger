import io
import re

import pytest

import progress
from progress import RainbowTqdm, color_mode, colorize

ANSI = re.compile(r"\x1b\[[0-9;]*m")


class Tty(io.StringIO):
    def isatty(self):
        return True


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for var in ("NO_COLOR", "FORCE_COLOR", "COLORTERM", "TERM"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setattr(progress.os, "name", "posix")


def test_color_mode(monkeypatch):
    assert color_mode(io.StringIO()) is None
    assert color_mode(Tty()) == "256"
    monkeypatch.setenv("COLORTERM", "truecolor")
    assert color_mode(Tty()) == "truecolor"
    monkeypatch.setenv("NO_COLOR", "1")
    assert color_mode(Tty()) is None


def test_force_color_without_tty(monkeypatch):
    monkeypatch.setenv("FORCE_COLOR", "1")
    assert color_mode(io.StringIO()) == "256"


def test_dumb_terminal(monkeypatch):
    monkeypatch.setenv("TERM", "dumb")
    assert color_mode(Tty()) is None


def test_colorize_is_red_to_violet():
    out = colorize("#####", "truecolor")
    assert ANSI.sub("", out) == "#####"
    codes = re.findall(r"38;2;(\d+);(\d+);(\d+)", out)
    assert codes[0] == ("255", "0", "0")
    assert codes[-1] == ("255", "0", "255")
    assert out.endswith("\x1b[0m")


def render(file, **kwargs):
    bar = RainbowTqdm(total=10, file=file, ncols=60, mininterval=0, **kwargs)
    bar.update(5)
    line = str(bar)
    bar.close()
    return line


def test_plain_when_not_a_tty():
    assert "\x1b[" not in render(io.StringIO())


def test_rainbow_on_tty(monkeypatch):
    monkeypatch.setenv("COLORTERM", "truecolor")
    line = render(Tty())
    assert "\x1b[38;2;255;0;0m" in line
    assert "38;2;1;2;3" not in line
    # Colour codes must not change the visible width
    assert len(ANSI.sub("", line)) == len(render(io.StringIO()))
