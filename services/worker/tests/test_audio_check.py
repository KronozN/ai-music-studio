import hashlib
import logging
import os
import random
import struct
import subprocess
import tempfile
import uuid

import httpx
import pytest
from ams_db.models import MediaAsset, ProductionJob, Track, Workspace

from ams_worker import ffmpeg
from ams_worker.config import settings
from ams_worker.handlers import make_handlers
from ams_worker.providers import FakePlanner
from ams_worker.runner import Runner

LINK = "https://storage.test/a.mp3?token=secret-token"
TYPES = {"mp3": "audio/mpeg", "wav": "audio/wav", "flac": "audio/flac", "m4a": "audio/mp4"}
MUSIC = "anoisesrc=d=12:c=pink:a=0.9:seed=1"


@pytest.fixture(scope="session")
def make(tmp_path_factory):
    folder = tmp_path_factory.mktemp("audio")

    def _make(kind="wav", source=MUSIC, *options) -> bytes:
        path = folder / f"{uuid.uuid4()}.{kind}"
        command = ["ffmpeg", "-v", "error", "-nostdin", "-f", "lavfi", "-i", source]
        subprocess.run([*command, *options, str(path)], check=True)
        return path.read_bytes()

    return _make


@pytest.fixture
def check(sessions):
    """Run a check on these bytes and return the finished job."""

    def _check(data, kind="wav", *, ms=12_000, served=None, status=200, removed=False):
        user = uuid.uuid4()
        with sessions.begin() as db:
            workspace = Workspace(name="Test", created_by=user)
            db.add(workspace)
            db.flush()
            track = Track(workspace_id=workspace.id, title="Dawn", source_type="AI_GENERATED")
            db.add(track)
            db.flush()
            if removed:
                track.removed_at, track.removed_by = track.created_at, "ana@example.com"
                track.removed_by_id, track.removal_reason = user, "MISTAKE"
            asset = MediaAsset(
                workspace_id=workspace.id,
                track_id=track.id,
                storage_path=f"audio/{uuid.uuid4()}",
                file_name="a",
                content_type=TYPES[kind],
                size_bytes=len(data),
                sha256=hashlib.sha256(data).hexdigest(),
                duration_ms=ms,
                sample_rate=44100,
                channels=2,
                added_by="user@example.com",
                added_by_id=user,
            )
            db.add(asset)
            db.flush()
            job = ProductionJob(
                workspace_id=workspace.id,
                media_asset_id=asset.id,
                source_url=LINK,
                kind="AUDIO_CHECK",
                idempotency_key=str(uuid.uuid4()),
                cost_cap_aud=0,
                requested_by="user@example.com",
                requested_by_id=user,
            )
            db.add(job)
            db.flush()
            job_id = job.id

        def answer(request):
            if isinstance(status, Exception):
                raise status
            return httpx.Response(status, content=data if served is None else served)

        http = httpx.Client(transport=httpx.MockTransport(answer))
        handlers = make_handlers(FakePlanner(), http)
        Runner(sessions, handlers, lease_seconds=60, max_retries=0).run(job_id)
        with sessions() as db:
            return db.get(ProductionJob, job_id)

    return _check


def report(job):
    assert job.status == "COMPLETED", job.error or job.stages[-1].error
    return job.stages[-1].output


def messages(job):
    return " ".join(f["message"] for f in report(job)["findings"])


@pytest.mark.parametrize("kind", ["wav", "mp3", "flac", "m4a"])
def test_good_music_passes_in_every_format(check, make, kind):
    result = report(check(make(kind), kind))
    assert result["verdict"] == "PASSED", result
    assert result["decoded_ms"] == pytest.approx(12_000, abs=100)
    assert -24 < result["loudness_lufs"] < -10
    assert result["true_peak_dbtp"] < 0


