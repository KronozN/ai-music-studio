"""Background pictures: upload checks, the review, and erasing them again (ADR-0029)."""

import io

import pytest
from PIL import Image
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from test_renders import _ask, _ready, _saved, _worker, _worker_done

from app.services import renders
from app.services.images import ImageFileError, check_image

API = "/api/v1"


def picture(colour="red", size=(1280, 720), kind="PNG", mode="RGB", **options) -> bytes:
    out = io.BytesIO()
    Image.new(mode, size, colour).save(out, kind, **options)
    return out.getvalue()


def _add(client, playlist_id, data=None, **fields):
    form = {"basis": "OWNED", "source_ref": "My own photo", "use_confirmed": "true", **fields}
    return client.post(
        f"{API}/playlists/{playlist_id}/backgrounds",
        data=form,
        files={"file": ("../sea.png", data or picture(), "text/html")},
    )


def _decide(client, playlist_id, picture_id, decision="APPROVED", comments=None):
    return client.post(
        f"{API}/playlists/{playlist_id}/backgrounds/{picture_id}/decision",
        json={"decision": decision, "comments": comments},
    )


def _approved(client, playlist_id, data=None) -> int:
    added = _add(client, playlist_id, data)
    assert added.status_code == 201, added.text
    picture_id = added.json()["current"]["id"]
    assert _decide(client, playlist_id, picture_id).status_code == 200
    return picture_id


def _remove(client, playlist_id, picture_id):
    return client.post(f"{API}/playlists/{playlist_id}/backgrounds/{picture_id}/remove")


def _blockers(client, playlist_id) -> str:
    ready = client.get(f"{API}/playlists/{playlist_id}/render-readiness").json()
    return " ".join(b["reason"] for b in ready["blockers"])


# ---------- the file ----------
def test_pictures_are_measured_from_their_content():
    checked = check_image("a.png", picture(kind="JPEG", size=(1920, 1080)))
    assert (checked.content_type, checked.width, checked.height) == ("image/jpeg", 1920, 1080)
    exif = Image.Exif()
    exif[0x0112] = 6  # taken with the phone upright
    turned = check_image("a.jpg", picture(kind="JPEG", size=(720, 1280), exif=exif))
    assert (turned.width, turned.height) == (1280, 720)


def _several(kind) -> bytes:
    first, *others = [Image.new("RGB", (1280, 720), c) for c in ("red", "blue", "green")]
    out = io.BytesIO()
    first.save(out, kind, save_all=True, append_images=others)
    return out.getvalue()


def test_a_phone_photo_with_extra_pictures_inside_is_a_jpeg():
    data = _several("MPO")
    assert Image.open(io.BytesIO(data)).format == "MPO"
    assert check_image("a.jpg", data).content_type == "image/jpeg"


@pytest.mark.parametrize(
    "data, message",
    [
        (b"", "empty"),
        (b"<svg></svg>", "Only undamaged"),
        (picture(kind="GIF"), "Only undamaged"),
        (picture(kind="JPEG")[:-400], "Only undamaged"),
        (picture(size=(1279, 720)), "at least 1280 x 720"),
        (picture(size=(8000, 5001), colour=0, mode="1"), "40 megapixels"),
        (picture(size=(20000, 10000), colour=0, mode="1"), "40 megapixels"),
        (picture(colour=0, mode="I;16"), "8 bits"),
        (_several("PNG"), "Animated"),
        (b"\x89PNG\r\n\x1a\n" + bytes(10 * 1024 * 1024), "larger than 10 MB"),
    ],
)
def test_unusable_pictures_are_refused(data, message):
    with pytest.raises(ImageFileError, match=message):
        check_image("a.png", data)


# ---------- adding and reviewing ----------
def test_a_picture_is_stored_privately_and_waits_for_review(client, engine, media):
    playlist_id, _ = _ready(client, engine)
    before = set(media.objects)
    body = _add(client, playlist_id, attribution_text="  ").json()
    current = body["current"]
    assert (current["status"], current["file_name"]) == ("PENDING_REVIEW", "sea.png")
    assert current["attribution_text"] is None
    assert [e["event"] for e in current["events"]] == ["ADDED"]
    (path,) = set(media.objects) - before
    assert path.startswith("backgrounds/") and "storage_path" not in current
    assert "has not been approved" in _blockers(client, playlist_id)
    assert _ask(client, playlist_id).status_code == 409

    decided = _decide(client, playlist_id, current["id"]).json()["current"]
    assert decided["events"][-1]["self_approved"] is True  # the only member may
    assert _blockers(client, playlist_id) == ""

    got = client.get(f"{API}/playlists/{playlist_id}/backgrounds/{current['id']}/file")
    assert (got.content, got.headers["content-type"]) == (picture(), "image/png")
    assert got.headers["x-content-type-options"] == "nosniff"


