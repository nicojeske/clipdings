"""Who was recording: `recorder_id` on the token upload routes, and the Recorder that follows from it."""
import io

import pytest

from conftest import clip_context

PERSONS = "/api/admin/persons"
NO_NUMBER = ["alice", "1.5", "1_000", "0x1"]


@pytest.fixture
def member_id(admin_client, user_client):
    users = admin_client.get("/api/admin/users").get_json()["users"]
    return next(u["id"] for u in users if u["username"] == "member")


@pytest.fixture
def auth(user_client):
    """The upload token of the account "member"."""
    token = user_client.post("/api/account/upload-tokens", json={"name": "t"}).get_json()["token"]
    return {"Authorization": f"Bearer {token['secret']}"}


@pytest.fixture
def send_plain(client, auth):
    def send(clip, **fields):
        return client.post("/api/upload/token", headers=auth, content_type="multipart/form-data",
                           data={"file": (io.BytesIO(clip.read_bytes()), clip.name), **fields})
    return send


@pytest.fixture
def send_chunk(client, auth):
    def send(clip, part, **fields):
        data = clip.read_bytes()
        half = len(data) // 2
        blob = data[:half] if part == 1 else data[half:]
        return client.post("/api/upload/token/chunked", headers=auth, content_type="multipart/form-data",
                           data={"blob": (io.BytesIO(blob), "b"), "chunkPart": str(part), "totalChunks": "2",
                                 "checkSum": "abc", "fileName": clip.name, "fileSize": str(len(data)), **fields})
    return send


@pytest.fixture(params=["plain", "chunked"])
def send(request, send_plain, send_chunk):
    """send(clip, **fields) -> the answer to the whole upload, on either route. In chunks only the
    request that completes the file carries the fields."""
    if request.param == "plain":
        return send_plain

    def in_chunks(clip, **fields):
        assert send_chunk(clip, 1).status_code == 202
        return send_chunk(clip, 2, **fields)
    return in_chunks


def uploaded(resp):
    assert resp.status_code == 201, resp.get_data(as_text=True)
    return resp.get_json()["video_id"]


def recorder(client, video_id):
    named = clip_context(client, video_id)["clip"]["recorder"]
    return named and named["name"]


def link(client, person, user_id):
    assert client.put(f"{PERSONS}/{person['tag']}", json={"user_id": user_id}).status_code == 200


def files_in(app):
    return [p for p in app.config["PATHS"]["video"].rglob("*") if p.is_file()]


# --- the rules, on a Clip with Tracks --------------------------------------------------------

def test_the_upload_names_the_recorder(admin_client, send, make_tracks_clip, person, member_id):
    alice, bob = person("alice"), person("bob")
    link(admin_client, alice, member_id)
    vid = uploaded(send(make_tracks_clip(), recorder_id=str(bob["id"])))
    clip = clip_context(admin_client, vid)["clip"]
    assert clip["recorder"] == {"id": bob["id"], "name": "bob"}
    assert clip["tags"] == []


@pytest.mark.parametrize("fields", [{}, {"recorder_id": ""}, {"recorder_id": "  "}])
def test_an_upload_that_names_nobody_falls_back_to_the_account(admin_client, send, make_tracks_clip, person,
                                                               member_id, fields):
    link(admin_client, person("alice"), member_id)
    assert recorder(admin_client, uploaded(send(make_tracks_clip(), **fields))) == "alice"


def test_a_shared_account_leaves_the_recorder_unknown_until_it_is_linked(admin_client, send, make_tracks_clip, person,
                                                                         member_id):
    alice = person("alice")
    vid = uploaded(send(make_tracks_clip()))
    assert recorder(admin_client, vid) is None
    link(admin_client, alice, member_id)
    assert recorder(admin_client, vid) == "alice"


@pytest.mark.parametrize("gone", [f"{PERSONS}/{{}}", "/api/tags/{}"])
def test_a_named_person_deleted_later_leaves_the_recorder_unknown(admin_client, send_plain, make_tracks_clip, person,
                                                                  member_id, gone):
    link(admin_client, person("alice"), member_id)
    bob = person("bob")
    vid = uploaded(send_plain(make_tracks_clip(), recorder_id=str(bob["id"])))
    assert admin_client.delete(gone.format(bob["tag"])).status_code in (200, 204)
    assert recorder(admin_client, vid) is None
    person("carol")  # may get the freed id
    assert recorder(admin_client, vid) is None


