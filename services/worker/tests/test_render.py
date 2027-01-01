"""Making a preview video with the real FFmpeg."""

import hashlib
import io
import json
import logging
import subprocess
import tempfile
import uuid

import httpx
import pytest
from ams_core.audio_quality import level_gain_db
from ams_db.models import (
    MediaAsset,
    Playlist,
    PlaylistBackground,
    ProductionJob,
    RenderRequest,
    Track,
    Workspace,
)
from ams_db.models.common import utc_now
from PIL import Image
from sqlalchemy import select

from ams_worker import ffmpeg
from ams_worker import render as render_module
from ams_worker.cards import HEIGHT, WIDTH, draw_card, picture_background
from ams_worker.config import settings
from ams_worker.handlers import make_handlers
from ams_worker.providers import FakePlanner
from ams_worker.runner import Runner

TYPES = {"mp3": "audio/mpeg", "wav": "audio/wav", "flac": "audio/flac", "m4a": "audio/mp4"}


@pytest.fixture(scope="session")
def tone(tmp_path_factory):
    folder = tmp_path_factory.mktemp("tones")

    def _tone(kind="wav", volume="0dB", seconds=6, *options) -> bytes:
        path = folder / f"{uuid.uuid4()}.{kind}"
        source = f"anoisesrc=d={seconds}:c=pink:a=0.5:seed=1,volume={volume}"
        command = ["ffmpeg", "-v", "error", "-nostdin", "-f", "lavfi", "-i", source]
        subprocess.run([*command, *options, str(path)], check=True)
        return path.read_bytes()

    return _tone


class Storage:
    """Serves the audio and takes the video, like signed links do."""

    def __init__(self):
        self.files: dict[str, bytes] = {}
        self.video: bytes | None = None
        self.type = None
        self.upload_status = 200
        self.on_download = lambda: None

    def __call__(self, request):
        if request.method == "PUT":
            assert request.url.params["token"] == "secret-write"
            if self.upload_status == 200:
                self.video, self.type = request.read(), request.headers["content-type"]
            return httpx.Response(self.upload_status)
        self.on_download()
        data = self.files.get(request.url.path)
        return httpx.Response(200, content=data) if data else httpx.Response(400)


@pytest.fixture
def storage():
    return Storage()


@pytest.fixture
def new_render(sessions, storage):
    """Save a playlist and a requested preview. Each song is (kind, data, gain_db, length_ms)."""

    def _new(*songs) -> uuid.UUID:
        user = uuid.uuid4()
        with sessions.begin() as db:
            workspace = Workspace(name="Test", created_by=user)
            db.add(workspace)
            db.flush()
            playlist = Playlist(
                workspace_id=workspace.id, name="Night", genres=[], target_duration_minutes=30
            )
            db.add(playlist)
            db.flush()
            manifest, links = [], {}
            for position, (kind, data, gain, length) in enumerate(songs, start=1):
                track = Track(
                    workspace_id=workspace.id,
                    title=f"Søng {position}: 'a' [b], c;",
                    artist_or_provider="Björk",
                    source_type="AI_GENERATED",
                    rights_status="APPROVED",
                )
                db.add(track)
                db.flush()
                asset = MediaAsset(
                    workspace_id=workspace.id,
                    track_id=track.id,
                    storage_path=f"audio/{uuid.uuid4()}",
                    file_name="a",
                    content_type=TYPES[kind],
                    size_bytes=len(data),
                    sha256=hashlib.sha256(data).hexdigest(),
                    duration_ms=length,
                    sample_rate=44100,
                    channels=2,
                    added_by="user@example.com",
                    added_by_id=user,
                )
                db.add(asset)
                db.flush()
                storage.files[f"/{asset.id}"] = data
                links[str(asset.id)] = f"https://storage.test/{asset.id}?token=secret-read"
                manifest.append(
                    {
                        "track_id": str(track.id),
                        "title": track.title,
                        "position": position,
                        "audio_id": asset.id,
                        "duration_ms": length,
                        "gain_db": gain,
                    }
                )
            job = ProductionJob(
                workspace_id=workspace.id,
                playlist_id=playlist.id,
                kind="RENDER_PREVIEW",
                idempotency_key=str(uuid.uuid4()),
                cost_cap_aud=0,
                requested_by="user@example.com",
                requested_by_id=user,
            )
            db.add(job)
            db.flush()
            video = "https://storage.test/video?token=secret-write"
            db.add(
                RenderRequest(
                    workspace_id=workspace.id,
                    playlist_id=playlist.id,
                    render_type="PREVIEW",
                    manifest=manifest,
                    requested_by="user@example.com",
                    requested_by_id=user,
                    job_id=job.id,
                    storage_path=f"renders/{uuid.uuid4()}.mp4",
                    links={"audio": links, "video": video},
                )
            )
            return job.id

    return _new


