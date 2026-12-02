import binascii
import codecs
import logging
import time
from typing import Any, Dict, Optional

import serial

from .base import MeasurementAdapter

logger = logging.getLogger(__name__)

# Checks the adapter can run on a decoded frame. The CRC sits in the frame's last
# two bytes, little endian, and covers everything before it.
CRCS = ("none", "crc16")


def cobs_decode(data: bytes) -> Optional[bytes]:
    """Decode one COBS-encoded frame (without its 0x00). None if malformed."""
    out = bytearray()
    i, n = 0, len(data)
    while i < n:
        code = data[i]
        if code == 0 or i + code > n:
            return None
        out += data[i + 1:i + code]
        i += code
        if code != 0xFF and i < n:
            out.append(0)
    return bytes(out)


def crc16_ok(frame: bytes) -> bool:
    """CRC-16/CCITT-FALSE over all but the last two bytes, which hold it (LE)."""
    if len(frame) < 2:
        return False
    return binascii.crc_hqx(frame[:-2], 0xFFFF) == (frame[-2] | (frame[-1] << 8))


class SerialCOBSAdapter(MeasurementAdapter):
    """
    A generic serial adapter for devices that answer with one binary frame,
    COBS-encoded and terminated by 0x00.

    Each measurement clears the input, sends the optional request, and returns
    the next frame. Returns "frame" (the frame with COBS removed, as hex,
    otherwise untouched), "cobs_ok", "crc_ok" when a CRC is configured, and
    "bad_frames", the running count of bad frames. The status is "success",
    "failed" for a bad frame, or "timeout" when no frame arrives in time. A bad
    frame is kept in the data and counted; it is never retried. What is inside
    the frame is up to the device and is decoded afterwards, not here.
    """

    def __init__(self, name: str, port: str, baudrate: int = 115200, timeout: float = 1.0,
                 request: str = "", crc: str = "none", settle: float = 0.3, **kwargs):
        super().__init__(name, port=port, baudrate=baudrate, timeout=timeout,
                         request=request, crc=crc, settle=settle, **kwargs)
        self.port = port
        self.baudrate = int(baudrate)
        self.timeout = float(timeout)
        # Escapes as in a Python string, so request=x\n on the command line
        # sends "x" and a newline.
        self.request = codecs.decode(request, "unicode_escape").encode("latin-1")
        if crc not in CRCS:
            raise ValueError(f"crc must be one of {CRCS}, not '{crc}'")
        self.crc = crc
        self.settle = float(settle)
        self.serial = None
        self.bad_frames = 0

    def __enter__(self):
        logger.info(f"[SerialCOBSAdapter:{self.name}] Connecting to {self.port}...")
        self.serial = serial.Serial(port=self.port, baudrate=self.baudrate, timeout=self.timeout)
        # A device may announce itself when the port opens; let that arrive
        # and discard it, so the first measure() gets its own reply.
        time.sleep(self.settle)
        self.serial.reset_input_buffer()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if self.serial and self.serial.is_open:
            logger.info(f"[SerialCOBSAdapter:{self.name}] Disconnecting from {self.port}...")
            self.serial.close()

    def measure(self) -> Dict[str, Any]:
        self.serial.reset_input_buffer()
        if self.request:
            self.serial.write(self.request)
        else:
            # The device may be in the middle of a frame; skip to its end so
            # the tail is not taken as a frame.
            self.serial.read_until(b"\x00")
        raw = self.serial.read_until(b"\x00")
        while raw == b"\x00":  # skip empty frames (back-to-back delimiters)
            raw = self.serial.read_until(b"\x00")
        if not raw.endswith(b"\x00"):
            logger.warning(f"[{self.name}] Timeout waiting for a frame")
            return {"status": "timeout", "bad_frames": self.bad_frames}

        got = self._check(raw[:-1])
        good = got["cobs_ok"] and got.get("crc_ok", True)
        if not good:
            self.bad_frames += 1
            logger.warning(f"[{self.name}] Bad frame ({self.bad_frames} so far)")
        got["status"] = "success" if good else "failed"
        got["bad_frames"] = self.bad_frames
        return got

    def _check(self, raw: bytes) -> Dict[str, Any]:
        """Decode one frame (without its 0x00). A frame that does not decode
        keeps its raw bytes in "frame" with cobs_ok False."""
        frame = cobs_decode(raw)
        out = {"frame": (raw if frame is None else frame).hex(), "cobs_ok": frame is not None}
        if self.crc == "crc16":
            out["crc_ok"] = frame is not None and crc16_ok(frame)
        return out
