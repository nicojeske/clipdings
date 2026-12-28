"""Shared fixtures for the server suite.

- app: real Flask app on temp data/video/processed dirs and a temp SQLite DB
- client / admin_client / user_client: Flask test clients (anonymous, admin, non-admin)
- make_clip: generate a tiny ffmpeg lavfi clip (video + tone), no real footage
- make_tracks_clip: the same with Tracks, a different tone in each (see track_clips.py)
- the scan the upload routes launch as a subprocess runs in-process
  (see _run_scan_command in fireshare.api.upload)
"""
import json
import logging
import re
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

# fireshare-lib's tests load this file by its path, without this directory on theirs.
sys.path.append(str(Path(__file__).resolve().parent))
from track_clips import heard, streams_of, wait_for_silent_marks, write_tracks_clip  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[3]
MIGRATIONS = REPO_ROOT / "migrations"

_ENV_KEYS = ("DATA_DIRECTORY", "VIDEO_DIRECTORY", "PROCESSED_DIRECTORY", "IMAGE_DIRECTORY",
             "ADMIN_USERNAME", "ADMIN_PASSWORD", "ENVIRONMENT", "DOMAIN",
             "ENABLE_TRANSCODING", "DEMO_MODE", "SECRET_KEY")

ADMIN_USERNAME = "admin"
ADMIN_PASSWORD = "admin-test-password"
USER_USERNAME = "member"
USER_PASSWORD = "member-test-password"


@pytest.fixture
def app(tmp_path, monkeypatch):
    for key in _ENV_KEYS:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("DATA_DIRECTORY", str(tmp_path / "data"))
    monkeypatch.setenv("VIDEO_DIRECTORY", str(tmp_path / "videos"))
    monkeypatch.setenv("PROCESSED_DIRECTORY", str(tmp_path / "processed"))
    monkeypatch.setenv("ADMIN_USERNAME", ADMIN_USERNAME)
    monkeypatch.setenv("ADMIN_PASSWORD", ADMIN_PASSWORD)
    monkeypatch.setenv("ENVIRONMENT", "dev")

    from flask_migrate import upgrade
    from fireshare import create_app

    # Tables come from the migrations, as in production. The admin account is
    # created by create_app once they exist, so the app is built twice.
    migrating = create_app(init_schedule=False)
    with migrating.app_context():
        upgrade(directory=str(MIGRATIONS))
    app = create_app(init_schedule=False)
    app.config.update(TESTING=True)
    return app


@pytest.fixture(autouse=True)
def in_process_scan(monkeypatch):
    """The upload routes launch `fireshare scan-video` as a subprocess; run it in-process."""
    from click.testing import CliRunner
    from fireshare import cli as cli_module
    from fireshare.api import upload

    def run(cmd):
        assert cmd[:2] == ["fireshare", "scan-video"], cmd
        result = CliRunner().invoke(cli_module.cli, cmd[1:], catch_exceptions=False)
        assert result.exit_code == 0, result.output
        return SimpleNamespace(pid=-1, wait=lambda: 0, poll=lambda: 0)

    monkeypatch.setattr(upload, "_run_scan_command", run)


def _login(app, username, password):
    client = app.test_client()
    resp = client.post("/api/login", json={"username": username, "password": password})
    assert resp.status_code == 200, resp.get_data(as_text=True)
    return client


@pytest.fixture
def client(app):
    """Anonymous client."""
    return app.test_client()


@pytest.fixture
def admin_client(app):
    return _login(app, ADMIN_USERNAME, ADMIN_PASSWORD)


@pytest.fixture
def user_client(app):
    """Signed-in non-admin with the view_private and upload permissions."""
    from werkzeug.security import generate_password_hash
    from fireshare import db
    from fireshare.models import User

    with app.app_context():
        db.session.add(User(username=USER_USERNAME, admin=False,
                            password=generate_password_hash(USER_PASSWORD, method="pbkdf2:sha256"),
                            permissions=json.dumps(["view_private", "upload"])))
        db.session.commit()
    return _login(app, USER_USERNAME, USER_PASSWORD)