@pytest.mark.parametrize(
    "fields",
    [
        {"use_confirmed": "false"},
        {"basis": "UNKNOWN"},
        {"source_ref": "   "},
        {"source_ref": "javascript:alert(1)"},
    ],
)
def test_the_rights_must_be_stated(client, engine, media, fields):
    playlist_id, _ = _ready(client, engine)
    before = set(media.objects)
    assert _add(client, playlist_id, **fields).status_code == 422
    assert set(media.objects) == before


def test_a_failed_upload_saves_nothing(client, engine, media):
    playlist_id, _ = _ready(client, engine)
    media.fail_put = True
    assert _add(client, playlist_id).status_code == 503
    overview = client.get(f"{API}/playlists/{playlist_id}/backgrounds").json()
    assert overview == {"current": None, "earlier": []}


def test_someone_else_must_approve_when_there_are_others(client, engine, add_member):
    playlist_id, _ = _ready(client, engine)
    reviewer = add_member("REVIEWER")
    picture_id = _add(client, playlist_id).json()["current"]["id"]
    assert _decide(client, playlist_id, picture_id).status_code == 403
    assert _add(reviewer, playlist_id).status_code == 403
    assert _remove(add_member("VIEWER"), playlist_id, picture_id).status_code == 403
    assert _decide(reviewer, playlist_id, picture_id).status_code == 200
    assert _remove(reviewer, playlist_id, picture_id).status_code == 200  # the safe direction


def test_decisions_need_a_reason_and_the_current_picture(client, engine):
    playlist_id, _ = _ready(client, engine)
    first = _add(client, playlist_id).json()["current"]["id"]
    assert _decide(client, playlist_id, first, "REJECTED", " ").status_code == 422
    second = _add(client, playlist_id, picture("blue")).json()
    assert [p["id"] for p in second["earlier"]] == [first]
    assert _decide(client, playlist_id, first).status_code == 409  # replaced meanwhile

    second_id = second["current"]["id"]
    assert _decide(client, playlist_id, second_id, "REJECTED", "Blurry").status_code == 200
    assert _decide(client, playlist_id, second_id).status_code == 409  # a refusal is final
    assert "was rejected" in _blockers(client, playlist_id)


def test_other_workspaces_see_nothing(client, make_client, engine):
    playlist_id, _ = _ready(client, engine)
    picture_id = _approved(client, playlist_id)
    intruder = make_client()
    base = f"{API}/playlists/{playlist_id}/backgrounds"
    attempts = [
        intruder.get(base),
        _add(intruder, playlist_id),
        intruder.get(f"{base}/{picture_id}/file"),
        _decide(intruder, playlist_id, picture_id, "REJECTED", "x"),
        _remove(intruder, playlist_id, picture_id),
    ]
    assert [r.status_code for r in attempts] == [404] * 5
    other, _ = _ready(client, engine)  # the same workspace, but not this playlist's picture
    assert client.get(f"{API}/playlists/{other}/backgrounds/{picture_id}/file").status_code == 404


def test_the_history_cannot_be_changed(client, engine):
    playlist_id, _ = _ready(client, engine)
    _add(client, playlist_id)
    with pytest.raises(DBAPIError, match="append-only"), engine.begin() as conn:
        conn.execute(text("delete from playlist_background_events"))


def test_the_database_refuses_an_empty_source(client, engine):
    playlist_id, _ = _ready(client, engine)
    _add(client, playlist_id)
    with pytest.raises(DBAPIError, match="source_chk"), engine.begin() as conn:
        conn.execute(text("update playlist_backgrounds set source_ref = ' '"))


# ---------- in videos ----------
def test_a_preview_records_its_picture(client, engine):
    playlist_id, _ = _ready(client, engine)
    picture_id = _approved(client, playlist_id)
    response = _ask(client, playlist_id)
    assert response.status_code == 202, response.text
    assert response.json()["background_id"] == picture_id
    assert "token" not in response.text
    assert "backgrounds/" in _saved(engine).links["background"]


