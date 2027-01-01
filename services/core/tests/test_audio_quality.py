from dataclasses import replace

import pytest
from ams_core.audio_quality import AudioMeasures, Silence, assess, level_gain_db

GOOD = AudioMeasures(
    expected_ms=230_000,
    decoded_ms=229_950,
    decode_errors=0,
    loudness_lufs=-14.0,
    true_peak_dbtp=-0.5,
    flat_peaks=0.0,
    sample_peak_dbfs=-0.6,
)


def test_a_good_file_passes_without_remarks():
    assert assess(GOOD) == ("PASSED", [])


@pytest.mark.parametrize(
    ("change", "verdict", "words"),
    [
        ({"decoded_ms": 0}, "FAILED", "could not be played"),
        ({"decoded_ms": 115_000}, "FAILED", "Only 1:55 of 3:50"),
        ({"decoded_ms": 228_000}, "PASSED", ""),  # within 1%
        ({"decode_errors": 3}, "WARNINGS", "Parts of the file"),
        ({"decode_errors": 500}, "WARNINGS", "Parts of the file"),
        ({"true_peak_dbtp": None, "loudness_lufs": None}, "FAILED", "silent"),
        ({"loudness_lufs": -30.0}, "WARNINGS", "very quiet"),
        ({"loudness_lufs": -5.0}, "WARNINGS", "extremely loud"),
        ({"true_peak_dbtp": 1.4}, "WARNINGS", "clipped"),
        ({"sample_peak_dbfs": 0.0, "flat_peaks": 12.0}, "WARNINGS", "clipped"),
        ({"sample_peak_dbfs": -1.0, "flat_peaks": 12.0}, "PASSED", ""),  # a limiter, not clipping
        ({"silences": (Silence(8_000, 15_000),)}, "WARNINGS", "Silence from 0:08 to 0:15"),
    ],
)
def test_each_rule(change, verdict, words):
    result, findings = assess(replace(GOOD, **change))
    assert result == verdict
    assert len(findings) == (1 if words else 0)
    assert all(words in f.message for f in findings)


def test_a_silent_file_is_reported_once_and_many_gaps_are_summed_up():
    silent = replace(GOOD, true_peak_dbtp=None, silences=(Silence(0, 230_000),))
    assert len(assess(silent)[1]) == 1
    gaps = tuple(Silence(i * 10_000, i * 10_000 + 6_000) for i in range(8))
    assert assess(replace(GOOD, silences=gaps))[1][-1].message == "3 more long silences."


@pytest.mark.parametrize(
    ("loudness", "peak", "gain"),
    [
        (-8.8, 0.2, -5.2),  # loud music is turned down
        (-20.0, -10.0, 6.0),  # quiet music is turned up
        (-20.0, -3.0, 2.0),  # but never past the peak limit
        (-14.0, 0.5, -1.5),
        (None, None, 0.0),
    ],
)
def test_the_gain_makes_tracks_equally_loud(loudness, peak, gain):
    assert level_gain_db(loudness, peak) == gain