# --- values that name nobody -----------------------------------------------------------------

@pytest.mark.parametrize("unknown", ["9999", "0", "-3", "9" * 30])
def test_an_unknown_person_is_logged_and_treated_as_not_sent(admin_client, send, make_tracks_clip, person, member_id,
                                                             log, unknown):
    link(admin_client, person("alice"), member_id)
    vid = uploaded(send(make_tracks_clip(), recorder_id=unknown))
    assert recorder(admin_client, vid) == "alice"
    assert sum("recorder_id" in r.getMessage() for r in log.records) == 1


@pytest.mark.parametrize("value", NO_NUMBER)
def test_a_value_that_is_no_number_is_refused_and_leaves_nothing(app, admin_client, send, make_tracks_clip, value):
    resp = send(make_tracks_clip(), recorder_id=value)
    assert resp.status_code == 400 and "recorder_id" in resp.get_data(as_text=True)
    assert files_in(app) == []
    assert admin_client.get("/api/videos?sort=updated_at desc").get_json()["videos"] == []


def test_a_chunked_upload_takes_the_person_from_the_completing_request(admin_client, send_chunk, make_tracks_clip,
                                                                       person):
    alice, bob = person("alice"), person("bob")
    clip = make_tracks_clip()
    assert send_chunk(clip, 1, recorder_id=str(alice["id"])).status_code == 202
    assert recorder(admin_client, uploaded(send_chunk(clip, 2, recorder_id=str(bob["id"])))) == "bob"


# --- Clips without Tracks --------------------------------------------------------------------

def test_a_clip_without_tracks_ignores_the_field(admin_client, send, make_clip, person, member_id):
    alice, bob = person("alice"), person("bob")
    vid = uploaded(send(make_clip(), recorder_id=str(bob["id"])))
    assert recorder(admin_client, vid) is None
    link(admin_client, alice, member_id)
    assert recorder(admin_client, vid) == "alice"


# --- the same file again ---------------------------------------------------------------------

def test_a_repeated_upload_does_not_change_the_recorder(admin_client, send, make_tracks_clip, person):
    alice, bob = person("alice"), person("bob")
    clip = make_tracks_clip()
    vid = uploaded(send(clip, recorder_id=str(alice["id"])))
    assert send(clip, recorder_id=str(bob["id"])).status_code == 409
    assert recorder(admin_client, vid) == "alice"


def test_the_person_goes_with_the_clip(admin_client, send_plain, make_tracks_clip, person):
    clip = make_tracks_clip()
    vid = uploaded(send_plain(clip, recorder_id=str(person("alice")["id"])))
    assert admin_client.delete(f"/api/video/delete/{vid}").status_code == 200
    assert uploaded(send_plain(clip)) == vid
    assert recorder(admin_client, vid) is None


def test_restoring_a_missing_file_keeps_the_person_unless_it_names_another(app, admin_client, send_plain,
                                                                           make_tracks_clip, person):
    alice, bob = person("alice"), person("bob")
    clip = make_tracks_clip()
    vid = uploaded(send_plain(clip, recorder_id=str(alice["id"])))
    for fields, expected in (({}, "alice"), ({"recorder_id": str(bob["id"])}, "bob")):
        for path in files_in(app):
            path.unlink()
        assert uploaded(send_plain(clip, **fields)) == vid
        assert recorder(admin_client, vid) == expected


def test_an_upload_that_was_never_indexed_leaves_no_person_behind(admin_client, send_plain, make_tracks_clip, person,
                                                                  monkeypatch):
    from types import SimpleNamespace
    from fireshare.api import upload
    clip = make_tracks_clip()
    with monkeypatch.context() as scan_fails:
        scan_fails.setattr(upload, "_run_scan_command", lambda cmd: SimpleNamespace(pid=-1, wait=lambda: 1,
                                                                                    poll=lambda: 1))
        uploaded(send_plain(clip, recorder_id=str(person("alice")["id"])))
    assert recorder(admin_client, uploaded(send_plain(clip))) is None


# --- the upload options ----------------------------------------------------------------------

def test_the_upload_options_list_the_persons_by_name(client, auth, person):
    bob, alice = person("bob"), person("Alice")
    options = client.get("/api/upload/token/options", headers=auth).get_json()
    assert options["persons"] == [{"id": alice["id"], "name": "Alice"}, {"id": bob["id"], "name": "bob"}]