def test_another_picture_makes_another_video_but_only_here(client, engine, media):
    playlist_id, _ = _ready(client, engine)
    _ask(client, playlist_id)
    _worker(engine, media)
    _worker_done(engine)
    assert _ask(client, playlist_id).status_code == 409
    _approved(client, playlist_id)
    assert _ask(client, playlist_id).status_code == 202
    _worker(engine, media)
    _worker_done(engine)
    _approved(client, playlist_id)  # the same file again is not another picture
    assert _ask(client, playlist_id).status_code == 409

    copy, _ = _ready(client, engine)  # the same recording in another playlist
    _approved(client, copy, picture("blue"))
    assert _ask(client, copy).status_code == 409


def test_a_picture_that_changes_while_the_links_are_made_is_noticed(
    client, engine, media, monkeypatch
):
    playlist_id, _ = _ready(client, engine)
    _approved(client, playlist_id)
    sign = media.signed_upload_url

    def replaced_meanwhile(path):
        monkeypatch.setattr(media, "signed_upload_url", sign)
        _approved(client, playlist_id, picture("blue"))
        return sign(path)

    monkeypatch.setattr(media, "signed_upload_url", replaced_meanwhile)
    assert _ask(client, playlist_id).status_code == 409
    assert _saved(engine) is None


@pytest.mark.parametrize("refuse", ["reject", "remove"])
def test_a_picture_refused_while_the_links_are_made_is_noticed(
    client, engine, media, monkeypatch, refuse
):
    playlist_id, _ = _ready(client, engine)
    picture_id = _approved(client, playlist_id)
    sign = media.signed_upload_url

    def refused_meanwhile(path):
        if refuse == "reject":
            done = _decide(client, playlist_id, picture_id, "REJECTED", "Claimed")
        else:
            done = _remove(client, playlist_id, picture_id)
        assert done.status_code == 200
        return sign(path)

    monkeypatch.setattr(media, "signed_upload_url", refused_meanwhile)
    assert _ask(client, playlist_id).status_code == 409
    assert _saved(engine) is None


def test_withdrawing_the_approval_hides_the_video(client, engine, media):
    playlist_id, _ = _ready(client, engine)
    picture_id = _approved(client, playlist_id)
    _ask(client, playlist_id)
    video = _worker(engine, media)
    assert client.get(video).status_code == 200
    _add(client, playlist_id, picture("blue"))
    assert client.get(video).status_code == 200  # a replacement says nothing about the old one
    rejected = _decide(client, playlist_id, picture_id, "REJECTED", "Claimed").json()
    assert rejected["earlier"][0]["events"][-1]["event"] == "REVOKED"
    assert client.get(video).status_code == 409


def test_removing_a_picture_erases_it_and_its_videos(client, engine, media):
    playlist_id, _ = _ready(client, engine)
    _ask(client, playlist_id)
    plain = _worker(engine, media)
    _worker_done(engine)
    picture_id = _approved(client, playlist_id)
    _ask(client, playlist_id)
    video = _worker(engine, media)
    _worker_done(engine)
    assert _remove(client, playlist_id, picture_id).json() == {"current": None, "earlier": []}
    assert not [p for p in media.objects if p.startswith("backgrounds/")]
    assert client.get(video).status_code == 409
    assert client.get(plain).status_code == 200
    assert _blockers(client, playlist_id) == ""  # back to the plain background
    assert _decide(client, playlist_id, picture_id, "REJECTED", "x").status_code == 409


def test_an_erasure_that_failed_can_be_finished(client, engine, media, monkeypatch):
    playlist_id, _ = _ready(client, engine)
    old = _approved(client, playlist_id)
    picture_id = _approved(client, playlist_id, picture("blue"))
    with monkeypatch.context() as patch:
        patch.setattr(renders, "erase_with_background", lambda *args: False)
        body = _remove(client, playlist_id, picture_id).json()
    assert body["current"] is None  # the earlier picture does not come back by itself
    assert [p["id"] for p in body["earlier"]] == [picture_id, old]
    url = f"{API}/playlists/{playlist_id}/backgrounds/{picture_id}/file"
    assert client.get(url).status_code == 404
    body = _remove(client, playlist_id, picture_id).json()
    assert [p["id"] for p in body["earlier"]] == [old]
