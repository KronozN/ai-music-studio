"""Measures an audio file with FFmpeg. The file comes from a user, so FFmpeg gets no secrets, no
network, a fixed format and a time limit."""

import math
import os
import re
import struct
import subprocess
import threading
from collections.abc import Callable, Collection
from typing import BinaryIO

from ams_core.audio_quality import AudioMeasures, Silence

from ams_worker.errors import PermanentStepError, StepError

# The type was read from the file's content at upload, so FFmpeg does not have to guess.
DEMUXERS = {"audio/mpeg": "mp3", "audio/wav": "wav", "audio/flac": "flac", "audio/mp4": "mov"}
_COUNT_RATE = 48_000
# Samples are counted last, after a resample, so the count is at one rate whatever the file does.
_FILTERS = ",".join(
    (
        "silencedetect=n=-60dB:d=5",
        "astats=measure_perchannel=none:measure_overall=Peak_level+Flat_factor",
        # Videos are in stereo, and mixing surround sound down can make it much louder.
        "aformat=channel_layouts=stereo",
        "ebur128=peak=true:framelog=quiet",
        f"aresample={_COUNT_RATE}",
        "astats=measure_perchannel=none:measure_overall=Number_of_samples",
    )
)
_NUMBER = r"(-?(?:inf|nan|[\d.]+))"
_ERROR = re.compile(r"(?:\[[^\]]*@[^\]]*\] )*\[(?:error|fatal)\]")
# Errors about pictures or tags are not errors in the music.
_AUDIO_ERROR = re.compile(r"\[(?:aist#|mp3float |mp3 |flac |aac |alac |pcm_)")
_BAD_INPUT = ("Invalid data found", "matches no streams", "received no packets")
_DURATION = re.compile(r"\[info\]   Duration: (\d+):(\d+):([\d.]+)")
_SILENCE = re.compile(r"\[[^\]@]*silencedetect[^\]]*\] \[info\] silence_(start|end): (-?[\d.]+)")
_STAT = re.compile(
    rf"\[[^\]@]*astats[^\]]*\] \[info\] "
    rf"(Peak level dB|Flat factor|Number of samples): {_NUMBER}"
)
_SUMMARY = re.compile(rf"\s+(I|Peak):\s+{_NUMBER} (?:LUFS|dBFS)")


class _Log:
    """Reads FFmpeg's log line by line, so that a flood of errors cannot fill the memory."""

    def __init__(self) -> None:
        self.audio_errors = 0
        self.bad_input = False
        self.header_ms = 0
        # A file whose format changes half-way gets one summary for each part.
        self.values: dict[str, list[float]] = {}
        self.silences: list[Silence] = []
        self._start: float | None = None
        self._estimated = False
        self._mid_line = False

    def read(self, chunk: str) -> None:
        # Only the start of a line is FFmpeg's own; a very long title may contain anything.
        continues, self._mid_line = self._mid_line, not chunk.endswith("\n")
        if not continues:
            self._line(chunk)

    def _line(self, line: str) -> None:
        if _ERROR.match(line):
            self.audio_errors += bool(_AUDIO_ERROR.match(line))
            self.bad_input = self.bad_input or any(words in line for words in _BAD_INPUT)
        elif "Estimating duration from bitrate" in line or "using bitrate for duration" in line:
            self._estimated = True
        elif match := _DURATION.match(line):
            hours, minutes, seconds = match.groups()
            if not self._estimated:
                total = int(hours) * 3600 + int(minutes) * 60 + float(seconds)
                self.header_ms = round(total * 1000)
        elif match := _SILENCE.match(line):
            if match[1] == "start":
                self._start = max(0.0, float(match[2]))
            elif self._start is not None:
                if len(self.silences) < 1000:
                    self.silences.append(
                        Silence(round(self._start * 1000), round(float(match[2]) * 1000))
                    )
                self._start = None
        elif match := _STAT.match(line) or _SUMMARY.match(line):
            parts = self.values.setdefault(match[1], [])
            if len(parts) < 1000:
                parts.append(float(match[2]))

    def highest(self, name: str) -> float | None:
        usable = [v for v in self.values.get(name, []) if math.isfinite(v)]
        return max(usable, default=None)

    @property
    def samples(self) -> float:
        return sum(self.values.get("Number of samples", []))

    def loudness(self) -> float | None:
        """The parts' loudness, averaged as energy and weighted by length."""
        counts, parts = self.values.get("Number of samples", []), self.values.get("I", [])
        energy = weight = 0.0
        for count, lufs in zip(counts, parts, strict=False):
            # FFmpeg answers -70 when nothing was loud enough to measure.
            if count > 0 and math.isfinite(lufs) and lufs > -70:
                energy += count * 10 ** (lufs / 10)
                weight += count
        return round(10 * math.log10(energy / weight), 1) if weight else None

    def measures(self, expected_ms: int) -> AudioMeasures:
        return AudioMeasures(
            expected_ms=max(expected_ms, self.header_ms),
            decoded_ms=round(self.samples / _COUNT_RATE * 1000),
            decode_errors=self.audio_errors,
            loudness_lufs=self.loudness(),
            true_peak_dbtp=self.highest("Peak"),
            sample_peak_dbfs=self.highest("Peak level dB"),
            flat_peaks=self.highest("Flat factor") or 0.0,
            silences=tuple(self.silences),
        )