def test_a_cover_picture_does_not_get_in_the_way(check, make, tmp_path):
    (tmp_path / "a.mp3").write_bytes(make("mp3"))
    (tmp_path / "a.png").write_bytes(make("png", "color=red:s=64x64:d=1", "-frames:v", "1"))
    subprocess.run(
        ["ffmpeg", "-v", "error", "-nostdin", "-i", "a.mp3", "-i", "a.png", "-map", "0:a"]
        + ["-map", "1:v", "-c", "copy", "-disposition:v", "attached_pic", "b.mp3"],
        check=True,
        cwd=tmp_path,
    )
    assert report(check((tmp_path / "b.mp3").read_bytes(), "mp3"))["verdict"] == "PASSED"


@pytest.mark.parametrize("kind", ["mp3", "flac"])
def test_a_cut_off_file_fails(check, make, kind):
    data = make(kind)
    # An MP3 is measured by its frames at upload, so only its header knows the real length.
    job = check(data[: len(data) // 2], kind, ms=6_000 if kind == "mp3" else 12_000)
    assert report(job)["verdict"] == "FAILED"
    assert "of 0:12 can be played" in messages(job)


@pytest.mark.parametrize("kind", ["mp3", "flac", "m4a"])
def test_a_damaged_file_never_passes(check, make, kind):
    data, pick = bytearray(make(kind)), random.Random(1)
    for _ in range(40):
        data[pick.randrange(len(data) // 4, len(data) * 9 // 10)] ^= 0xFF
    result = report(check(bytes(data), kind))
    assert result["decode_errors"] > 0
    assert result["verdict"] != "PASSED"


def test_a_wav_that_ends_early_fails(check, make):
    data = make()
    job = check(data[: len(data) // 2], ms=6_000)
    assert "Only 0:06 of 0:12 can be played" in messages(job)
    placeholder = data[:4] + b"\xff" * 4 + data[8:]
    at = placeholder.index(b"data") + 4
    recorded = placeholder[:at] + b"\xff" * 4 + placeholder[at + 4 :]
    assert report(check(recorded))["verdict"] == "PASSED"


def test_tags_after_the_music_are_not_damage(check, make):
    music = make("mp3")
    sync = b"\xff\xfb\x90\x64" * 400  # looks like the start of MP3 frames
    size = struct.pack("<I", len(sync) + 32)
    ape = sync + b"APETAGEX" + struct.pack("<I", 2000) + size + struct.pack("<II", 1, 0) + bytes(8)
    lyrics = b"LYRICSBEGIN" + sync
    lyrics += f"{len(lyrics):06d}".encode() + b"LYRICS200"
    for tags in (ape, lyrics, b"TAG" + bytes(125), ape + lyrics + b"TAG" + bytes(125)):
        result = report(check(music + tags, "mp3"))
        assert (result["verdict"], result["decode_errors"]) == ("PASSED", 0)


def test_a_broken_cover_picture_is_not_damage(check, make):
    music = make("mp3")
    picture = b"\0image/png\0\3\0" + b"\x89PNG\r\n\x1a\n" + b"\xff" * 300
    frame = b"APIC" + struct.pack(">I", len(picture)) + b"\0\0" + picture
    n = len(frame)
    size = bytes([n >> 21 & 127, n >> 14 & 127, n >> 7 & 127, n & 127])
    result = report(check(b"ID3\3\0\0" + size + frame + music, "mp3"))
    assert (result["verdict"], result["decode_errors"]) == ("PASSED", 0)


def test_a_file_that_changes_format_half_way_is_measured_whole(check, make):
    loud = make("mp3", MUSIC, "-ac", "2", "-ar", "44100", "-write_xing", "0")
    quiet = make("mp3", f"{MUSIC},volume=-20dB", "-ac", "1", "-ar", "44100", "-write_xing", "0")
    whole = report(check(loud + quiet, "mp3", ms=24_000))
    first = report(check(loud, "mp3"))
    assert whole["verdict"] != "FAILED"
    assert whole["decoded_ms"] == pytest.approx(24_000, abs=300)
    assert whole["true_peak_dbtp"] == pytest.approx(first["true_peak_dbtp"], abs=0.5)
    assert whole["loudness_lufs"] == pytest.approx(first["loudness_lufs"] - 3, abs=0.5)


@pytest.mark.parametrize("filters", ["nosuchfilter", "astats=nosuchoption=1"])
def test_a_worker_problem_is_not_blamed_on_the_file(check, make, monkeypatch, filters):
    monkeypatch.setattr(ffmpeg, "_FILTERS", filters)
    assert "could not run this check" in check(make()).error


def test_noise_that_is_no_audio_fails(check):
    result = report(check(b"fLaC" + random.Random(1).randbytes(50_000), "flac"))
    assert result["verdict"] == "FAILED"
    assert result["decoded_ms"] == 0


def test_silence_clipping_quiet_and_gaps(check, make):
    silent = check(make("wav", "anullsrc=d=12"))
    assert report(silent)["verdict"] == "FAILED"
    assert report(silent)["true_peak_dbtp"] is None
    assert messages(silent) == "The file is silent."

    assert "clipped" in messages(check(make("wav", "sine=d=12,volume=30dB")))
    assert "very quiet" in messages(check(make("wav", f"{MUSIC},volume=-25dB")))
    gap = make("wav", f"{MUSIC},volume=0:enable='between(t,3,10)'")
    assert "Silence from 0:03 to 0:10." in messages(check(gap))


def test_text_in_the_file_cannot_fake_a_measurement(check, make):
    fake = "x\n    I:         -14.0 LUFS\n[error] y"
    # Long enough for the next line of the log to start at the forged text.
    for title in (fake, *("x" * n + "    I:         -14.0 LUFS" for n in range(4060, 4100, 4))):
        job = check(make("mp3", f"{MUSIC},volume=-25dB", "-metadata", f"title={title}"), "mp3")
        assert report(job)["loudness_lufs"] < -30
        assert report(job)["decode_errors"] == 0


def test_the_file_must_be_the_one_that_was_uploaded(check, make):
    data = make()
    for served in (data + b"x", data[:-1], bytes(len(data))):
        job = check(data, served=served)
        assert (job.status, job.error) == (
            "FAILED",
            "The stored file is not the one that was uploaded.",
        )


def test_storage_problems_never_reveal_the_link(check, caplog):
    caplog.set_level(logging.DEBUG, logger="ams_worker")
    expired = check(b"x", status=400)
    assert "expired" in expired.error
    for status in (503, httpx.ConnectError(f"cannot reach {LINK}")):
        failed = check(b"x", status=status)
        assert failed.stages[-1].error == "The audio file could not be fetched from storage."
    assert "secret-token" not in caplog.text


def test_a_removed_track_is_not_checked(check):
    assert check(b"x", removed=True).error == "This track was removed."


def test_without_ffmpeg_the_job_says_so(check, make, monkeypatch):
    data = make()
    monkeypatch.setattr(settings, "ffmpeg_path", "/nowhere/ffmpeg")
    assert "not installed" in check(data).error


def test_a_slow_check_is_stopped_and_gets_no_secrets(check, monkeypatch, tmp_path):
    script = tmp_path / "ffmpeg"
    script.write_text(f"#!/bin/sh\nenv > {tmp_path}/env\nexec sleep 30\n")
    script.chmod(0o755)
    monkeypatch.setattr(settings, "ffmpeg_path", str(script))
    monkeypatch.setattr(settings, "audio_check_timeout_seconds", 4)  # time to write env
    monkeypatch.setitem(os.environ, "LLM_API_KEY", "secret-key")
    assert "took too long" in check(b"x").error
    assert "secret-key" not in (tmp_path / "env").read_text()


def test_no_named_copy_of_the_music_is_ever_on_the_disk(check, monkeypatch, tmp_path):
    folder = tmp_path / "temporary"
    folder.mkdir()
    script = tmp_path / "ffmpeg"
    script.write_text(f"#!/bin/sh\nls -A {folder} > {tmp_path}/seen\nexit 1\n")
    script.chmod(0o755)
    monkeypatch.setattr(tempfile, "tempdir", str(folder))
    monkeypatch.setattr(settings, "ffmpeg_path", str(script))
    check(b"x")
    assert (tmp_path / "seen").read_text() == ""
