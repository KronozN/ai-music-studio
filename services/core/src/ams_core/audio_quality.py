"""Turns measurements of an audio file into a verdict (ADR-0027). Pure rules, no FFmpeg."""

from dataclasses import dataclass
from enum import StrEnum


class AudioVerdict(StrEnum):
    PASSED = "PASSED"
    WARNINGS = "WARNINGS"
    FAILED = "FAILED"


class FindingLevel(StrEnum):
    WARNING = "WARNING"  # usable, but a person should listen
    PROBLEM = "PROBLEM"  # not fit for a video


@dataclass(frozen=True)
class Silence:
    start_ms: int
    end_ms: int


@dataclass(frozen=True)
class AudioMeasures:
    expected_ms: int  # the longest length that the file or its header claims
    decoded_ms: int
    decode_errors: int
    loudness_lufs: float | None  # None: too quiet to measure
    true_peak_dbtp: float | None  # None: digital silence
    flat_peaks: float  # astats' flat factor: how flat the tops of the loudest waves are, in dB
    sample_peak_dbfs: float | None
    silences: tuple[Silence, ...] = ()


@dataclass(frozen=True)
class Finding:
    level: FindingLevel
    message: str


SILENT_DBTP = -60.0
QUIET_LUFS = -24.0
LOUD_LUFS = -7.0
TRUE_PEAK_LIMIT_DBTP = 1.0
FULL_SCALE_DBFS = -0.05
FLAT_PEAKS_DB = 6.0


def _clock(ms: int) -> str:
    seconds = round(ms / 1000)
    return f"{seconds // 60}:{seconds % 60:02d}"


def assess(m: AudioMeasures) -> tuple[AudioVerdict, list[Finding]]:
    found: list[Finding] = []

    def add(level: FindingLevel, message: str) -> None:
        found.append(Finding(level, message))

    if m.decoded_ms <= 0:
        add(FindingLevel.PROBLEM, "The file could not be played at all. It is damaged.")
        return AudioVerdict.FAILED, found

    # Encoders pad and trim by a few hundredths of a second, so allow a little.
    if m.expected_ms - m.decoded_ms > max(1000, m.expected_ms * 0.01):
        add(
            FindingLevel.PROBLEM,
            f"Only {_clock(m.decoded_ms)} of {_clock(m.expected_ms)} can be played. "
            "The file is cut off or damaged.",
        )
    if m.decode_errors:
        # Not a failure by itself: one bad spot can log many errors, and real damage loses sound.
        add(FindingLevel.WARNING, "Parts of the file are damaged. Listen for clicks or gaps.")

    if m.true_peak_dbtp is None or m.true_peak_dbtp < SILENT_DBTP:
        add(FindingLevel.PROBLEM, "The file is silent.")
    else:
        if m.loudness_lufs is None or m.loudness_lufs < QUIET_LUFS:
            add(FindingLevel.WARNING, "The music is very quiet.")
        elif m.loudness_lufs > LOUD_LUFS:
            add(FindingLevel.WARNING, "The music is extremely loud.")
        clipped = (
            m.sample_peak_dbfs is not None
            and m.sample_peak_dbfs >= FULL_SCALE_DBFS
            and m.flat_peaks >= FLAT_PEAKS_DB
        )
        if clipped or m.true_peak_dbtp > TRUE_PEAK_LIMIT_DBTP:
            add(FindingLevel.WARNING, "The loudest parts are clipped and may sound distorted.")
        for silence in m.silences[:5]:
            add(
                FindingLevel.WARNING,
                f"Silence from {_clock(silence.start_ms)} to {_clock(silence.end_ms)}.",
            )
        if len(m.silences) > 5:
            add(FindingLevel.WARNING, f"{len(m.silences) - 5} more long silences.")

    if any(f.level is FindingLevel.PROBLEM for f in found):
        return AudioVerdict.FAILED, found
    return (AudioVerdict.WARNINGS if found else AudioVerdict.PASSED), found


# YouTube turns louder music down to about this level.
TARGET_LUFS = -14.0
HIGHEST_PEAK_DBTP = -1.0


def level_gain_db(loudness_lufs: float | None, true_peak_dbtp: float | None) -> float:
    """How much to turn a track up or down so that all tracks sound equally loud."""
    if loudness_lufs is None:
        return 0.0
    gain = TARGET_LUFS - loudness_lufs
    if true_peak_dbtp is not None:
        gain = min(gain, HIGHEST_PEAK_DBTP - true_peak_dbtp)  # never into distortion
    return round(gain, 1)