def trim_mp3_tags(file: BinaryIO) -> None:
    """Cut off tags after the music, which FFmpeg would report as damaged music."""
    for _ in range(10):
        end = file.seek(0, os.SEEK_END)
        file.seek(max(0, end - 128))
        tail = file.read()
        if len(tail) == 128 and tail.startswith(b"TAG"):
            size = 128
        elif tail[-32:-24] == b"APETAGEX":
            length, _, flags = struct.unpack("<III", tail[-20:-8])
            size = length + (32 if flags & 0x8000_0000 else 0)
        elif tail.endswith(b"LYRICS200") and tail[-15:-9].isdigit():
            size = int(tail[-15:-9]) + 15
        else:
            return
        if not 0 < size < end:
            return
        file.truncate(end - size)


def wav_header_ms(file: BinaryIO) -> int:
    """The length a WAV header promises, which FFmpeg ignores when the file is shorter."""
    end = file.seek(0, os.SEEK_END)
    pos, bytes_per_second = 12, 0
    for _ in range(1000):
        file.seek(pos)
        head = file.read(20)
        if len(head) < 8:
            return 0
        name, size = struct.unpack("<4sI", head[:8])
        if name == b"fmt " and len(head) == 20:
            (bytes_per_second,) = struct.unpack("<I", head[16:20])
        elif name == b"data":
            # Programs that write while recording leave a placeholder of about 2 or 4 GB.
            if not bytes_per_second or size >= 0x7FFF_0000 or pos + 8 + size <= end:
                return 0
            return round(size / bytes_per_second * 1000)
        pos += 8 + size + size % 2
    return 0


def run(
    command: list[str],
    read_line: Callable[[str], None],
    *,
    timeout: float,
    too_slow: str,
    stdin: BinaryIO | None = None,
    pass_fds: Collection[int] = (),
) -> int:
    """Run FFmpeg without the worker's settings, read its log, and return its exit code."""
    try:
        process = subprocess.Popen(
            command,
            stdin=stdin or subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            pass_fds=pass_fds,
            text=True,
            encoding="utf-8",
            errors="replace",
            env={"PATH": os.environ.get("PATH", ""), "LC_ALL": "C"},
        )
    except OSError as exc:
        raise PermanentStepError(
            "FFmpeg is not installed on the worker, so this cannot be done."
        ) from exc

    timed_out = threading.Event()

    def stop() -> None:
        timed_out.set()
        process.kill()

    timer = threading.Timer(timeout, stop)
    timer.start()
    try:
        while line := process.stderr.readline(4096):
            read_line(line)
        code = process.wait()
    finally:
        timer.cancel()
        if process.poll() is None:
            process.kill()
        process.stderr.close()
        process.wait()
    if timed_out.is_set():
        raise PermanentStepError(too_slow)
    if code < 0 or code == 255:  # 255: FFmpeg was told to stop, as when the worker restarts
        raise StepError("FFmpeg stopped unexpectedly.")
    return code


def measure(
    file: BinaryIO, content_type: str, uploaded_ms: int, *, ffmpeg: str, timeout: float
) -> AudioMeasures:
    expected_ms = uploaded_ms
    if content_type == "audio/mpeg":
        trim_mp3_tags(file)
    elif content_type == "audio/wav":
        expected_ms = max(expected_ms, wav_header_ms(file))
    file.flush()
    file.seek(0)
    command = [
        ffmpeg, "-nostdin", "-hide_banner", "-nostats", "-loglevel", "repeat+level+info",
        "-protocol_whitelist", "file", "-f", DEMUXERS[content_type], "-i", "/dev/stdin",
        "-map", "0:a:0", "-af", _FILTERS, "-f", "null", "-",
    ]  # fmt: skip
    log = _Log()
    code = run(
        command,
        log.read,
        timeout=timeout,
        too_slow="Checking this audio took too long, so it was stopped.",
        stdin=file,
    )
    if code and not log.samples and not log.bad_input:
        # Nothing points at the file, so do not blame it.
        raise PermanentStepError(
            "FFmpeg on the worker could not run this check. It may be too old or incomplete."
        )
    return log.measures(expected_ms)