@pytest.fixture
def log(app, caplog):
    """caplog with the messages of Fireshare's own logger."""
    logger = logging.getLogger("fireshare")
    logger.disabled = False  # the migrations of the app fixture turn it off
    logger.addHandler(caplog.handler)
    yield caplog
    logger.removeHandler(caplog.handler)


@pytest.fixture
def make_clip(tmp_path_factory):
    """make_clip(name, duration=1.0, color="red", freq=440) -> Path of a tiny mp4 with a tone.

    Vary color/freq so two clips differ in bytes and duplicate detection lets both in.
    """
    out_dir = tmp_path_factory.mktemp("clips")

    def make(name="clip.mp4", duration=1.0, color="red", freq=440, size="160x120"):
        path = out_dir / name
        subprocess.run(
            ["ffmpeg", "-v", "error", "-y",
             "-f", "lavfi", "-i", f"color=c={color}:s={size}:r=15:d={duration}",
             "-f", "lavfi", "-i", f"sine=frequency={freq}:duration={duration}",
             "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(path)],
            check=True)
        return path

    return make


@pytest.fixture
def make_tracks_clip(tmp_path_factory):
    """make_tracks_clip(name="tracks.mp4", **options) -> Path of a tiny mp4 with Tracks; the
    options (silent, short or wrong streams) are those of `track_clips.write_tracks_clip`."""
    out_dir = tmp_path_factory.mktemp("track-clips")

    def make(name="tracks.mp4", **options):
        return write_tracks_clip(out_dir / name, **options)

    return make


@pytest.fixture(autouse=True)
def no_measuring_left():
    """The background measuring of Tracks ends with its test, and forgets which Clips failed:
    generated clips have the same id in every test."""
    from fireshare import tracks
    yield
    wait_for_silent_marks()
    tracks._failed.clear()


def mai_reply(reply, diarize=True):
    """`reply` ({"words": [{text, start, end, speaker_id, type}]}) as MAI-Transcribe answers it."""
    words = [{"word": w["text"], "start": w["start"], "end": w["end"],
              **({"speaker": int(w["speaker_id"].split("_")[1])} if diarize else {})}
             for w in reply["words"] if w.get("type", "word") == "word"]
    return {"text": " ".join(w["word"] for w in words), "language": reply.get("language_code"), "words": words}


def scribe_reply(reply, confidence=1.0):
    """The same `reply` as Scribe answers it through OpenRouter: it hears the same words, and
    the audio events too."""
    words = [{"word": w["text"], "start": w["start"], "end": w["end"], "speaker": 0, "confidence": confidence,
              **({"type": "audio_event"} if w.get("type") == "audio_event" else {})} for w in reply["words"]]
    return {"text": " ".join(w["word"] for w in words), "language": "deu", "words": words}


class FakeScribeClient:
    """Stands in for OpenRouter's speech-to-text: records the requests. `reply` is what was
    said; both models hear it, unless `scribe` (a whole Scribe reply) or `scribe_error` say
    otherwise. `calls` are the MAI requests, `scribe_calls` the Scribe ones.

    `on("mic")` and `on("voice")` say the same for one Track of a Clip: once either was asked
    for, the client listens to the audio, answers with what was said on the Track whose tone it
    hears, and notes in its own `calls` what it `heard` and the `audio` it got."""

    def __init__(self):
        self.calls, self.scribe_calls, self.tracks = [], [], {}
        self.error = self.scribe = self.scribe_error = None
        self.reply = {"language_code": "deu", "words": [
            {"text": "hallo", "type": "word", "start": 0.1, "end": 0.4, "speaker_id": "speaker_0"}]}

    def on(self, track):
        return self.tracks.setdefault(track, FakeScribeClient())

    def transcribe(self, model, audio_path, keyterms, diarize=True):
        from fireshare.enrichment.steps import scribe
        mai, said = model == scribe.MAI, self
        call = {"keyterms": list(keyterms), "audio_exists": Path(audio_path).exists(),
                "audio_suffix": Path(audio_path).suffix, "diarize": diarize}
        if self.tracks:
            [stream], [call["heard"]] = streams_of(audio_path), heard(audio_path)
            call["audio"] = (stream["codec_name"], int(stream["sample_rate"]), stream["channels"])
            said = self.tracks.get(call["heard"], self)
        (self.calls if mai else self.scribe_calls).append(call)
        if error := said.error if mai else said.scribe_error:
            raise RuntimeError(error)
        if "words" not in said.reply:
            return said.reply
        return mai_reply(said.reply, diarize) if mai else said.scribe or scribe_reply(said.reply)


@pytest.fixture(autouse=True)
def scribe_client():
    """Never call OpenRouter from tests: the scribe adapter gets a fake client."""
    from fireshare.enrichment.steps import scribe
    original = scribe.ADAPTER.client
    scribe.ADAPTER.client = FakeScribeClient()
    yield scribe.ADAPTER.client
    scribe.ADAPTER.client = original


class FakeEmbedder:
    """Stands in for the ECAPA model: `vectors` maps Scribe label -> embedding (default per label)."""

    def __init__(self):
        self.vectors = {}
        self.calls = []

    def embed(self, wav_path, spans_by_label):
        self.calls.append({"wav_path": str(wav_path), "labels": sorted(spans_by_label), "wav_exists": Path(wav_path).exists(),
                           "spans": {k: list(v) for k, v in spans_by_label.items()}})
        return {label: list(self.vectors.get(label, [1.0, 0.1 * (i + 1), 0.0, 0.0]))
                for i, label in enumerate(sorted(spans_by_label))}


@pytest.fixture(autouse=True)
def embedder():
    """Never load SpeechBrain in tests: the embed adapter gets a fake embedder."""
    from fireshare.enrichment.steps import embed
    original = embed.ADAPTER.embedder
    embed.ADAPTER.embedder = FakeEmbedder()
    yield embed.ADAPTER.embedder
    embed.ADAPTER.embedder = original


def gemini_reply(payload):
    """Wrap a dict as an OpenRouter chat-completion reply."""
    import json
    return {"choices": [{"message": {"content": json.dumps(payload)}, "finish_reason": "stop"}]}


class FakeGeminiClient:
    """Stands in for OpenRouter/Gemini: records the prompt, returns a scriptable reply."""

    def __init__(self):
        self.calls = []
        self.error = None
        self.reply = gemini_reply({
            "summary": "Ana wins the round.", "visual_summary": "A car scores.",
            "visual_events": [{"t": 0.5, "type": "win", "desc": "goal"}],
            "key_moment": {"setup_start": 0.0, "payoff": 0.5, "reaction_end": 0.9},
            "hud": "score 1-0", "audio_cues": [{"t": 0.6, "kind": "cheer", "desc": "cheering"}]})

    def complete(self, proxy_path, prompt):
        self.calls.append({"prompt": prompt, "proxy_exists": Path(proxy_path).exists()})
        if self.error:
            raise RuntimeError(self.error)
        return self.reply


@pytest.fixture(autouse=True)
def gemini_client():
    """Never call OpenRouter from tests: the gemini adapter gets a fake client."""
    from fireshare.enrichment.steps import gemini
    original = gemini.ADAPTER.client
    gemini.ADAPTER.client = FakeGeminiClient()
    yield gemini.ADAPTER.client
    gemini.ADAPTER.client = original


# --- shared helpers and fixtures for the enrichment, speaker and library tests ----------

CLIP_CONTEXT_URL = "/api/library/clips/{}/context"

# Two Speakers, two seconds of speech each (Scribe words)
TWO = [
    {"text": "eins", "type": "word", "start": 0.0, "end": 1.0, "speaker_id": "speaker_0"},
    {"text": "zwei", "type": "word", "start": 1.0, "end": 2.0, "speaker_id": "speaker_0"},
    {"text": "drei", "type": "word", "start": 2.0, "end": 3.0, "speaker_id": "speaker_1"},
    {"text": "vier", "type": "word", "start": 3.0, "end": 4.0, "speaker_id": "speaker_1"},
]


def clip_context(client, video_id):
    return client.get(CLIP_CONTEXT_URL.format(video_id)).get_json()


def run_enrichment(app):
    """Run every claimable Enrichment step to completion, ignoring retry backoff."""
    from fireshare.enrichment import runner
    with app.app_context():
        return runner.run_until_idle(ignore_backoff=True)


def mark_reviewed(app, client, video_id):
    """Mark a Clip reviewed (releasing its gemini step) and run what that released."""
    assert client.put(f"/api/clips/{video_id}/reviewed").status_code == 200
    run_enrichment(app)


def bearer(raw):
    return {"Authorization": f"Bearer {raw}"}


@pytest.fixture
def enrichment_keys(monkeypatch):
    """Turn Enrichment on. Request it BEFORE the clip is uploaded."""
    monkeypatch.setenv("OPENROUTER_API_KEY", "y")


@pytest.fixture
def upload_clip(admin_client, make_clip):
    """upload_clip(title="clip") -> video_id of a freshly generated clip uploaded by the admin."""
    counter = iter(range(1000))

    def upload(title="clip"):
        n = next(counter)
        clip = make_clip(f"{title}.mp4", duration=1.0, color=["red", "blue", "green", "yellow", "white"][n % 5],
                         freq=300 + 50 * n)
        with clip.open("rb") as f:
            assert admin_client.post("/api/upload", data={"file": (f, f"{title}.mp4")},
                                     content_type="multipart/form-data").status_code == 201
        videos = admin_client.get("/api/videos?sort=updated_at desc").get_json()["videos"]
        return next(v["video_id"] for v in videos if v["info"]["title"] == title)

    return upload


@pytest.fixture
def fake_ebur128(app):
    """Swap the ebur128 adapter for a scriptable fake (`.calls`, `.fail`); restored afterwards."""
    from fireshare.enrichment import registry
    from fireshare.enrichment.providers import Adapter
    original = registry.get("ebur128").adapter

    class Fake(Adapter):
        provider, model, prompt_version = "fake", "fake-1", "7"
        calls = 0
        fail = False

        def run(self, inp):
            self.calls += 1
            if self.fail:
                raise RuntimeError("boom")
            return "raw-response", {"jumps": [{"t": 1.5, "direction": "up", "delta_lu": 12.0}]}

    adapter = Fake()
    registry.set_adapter("ebur128", adapter)
    yield adapter
    registry.set_adapter("ebur128", original)


@pytest.fixture(autouse=True)
def fresh_token_throttle():
    from fireshare.library_api import tokens
    tokens._failures.clear()
    yield
    tokens._failures.clear()


@pytest.fixture
def mint(admin_client):
    """mint(name="desktop") -> the new read-only API token (dict with the one-time `secret`)."""
    def _mint(name="desktop"):
        resp = admin_client.post("/api/admin/api-tokens", json={"name": name})
        assert resp.status_code == 201
        return resp.get_json()["token"]
    return _mint


@pytest.fixture
def person(admin_client):
    """person(name) -> {"tag": tag id, "id": person id}: a tag marked as a Person."""
    def make(name):
        tag = admin_client.post("/api/tags", json={"name": name}).get_json()["id"]
        assert admin_client.put(f"/api/admin/persons/{tag}", json={}).status_code == 200
        pid = next(p["id"] for p in admin_client.get("/api/admin/persons").get_json() if p["name"] == name)
        return {"tag": tag, "id": pid}
    return make


@pytest.fixture
def enriched(app, upload_clip, enrichment_keys, scribe_client, embedder):
    """enriched(title, words, vectors) -> video_id with scribe and embed done."""
    def make(title, words, vectors):
        scribe_client.reply = {"language_code": "deu", "words": words}
        embedder.vectors = vectors
        vid = upload_clip(title)
        run_enrichment(app)
        return vid
    return make


def speakers_of(client, video_id):
    """{label: view} of a Clip's Speakers as Clip Context shows them."""
    return {s["label"]: s for s in clip_context(client, video_id)["transcript"]["speakers"]}


def confirm_speaker(client, video_id, label, person_id):
    return client.put(f"/api/clips/{video_id}/speakers/{label}", json={"person_id": person_id})


def teach(client, video_id, label, person_id):
    """Name a Speaker on an uncorrected Clip and Mark the Clip reviewed: the Person's Voice
    Profile learns from it (naming alone writes no voice sample)."""
    assert confirm_speaker(client, video_id, label, person_id).status_code == 200
    assert client.put(f"/api/clips/{video_id}/reviewed").status_code == 200


@pytest.fixture
def add_lore(admin_client):
    """add_lore(kind, name, **parts) -> the new Lore Entry, written by the admin."""
    def add(kind, name, **parts):
        resp = admin_client.post("/api/admin/group-lore/entries", json={"kind": kind, "name": name, **parts})
        assert resp.status_code == 201, resp.get_data(as_text=True)
        return resp.get_json()
    return add


@pytest.fixture
def cite(app):
    """cite(entry, video_id, quote, time=None, source="speech", later=False): the entry lists the
    Clip, as if accepted with it, or (`later`) added by the lore agent afterwards."""
    def _cite(entry, video_id, quote="a quote", time=None, source="speech", later=False):
        from fireshare import db
        from fireshare.group_lore import service
        with app.app_context():
            service.add_clip(service.get_entry(entry["id"]), video_id,
                             [{"quote": quote, "source": source, "time": time}], later=later)
            db.session.commit()
    return _cite


@pytest.fixture
def cite_words(app):
    """cite_words(entry, text, origin, **fields): the entry rests on a human's words."""
    def _cite(entry, text, **fields):
        from fireshare import db
        from fireshare.group_lore import service
        with app.app_context():
            service.add_words(service.get_entry(entry["id"]), {
                "text": text, "compilation": None, "written_at": None, "video_id": None, **fields})
            db.session.commit()
    return _cite


@pytest.fixture
def lore_clip(app):
    """lore_clip(title, said="", night=1, summary=None, reviewed=None, uploaded=False) -> video_id
    of a Clip in the library, without a video file. `said`: its Transcript, one word per second,
    or {speaker: [(word, start)]} (a word lasts a second, or until the Speaker's next one); `night`: recorded on the evening of that day of May 2026
    (`uploaded`: nobody knows when it was recorded, it was uploaded then); `reviewed`: marked
    reviewed at this naive UTC datetime."""
    from datetime import datetime
    counter = iter(range(1, 1000))

    def make(title, said="", night=1, summary=None, reviewed=None, uploaded=False):
        from fireshare import db
        from fireshare.enrichment.models import EnrichmentStep
        from fireshare.models import Video, VideoInfo
        from fireshare.review import Review
        video_id = f"{next(counter):032x}"
        evening = night if isinstance(night, datetime) else datetime(2026, 5, night, 19)
        spoken = said if isinstance(said, dict) else {"speaker_0": [(w, float(i)) for i, w in enumerate(said.split())]}
        words = sorted(({"text": w, "start": at, "end": min([at + 1.0, *(n for _, n in line if n > at)]), "speaker": s}
                        for s, line in spoken.items() for w, at in line), key=lambda w: w["start"])
        with app.app_context():
            db.session.add(Video(video_id=video_id, extension=".mp4", path=f"clips/{video_id}.mp4", available=True,
                                 created_at=evening, updated_at=evening, recorded_at=None if uploaded else evening))
            db.session.add(VideoInfo(video_id=video_id, title=title, duration=60.0, private=False))
            db.session.add(EnrichmentStep(video_id=video_id, step="scribe", status="done", output={
                "language": "de", "speakers": sorted(spoken), "turns": [], "words": words, "laughter": []}))
            if summary:
                db.session.add(EnrichmentStep(video_id=video_id, step="gemini", status="done",
                                              output={"summary": summary, "visual_summary": ""}))
            if reviewed:
                db.session.add(Review(video_id=video_id, state="reviewed", at=reviewed))
            db.session.commit()
        return video_id
    return make


class LoreAgent:
    """The desktop's side of Lore Suggestions: calls with the API token of an admin."""

    def __init__(self, client, secret):
        self.client, self.headers, self.runs = client, bearer(secret), iter(range(1, 1000))

    def post(self, url, body):
        resp = self.client.post(url, json=body, headers=self.headers)
        assert resp.status_code == 200, resp.get_data(as_text=True)
        return resp.get_json()

    def send(self, *items, run=None, trial=False):
        """Send the items as one run -> the answer to each. A trial goes first and must give the
        same answers, except for the ids of suggestions that this very send makes."""
        body = {"run": run or f"run-{next(self.runs)}", "items": list(items)}
        tried = self.post("/api/lore/runs", {**body, "trial": True})["items"]
        if trial:
            return tried
        before = {s["id"] for s in self.read()["suggestions"]}
        answers = self.post("/api/lore/runs", body)["items"]
        made = {a["suggestion_id"] for a in answers if a["ok"] and "suggestion_id" in a} - before
        assert tried == json.loads(re.sub("|".join(f'"{i}"' for i in made) or "$^", "null", json.dumps(answers)))
        return answers

    def refused(self, item):
        """Send one item that must be refused -> the answer; nothing is stored of it."""
        before = self.read()
        [answer] = self.send(item)
        assert answer["ok"] is False and answer["error"], answer
        assert self.read() == before
        return answer

    def sent(self, item):
        """Send one item that must be taken -> the suggestion as it is read afterwards."""
        [answer] = self.send(item)
        assert answer["ok"], answer
        return self.suggestion(answer["suggestion_id"])

    def judge(self, *judgements):
        return self.post("/api/lore/judgements", {"judgements": list(judgements)})["results"]

    def read(self):
        """All an agent reads, without the moment it is from: two reads compare equal."""
        resp = self.client.get("/api/lore", headers=self.headers)
        assert resp.status_code == 200, resp.get_data(as_text=True)
        return {k: v for k, v in resp.get_json().items() if k != "as_of"}

    def suggestion(self, suggestion_id):
        return next((s for s in self.read()["suggestions"] if s["id"] == suggestion_id), None)

    def entry(self, entry_id):
        return next((e for e in self.read()["entries"] if e["id"] == entry_id), None)


@pytest.fixture
def agent(app, admin_client):
    secret = admin_client.post("/api/account/upload-tokens", json={"name": "desktop"}).get_json()["token"]["secret"]
    return LoreAgent(app.test_client(), secret)


def quoting(video_id, quote, source="speech", **more):
    """One cited Clip of a suggestion."""
    return {"video_id": video_id, "citations": [{"quote": quote, "source": source, **more}]}


def new_lore(kind, name, *clips, words=(), reason="It keeps coming up.", differs_from=None, **parts):
    """A new Lore Suggestion, as an agent sends it."""
    parts = {"kind": kind, "name": name, "explanation": "What it means.", **parts}
    return {"type": "new", "parts": parts, "reason": reason, "clips": list(clips), "words": list(words),
            **({} if differs_from is None else {"differs_from": differs_from})}


def verdict(suggestion, verdict, **more):
    """A judgement of a suggestion as somebody saw it."""
    return {"id": suggestion["id"], "version": suggestion["version"], "verdict": verdict, **more}


def lore_change(entry, *clips, words=(), reason="It is said otherwise now.", differs_from=None, **parts):
    """A change of some parts of an entry (as `LoreAgent.entry` read it), as an agent sends it."""
    return {"type": "change", "entry_id": entry["id"], "entry_version": entry["version"], "parts": parts,
            "reason": reason, "clips": list(clips), "words": list(words), "differs_from": differs_from or {}}


def lore_removal(entry, *clips, words=(), reason="The clip says the opposite.", **more):
    return {"type": "removal", "entry_id": entry["id"], "entry_version": entry["version"], "reason": reason,
            "clips": list(clips), "words": list(words), **more}


def lore_more(type, suggestion, *clips, **more):
    """More for a suggestion as the agent read it. `type`: extend a waiting one, or return one
    that was dismissed as "not yet"."""
    return {"type": type, "suggestion_id": suggestion["id"], "version": suggestion["version"],
            "clips": list(clips), **more}
