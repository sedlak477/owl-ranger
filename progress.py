"""Rainbow colored tqdm progress bars, falling back to plain bars where color isn't supported."""
import colorsys
import os
import re

from tqdm import tqdm

# Placeholder colour: tqdm wraps the bar in it, which lets format_meter find the bar in the
# rendered line and recolour it character by character. tqdm ignores ANSI codes when sizing.
_MARKER = "#010203"
_MARKER_RE = re.compile(r"\x1b\[38;2;1;2;3m(.*?)\x1b\[0m")
_RESET = "\x1b[0m"


def color_mode(file) -> str | None:
    """'truecolor', '256' or None (no color) for the given output stream.

    Follows the NO_COLOR (https://no-color.org) and FORCE_COLOR conventions.
    """
    if os.environ.get("NO_COLOR"):
        return None
    if not os.environ.get("FORCE_COLOR"):
        try:
            if not file.isatty():
                return None
        except (AttributeError, ValueError):
            return None
        if os.environ.get("TERM") == "dumb":
            return None
    if os.environ.get("COLORTERM", "").lower() in ("truecolor", "24bit") or os.name == "nt":
        return "truecolor"
    return "256"


def _rgb(i: int, n: int) -> tuple[int, int, int]:
    # Red to violet across the full bar width, so the rainbow is revealed as progress grows
    hue = (i / max(n - 1, 1)) * 5 / 6
    return tuple(round(c * 255) for c in colorsys.hsv_to_rgb(hue, 1.0, 1.0))


def _escape(rgb: tuple[int, int, int], mode: str) -> str:
    r, g, b = rgb
    if mode == "truecolor":
        return f"\x1b[38;2;{r};{g};{b}m"
    # Nearest colour in the xterm 6x6x6 cube
    return f"\x1b[38;5;{16 + 36 * round(r / 51) + 6 * round(g / 51) + round(b / 51)}m"


def colorize(text: str, mode: str) -> str:
    """Colours each character of `text` along a rainbow gradient."""
    n = len(text)
    out = []
    last = None
    for i, ch in enumerate(text):
        if ch != " ":
            esc = _escape(_rgb(i, n), mode)
            if esc != last:
                out.append(esc)
                last = esc
        out.append(ch)
    return "".join(out) + _RESET


class RainbowTqdm(tqdm):
    """tqdm with a rainbow colored bar. Plain tqdm output when color isn't supported."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.rainbow = None if self.disable else color_mode(self.fp)

    @property
    def format_dict(self):
        d = super().format_dict
        d["rainbow"] = getattr(self, "rainbow", None)
        return d

    @staticmethod
    def format_meter(*args, rainbow=None, **kwargs):
        if not rainbow:
            return tqdm.format_meter(*args, **kwargs)
        kwargs["colour"] = _MARKER
        line = tqdm.format_meter(*args, **kwargs)
        return _MARKER_RE.sub(lambda m: colorize(m.group(1), rainbow), line)