@pytest.fixture
def run(sessions, storage, load):
    def _run(job_id) -> ProductionJob:
        http = httpx.Client(transport=httpx.MockTransport(storage))
        handlers = make_handlers(FakePlanner(), http)
        Runner(sessions, handlers, lease_seconds=60, max_retries=0).run(job_id)
        return load(job_id)

    return _run


def problem(job) -> str:
    return job.error or job.stages[-1].error


def loudness(path, start, seconds) -> float:
    command = ["ffmpeg", "-nostdin", "-hide_banner", "-ss", str(start), "-t", str(seconds)]
    command += ["-i", str(path), "-map", "0:a", "-af", "ebur128", "-f", "null", "-"]
    log = subprocess.run(command, capture_output=True, text=True, check=True).stderr
    return float(log.split("Integrated loudness:")[1].split("I:")[1].split("LUFS")[0])


def test_the_video_has_every_track_in_order_equally_loud(
    new_render, run, storage, tone, tmp_path, approve
):
    songs = [
        ("wav", tone("wav", "-20dB", 6, "-ac", "1", "-ar", "22050"), 14.0, 6_000),
        ("mp3", tone("mp3", "-6dB", 6), 0.0, 6_000),
        ("flac", tone("flac", "-6dB", 6, "-ar", "96000"), 0.0, 6_050),
        ("m4a", tone("m4a", "-6dB", 6), 0.0, 6_000),
    ]
    job = run(new_render(*songs))
    assert job.status == "PENDING_REVIEW", problem(job)
    output = job.stages[-1].output
    assert output["duration_ms"] == 24_200  # 6.05 s takes a whole number of pictures
    assert [c["start_ms"] for c in output["chapters"]] == [0, 6_000, 12_000, 18_200]
    assert (output["size_bytes"], storage.type) == (len(storage.video), "video/mp4")

    path = tmp_path / "video.mp4"
    path.write_bytes(storage.video)
    command = ["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(path)]
    streams = json.loads(subprocess.run(command, capture_output=True, check=True).stdout)["streams"]
    assert {s["codec_name"] for s in streams} == {"h264", "aac"}
    for stream in streams:
        assert float(stream["duration"]) == pytest.approx(24.2, abs=0.2)
    levels = [loudness(path, start + 1, 3) for start in (0, 6, 12.2, 18.2)]
    assert max(levels) - min(levels) < 2, levels

    approve(job.id)
    assert run(job.id).status == "COMPLETED"


def test_a_change_before_or_during_the_work_stops_it(new_render, run, storage, tone, sessions):
    song = ("wav", tone(), 0.0, 6_000)

    def revoke():
        with sessions.begin() as db:
            for track in db.query(Track):
                track.rights_status = "REJECTED"

    job_id = new_render(song)
    revoke()
    job = run(job_id)
    assert job.status == "FAILED" and "has changed" in job.error

    job_id = new_render(song)
    storage.on_download = revoke
    job = run(job_id)
    assert job.status == "FAILED" and "has changed" in job.error
    assert storage.video is None


def test_a_cancelled_job_saves_no_video(new_render, run, storage, tone, person_moves):
    job_id = new_render(("wav", tone(), 0.0, 6_000))
    storage.on_download = lambda: person_moves(job_id, "CANCELLED")
    assert run(job_id).status == "CANCELLED"
    assert storage.video is None


@pytest.mark.parametrize(
    ("status", "job_status", "words"),
    [(400, "FAILED", "expired"), (413, "FAILED", "larger"), (503, "PROCESSING", "not be saved")],
)
def test_a_refused_upload_is_explained_without_the_link(
    new_render, run, storage, tone, caplog, status, job_status, words
):
    caplog.set_level(logging.INFO, logger="ams_worker")
    storage.upload_status = status
    job = run(new_render(("wav", tone(), 0.0, 6_000)))
    assert (job.status, words in problem(job)) == (job_status, True)
    assert "secret" not in caplog.text + problem(job)


def test_expired_links_ask_for_a_new_preview(new_render, run, storage, tone):
    job_id = new_render(("wav", tone(), 0.0, 6_000))
    storage.files.clear()
    job = run(job_id)
    assert job.status == "FAILED" and "Make a new preview" in job.error


def test_problems_on_the_worker_are_explained(new_render, run, storage, tone, monkeypatch):
    song = ("wav", tone(), 0.0, 6_000)
    monkeypatch.setattr(render_module, "_FREE_BYTES", 10**18)
    assert "disk space" in problem(run(new_render(song)))
    monkeypatch.undo()
    monkeypatch.setattr(settings, "render_timeout_seconds", 0.01)
    assert "too long" in problem(run(new_render(song)))
    monkeypatch.undo()
    monkeypatch.setattr(render_module, "MAX_BYTES", 10)
    assert "larger than 50 MB" in problem(run(new_render(song)))
    assert storage.video is None


@pytest.mark.parametrize(
    "title", ["", "x" * 300, "word " * 60, "Dawn\nDusk\t\x00", "Björk Ålesund Łódź Дом", "夜🎵"]
)
def test_any_title_can_be_drawn(title):
    file = io.BytesIO()
    draw_card(file, title, title, title, 1, 50)
    image = Image.open(file)
    assert (image.format, image.size) == ("PNG", (WIDTH, HEIGHT))


def test_a_file_that_changes_format_half_way_does_not_upset_the_others(
    new_render, run, storage, tone, tmp_path
):
    plain = ["-write_xing", "0"]
    joined = tone("mp3", "-6dB", 6, "-ac", "2", "-ar", "44100", *plain)
    joined += tone("mp3", "-6dB", 6, "-ac", "1", "-ar", "48000", *plain)
    song = ("mp3", tone("mp3", "-6dB", 6), 0.0, 6_000)
    job = run(new_render(song, ("mp3", joined, 0.0, 12_000), song))
    assert job.status == "PENDING_REVIEW", problem(job)
    path = tmp_path / "video.mp4"
    path.write_bytes(storage.video)
    levels = [loudness(path, start, 3) for start in (1, 7, 13.5, 19)]
    assert max(levels) - min(levels) < 4, levels  # no part is silent or missing


def test_surround_sound_ends_up_as_loud_as_stereo(new_render, run, storage, tone, tmp_path):
    options = ["-af", "pan=5.1|c0=c0|c1=c0|c2=c0|c3=c0|c4=c0|c5=c0"]
    songs = []
    for data in (tone("flac", "-14dB", 6, *options), tone("flac", "-14dB", 6)):
        file = io.BytesIO(data)
        with tempfile.TemporaryFile() as real:
            real.write(file.read())
            measured = ffmpeg.measure(real, TYPES["flac"], 6_000, ffmpeg="ffmpeg", timeout=60)
        gain = level_gain_db(measured.loudness_lufs, measured.true_peak_dbtp)
        songs.append(("flac", data, gain, 6_000))
    assert run(new_render(*songs)).status == "PENDING_REVIEW"
    path = tmp_path / "video.mp4"
    path.write_bytes(storage.video)
    assert loudness(path, 1, 3) == pytest.approx(loudness(path, 7, 3), abs=1.5)


def test_an_interrupted_render_is_tried_again(new_render, run, tone, monkeypatch, tmp_path):
    script = tmp_path / "ffmpeg"
    script.write_text("#!/bin/sh\nexit 255\n")  # what FFmpeg answers after Ctrl-C
    script.chmod(0o755)
    job_id = new_render(("wav", tone(), 0.0, 6_000))
    monkeypatch.setattr(settings, "ffmpeg_path", str(script))
    assert run(job_id).status == "PROCESSING"  # not FAILED: the next sweep tries again


# ---------- background pictures (ADR-0029) ----------
def _picture(colour, kind="PNG", size=(1600, 1200), mode="RGB", **options) -> bytes:
    out = io.BytesIO()
    Image.new(mode, size, colour).save(out, kind, **options)
    return out.getvalue()


@pytest.fixture
def add_picture(sessions, storage):
    def _add(job_id, data, status="APPROVED") -> int:
        with sessions.begin() as db:
            request = db.scalar(select(RenderRequest).where(RenderRequest.job_id == job_id))
            row = PlaylistBackground(
                workspace_id=request.workspace_id,
                playlist_id=request.playlist_id,
                storage_path=f"backgrounds/{uuid.uuid4()}.png",
                file_name="a.png",
                content_type="image/png",
                size_bytes=len(data),
                sha256=hashlib.sha256(data).hexdigest(),
                width=1600,
                height=1200,
                basis="OWNED",
                source_ref="mine",
                use_confirmed=True,
                status=status,
                added_by="user@example.com",
                added_by_id=uuid.uuid4(),
            )
            db.add(row)
            db.flush()
            storage.files["/picture"] = data
            link = "https://storage.test/picture?token=secret-read"
            request.links = {**request.links, "background": link}
            request.background_id = row.id
            return row.id

    return _add


def test_the_picture_is_behind_the_titles(new_render, run, storage, tone, add_picture, tmp_path):
    job_id = new_render(("wav", tone(), 0.0, 6_000))
    add_picture(job_id, _picture("#ff0000"))
    job = run(job_id)
    assert job.status == "PENDING_REVIEW", problem(job)
    path, frame = tmp_path / "video.mp4", tmp_path / "frame.png"
    path.write_bytes(storage.video)
    command = ["ffmpeg", "-v", "error", "-ss", "3", "-i", str(path), "-frames:v", "1", str(frame)]
    subprocess.run(command, check=True)
    red, green, blue = Image.open(frame).convert("RGB").getpixel((WIDTH - 5, 5))
    assert 100 < red < 150 and max(green, blue) < 30  # the picture, half as bright


def test_a_picture_refused_before_or_during_the_work_stops_it(
    new_render, run, storage, tone, add_picture, sessions
):
    song = ("wav", tone(), 0.0, 6_000)
    early = new_render(song)
    add_picture(early, _picture("red"), status="REJECTED")
    assert "picture was rejected or removed" in problem(run(early))

    late = new_render(song)
    picture_id = add_picture(late, _picture("red"))

    def remove():
        with sessions.begin() as db:
            db.get(PlaylistBackground, picture_id).removed_at = utc_now()

    storage.on_download = remove
    assert "picture was rejected or removed" in problem(run(late))
    assert storage.video is None


def test_a_picture_that_is_not_the_reviewed_one_is_refused(
    new_render, run, storage, tone, add_picture
):
    job_id = new_render(("wav", tone(), 0.0, 6_000))
    add_picture(job_id, _picture("red"))
    storage.files["/picture"] = _picture("blue")
    assert "not the one that was uploaded" in problem(run(job_id))
    del storage.files["/picture"]
    other = new_render(("wav", tone(), 0.0, 6_000))
    add_picture(other, b"not a picture")
    assert "picture could not be read" in problem(run(other))


@pytest.mark.parametrize(
    "data, expected",
    [
        (_picture((255, 0, 0, 0), mode="RGBA"), (6, 5, 12)),  # see-through: the plain colour
        (_picture("white", size=(6000, 4000)), (127, 127, 127)),
        (_picture(1, mode="1"), (127, 127, 127)),
        (_picture("white", "JPEG", mode="CMYK"), None),
        (_picture("white", mode="P"), None),
    ],
)
def test_any_kind_of_picture_can_be_drawn_on(data, expected):
    background = picture_background(io.BytesIO(data))
    assert (background.size, background.mode) == ((WIDTH, HEIGHT), "RGB")
    if expected:
        assert background.getpixel((5, 5)) == pytest.approx(expected, abs=2)
    draw_card(io.BytesIO(), "Night", "Title", None, 1, 1, background)


def test_a_photo_with_extra_pictures_inside_shows_the_first():
    out = io.BytesIO()
    others = [Image.new("RGB", (1600, 1200), "black")]
    Image.new("RGB", (1600, 1200), "white").save(out, "MPO", save_all=True, append_images=others)
    assert picture_background(out).getpixel((5, 5)) == pytest.approx((127, 127, 127), abs=2)


def test_a_photo_taken_upright_is_turned(tmp_path):
    photo = Image.new("RGB", (1600, 1200), "black")
    photo.paste("white", (0, 0, 800, 1200))  # left half white
    exif = Image.Exif()
    exif[0x0112] = 3  # upside down
    out = io.BytesIO()
    photo.save(out, "JPEG", exif=exif)
    background = picture_background(out)
    left, right = (background.getpixel((x, 5))[0] for x in (5, WIDTH - 5))
    assert left < 10 and right > 100
