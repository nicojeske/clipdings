"""The Mic's Speaker is the Clip's Recorder: named by the upload or the account, corrected by a
Reviewer, never mixed up with the friends on the Voice Track. Everything goes through HTTP and the
runner; only the speech models and the embedder are faked."""
import pytest

from conftest import TWO, bearer, clip_context, confirm_speaker, run_enrichment, speakers_of, teach
from test_corrections import CORRECTION
from test_seed_import import _import, _labels
from test_track_transcripts import rerun_scribe, transcribed_from_the_mix, word  # noqa: F401  (a fixture)
from test_tracks import tracks_clip  # noqa: F401  (a fixture)

MIC = [word("Hallo", 0.1, 0.4), word("zusammen", 0.4, 0.7)]
VOICE = [word("Tach", 1.0, 1.3), word("auch", 1.3, 1.6)]
PERSONS = "/api/admin/persons"


@pytest.fixture
def ana(person):
    return person("ana")


@pytest.fixture
def ben(person):
    return person("ben")


@pytest.fixture
def cleo(person):
    return person("cleo")


@pytest.fixture
def recorded(app, admin_client, enrichment_keys, make_tracks_clip, scribe_client):
    """recorded(by=person, mic=words, voice=words, **clip options) -> video_id of a transcribed Clip with
    Tracks whose upload, through the admin's account, said who is on the Mic (by=None: it didn't)."""
    secret = admin_client.post("/api/account/upload-tokens", json={"name": "t"}).get_json()["token"]["secret"]

    def make(by=None, mic=MIC, voice=VOICE, **options):
        scribe_client.on("mic").reply = {"words": list(mic)}
        scribe_client.on("voice").reply = {"words": list(voice)}
        clip = make_tracks_clip(**options)
        with clip.open("rb") as f:
            resp = app.test_client().post("/api/upload/token", headers=bearer(secret),
                                          content_type="multipart/form-data",
                                          data={"file": (f, clip.name), **({"recorder_id": by["id"]} if by else {})})
        assert resp.status_code == 201, resp.get_data(as_text=True)
        run_enrichment(app)
        return resp.get_json()["video_id"]
    return make


def link(client, person):
    """Link the uploading account (the admin's) to a Person."""
    users = client.get("/api/admin/users").get_json()["users"]
    admin = next(u["id"] for u in users if u["username"] == "admin")
    for linked in client.get(PERSONS).get_json():
        if linked["user_id"] == admin:
            assert client.put(f"{PERSONS}/{linked['tag_id']}", json={"user_id": None}).status_code == 200
    assert client.put(f"{PERSONS}/{person['tag']}", json={"user_id": admin}).status_code == 200


def recorder(client, vid):
    """The Recorder's name, which the Mic's Speaker always has too."""
    context = clip_context(client, vid)
    named = context["clip"]["recorder"]
    for speakers in (context["transcript"]["speakers"],
                     client.get(f"/api/clips/{vid}/speakers").get_json()["speakers"]):
        mic = next(s for s in speakers if s["label"] == "mic")
        assert (mic["person_id"], mic["name"], mic["status"]) == (
            (named["id"], named["name"], "confirmed") if named else (None, None, "anonymous"))
    return named and named["name"]


# --- named from the start ----------------------------------------------------------------

def test_the_mics_speaker_has_the_person_from_the_upload(admin_client, recorded, ana):
    vid = recorded(by=ana)
    assert recorder(admin_client, vid) == "ana"
    assert speakers_of(admin_client, vid)["speaker_1"]["status"] == "anonymous"


def test_without_one_it_follows_the_account_also_when_that_is_linked_later(admin_client, recorded, ana):
    vid = recorded()
    assert recorder(admin_client, vid) is None
    link(admin_client, ana)
    assert recorder(admin_client, vid) == "ana"


# --- a Reviewer's choice -----------------------------------------------------------------

def save(client, vid, change=lambda w: w, **persons):
    """Save the Clip's words, each as `change` returns it (None: deleted), with `persons` as they are stated."""
    transcript = clip_context(client, vid)["transcript"]
    base = transcript["correction"] or {"id": None, "revision": None}
    resp = client.put(CORRECTION.format(vid), json={
        "extends": base["id"], "revision": base["revision"], "transcription": transcript["transcription"],
        "persons": persons,
        "words": [w for w in map(change, transcript["words"]) if w]})
    assert resp.status_code in (200, 201), resp.get_data(as_text=True)
    return resp.get_json()


def revert(client, vid):
    assert client.delete(CORRECTION.format(vid)).status_code == 204


@pytest.fixture(params=["without a Correction", "with a Correction", "in the save that starts it", "in a later save"])
def name_mic(request, admin_client):
    """name_mic(vid, person or None): a Reviewer says who is on the Mic, in each way there is."""
    def name(vid, person):
        if request.param in ("with a Correction", "in a later save"):
            save(admin_client, vid)
        if request.param.startswith("in "):
            save(admin_client, vid, mic=person and person["id"])
        else:
            view = confirm_speaker(admin_client, vid, "mic", person and person["id"]).get_json()
            assert (view["label"], view["person_id"]) == ("mic", person and person["id"])
    return name


def test_naming_the_mic_corrects_the_recorder_and_a_revert_brings_the_upload_back(admin_client, recorded, name_mic,
                                                                                  ana, ben):
    vid = recorded(by=ana)
    name_mic(vid, ben)
    assert recorder(admin_client, vid) == "ben"
    revert(admin_client, vid)
    assert recorder(admin_client, vid) == "ana"


def test_clearing_the_mic_leaves_the_recorder_unknown_until_a_revert(admin_client, recorded, name_mic, ana, ben):
    link(admin_client, ben)
    vid = recorded(by=ana)
    name_mic(vid, None)
    assert recorder(admin_client, vid) is None
    revert(admin_client, vid)
    assert recorder(admin_client, vid) == "ana"


@pytest.mark.parametrize("forced", [False, True])
@pytest.mark.parametrize("chosen", ["ben", None])
def test_a_choice_survives_a_new_transcription(app, admin_client, recorded, name_mic, ana, ben, chosen, forced):
    vid = recorded(by=ana)
    name_mic(vid, chosen and ben)
    if forced:
        assert admin_client.post(f"/api/clips/{vid}/scribe/force-rerun").status_code == 200
        run_enrichment(app)
    else:
        rerun_scribe(app, admin_client, vid)
    assert recorder(admin_client, vid) == chosen


def test_a_chosen_person_deleted_later_leaves_the_recorder_unknown(admin_client, recorded, ana, ben, person):
    vid = recorded(by=ana)
    confirm_speaker(admin_client, vid, "mic", ben["id"])
    assert admin_client.delete(f"{PERSONS}/{ben['tag']}").status_code in (200, 204)
    person("dora")  # may get the freed id
    assert recorder(admin_client, vid) is None


def test_a_choice_goes_with_the_clip(admin_client, recorded, ana, ben):
    vid = recorded(by=ana)
    confirm_speaker(admin_client, vid, "mic", ben["id"])
    assert admin_client.delete(f"/api/video/delete/{vid}").status_code == 200
    assert recorded(by=ana) == vid
    assert recorder(admin_client, vid) == "ana"


# --- a save that doesn't touch the Mic's Person ------------------------------------------

def test_a_save_that_leaves_the_mics_person_as_it_was_chooses_nobody(admin_client, recorded, ana, ben):
    vid = recorded()
    save(admin_client, vid, mic=None)
    save(admin_client, vid)
    save(admin_client, vid, mic=None)
    link(admin_client, ana)
    assert recorder(admin_client, vid) == "ana"
    save(admin_client, vid, mic=ana["id"])
    confirm_speaker(admin_client, vid, "mic", ana["id"])
    link(admin_client, ben)
    assert recorder(admin_client, vid) == "ben"


def test_a_save_that_leaves_the_mic_out_keeps_its_person(admin_client, recorded, ana):
    """Also in a later save, where any other Speaker that is left out loses its name."""
    vid = recorded(by=ana)
    assert save(admin_client, vid)["kept_persons"] == {"mic": ana["id"]}
    save(admin_client, vid, speaker_1=ana["id"])
    save(admin_client, vid)
    assert recorder(admin_client, vid) == "ana"
    assert speakers_of(admin_client, vid)["speaker_1"]["name"] is None


def test_moving_all_words_off_the_mic_keeps_the_recorder(admin_client, recorded, ana):
    vid = recorded(by=ana)
    save(admin_client, vid, lambda w: {**w, "speaker": "speaker_1"})
    context = clip_context(admin_client, vid)
    assert [s["label"] for s in context["transcript"]["speakers"]] == ["speaker_1"]
    assert context["clip"]["recorder"]["name"] == "ana"


# --- rebuilding the Speakers -------------------------------------------------------------

def rerun_embed(app, client, vid):
    assert client.post("/api/admin/enrichment/rerun", json={"step": "embed", "video_ids": [vid]}).status_code == 200
    run_enrichment(app)


def names_of(client, vid):
    return {label: s["name"] for label, s in speakers_of(client, vid).items()}


def test_the_mic_keeps_its_name_and_can_be_named_with_only_crosstalk_left(app, admin_client, recorded, name_mic, ana,
                                                                          ben):
    vid = recorded(by=ana, voice=[word("Moment", 0.0, 0.8), word("mal", 0.8, 1.2)])
    assert names_of(admin_client, vid)["mic"] == "ana"
    name_mic(vid, ben)  # after the voice step found no stretch where the Mic is heard alone
    assert recorder(admin_client, vid) == "ben"
    rerun_embed(app, admin_client, vid)
    assert recorder(admin_client, vid) == "ben"
    assert speakers_of(admin_client, vid)["mic"]["has_voice"] is False


def test_friends_keep_their_names_over_a_new_transcription_and_the_voice_step(app, admin_client, recorded,
                                                                              scribe_client, ana, ben):
    vid = recorded(by=ana)
    confirm_speaker(admin_client, vid, "speaker_1", ben["id"])
    scribe_client.on("voice").reply = {"words": [word("Hm", 0.1, 0.3, speaker=1), *VOICE]}
    rerun_scribe(app, admin_client, vid)
    assert names_of(admin_client, vid) == {"mic": "ana", "speaker_1": None, "speaker_2": "ben"}


def test_a_friend_who_now_talks_over_the_mic_keeps_their_own_name(app, admin_client, recorded, scribe_client, ana, ben):
    """The Mic's old words cover as much of the friend's new ones as the friend's own do."""
    vid = recorded(by=ana, mic=[word("Hallo", 0.0, 1.0)], voice=[word("Tach", 1.0, 1.5)])
    confirm_speaker(admin_client, vid, "speaker_1", ben["id"])
    scribe_client.on("voice").reply = {"words": [word("Tach", 0.5, 1.5)]}
    rerun_scribe(app, admin_client, vid)
    assert names_of(admin_client, vid) == {"mic": "ana", "speaker_1": "ben"}


@pytest.mark.parametrize("silent_mic", [False, True])
def test_the_mics_person_is_never_carried_over_to_a_friend(app, admin_client, recorded, silent_mic, ana, ben):
    options = {"levels": {"mic": None}} if silent_mic else {}
    vid = recorded(by=ben, voice=[word("Tach", 1.0, 1.3), word("ja", 1.4, 1.6, speaker=1)], **options)
    confirm_speaker(admin_client, vid, "speaker_1", ana["id"])
    confirm_speaker(admin_client, vid, "speaker_2", ben["id"])  # by hand a Reviewer can pick anyone
    assert names_of(admin_client, vid)["speaker_2"] == "ben"
    rerun_scribe(app, admin_client, vid)
    assert names_of(admin_client, vid) == {"speaker_1": "ana", "speaker_2": None, **({} if silent_mic else {"mic": "ben"})}


def test_the_recorders_old_name_in_a_transcript_from_the_mix_stays_with_the_recorder(
        app, admin_client, transcribed_from_the_mix, scribe_client, ana, ben):  # noqa: F811
    link(admin_client, ana)
    vid = transcribed_from_the_mix([word("Hallo", 0.1, 0.7), word("Tach", 1.0, 1.6, speaker=1)])
    confirm_speaker(admin_client, vid, "speaker_0", ana["id"])
    confirm_speaker(admin_client, vid, "speaker_1", ben["id"])
    scribe_client.on("mic").reply = {"words": MIC}
    scribe_client.on("voice").reply = {"words": [word("Echo", 0.1, 0.6), word("Tach", 1.0, 1.6, speaker=1)]}
    rerun_scribe(app, admin_client, vid)
    assert names_of(admin_client, vid) == {"mic": "ana", "speaker_1": None, "speaker_2": "ben"}


def test_a_silent_mic_has_a_recorder_and_no_speaker(admin_client, recorded, ana):
    vid = recorded(by=ana, levels={"mic": None})
    assert names_of(admin_client, vid) == {"speaker_1": None}
    assert clip_context(admin_client, vid)["clip"]["recorder"]["name"] == "ana"


# --- suggestions -------------------------------------------------------------------------

@pytest.fixture
def teach_voices(enriched, admin_client, ana, ben, cleo):
    """teach_voices(): Voice Profiles for ana [1,0,0,0], ben [0,1,0,0] and cleo [0,0,1,0]."""
    def learn():
        for who, person_, vector in (("ana", ana, [1, 0, 0, 0]), ("ben", ben, [0, 1, 0, 0]), ("cleo", cleo, [0, 0, 1, 0])):
            teach(admin_client, enriched(f"voice-{who}", TWO, {"speaker_0": vector}), "speaker_0", person_["id"])
    return learn


@pytest.fixture
def voices(teach_voices, embedder):
    """The embedder, once the Voice Profiles are learned."""
    teach_voices()
    return embedder


def suggested(client, vid):
    return {label: s["name"] for label, s in speakers_of(client, vid).items() if s["status"] == "suggested"}


def tag(client, vid, person):
    assert client.post(f"/api/videos/{vid}/tags", json={"tag_id": person["tag"]}).status_code in (200, 201)


def test_friends_get_suggestions_on_a_clip_without_person_tags_but_never_the_recorder(admin_client, recorded, voices,
                                                                                      ana):
    voices.vectors = {"speaker_1": [0.7, 0.6, 0, 0], "speaker_2": [0, 0, 1, 0]}
    vid = recorded(by=ana, voice=[*VOICE, word("ja", 1.7, 1.9, speaker=1)])
    assert suggested(admin_client, vid) == {"speaker_1": "ben", "speaker_2": "cleo"}


def test_tags_limit_the_suggestions_and_a_tagged_recorder_is_no_candidate(admin_client, recorded, voices, ana, ben):
    voices.vectors = {"speaker_1": [0.7, 0.4, 0.5, 0]}
    vid = recorded(by=ana)
    assert suggested(admin_client, vid) == {"speaker_1": "cleo"}
    tag(admin_client, vid, ana)  # leaves nobody, so everyone else is a candidate
    assert suggested(admin_client, vid) == {"speaker_1": "cleo"}
    tag(admin_client, vid, ben)
    assert suggested(admin_client, vid) == {"speaker_1": "ben"}


def test_nobody_is_suggested_when_only_the_recorders_voice_is_known(admin_client, enriched, recorded, embedder, ana):
    teach(admin_client, enriched("voice", TWO, {"speaker_0": [1, 0, 0, 0]}), "speaker_0", ana["id"])
    embedder.vectors = {"speaker_1": [1, 0, 0, 0]}
    assert suggested(admin_client, recorded(by=ana)) == {}


def test_an_unnamed_mic_gets_a_suggestion_that_does_not_set_the_recorder(admin_client, recorded, voices, ana):
    voices.vectors = {"mic": [1, 0, 0, 0], "speaker_1": [0, 1, 0, 0]}
    vid = recorded()
    assert suggested(admin_client, vid) == {"mic": "ana", "speaker_1": "ben"}
    assert clip_context(admin_client, vid)["clip"]["recorder"] is None
    confirm_speaker(admin_client, vid, "mic", ana["id"])
    assert recorder(admin_client, vid) == "ana"


# --- Voice Profiles ----------------------------------------------------------------------

@pytest.mark.parametrize("corrected", [False, True])
def test_the_recorders_voice_is_learned_at_mark_reviewed_and_not_before(app, admin_client, enriched, recorded, embedder,
                                                                        ana, ben, corrected):
    def heard_as(title):
        embedder_before = dict(embedder.vectors)
        name = speakers_of(admin_client, enriched(title, TWO, {"speaker_0": [0, 0, 0, 1]}))["speaker_0"]["name"]
        embedder.vectors = embedder_before
        return name
    embedder.vectors = {"mic": [0, 0, 0, 1], "speaker_1": [0, 1, 0, 0]}
    vid = recorded(by=ana)
    confirm_speaker(admin_client, vid, "mic", ben["id"])
    if corrected:
        save(admin_client, vid)
    assert heard_as("before") is None
    assert admin_client.put(f"/api/clips/{vid}/reviewed").status_code == 200
    run_enrichment(app)
    assert heard_as("after") == "ben"


# --- a Transcript from the Mix -----------------------------------------------------------

def test_a_transcript_from_the_mix_on_a_clip_with_tracks_behaves_as_before(
        admin_client, transcribed_from_the_mix, teach_voices, embedder, ana, ben):  # noqa: F811
    link(admin_client, ana)
    embedder.vectors = {"speaker_0": [1, 0, 0, 0], "speaker_1": [0, 1, 0, 0]}
    vid = transcribed_from_the_mix([word("Hallo", 0.1, 0.7), word("Tach", 1.0, 1.6, speaker=1)])
    teach_voices()
    assert suggested(admin_client, vid) == {"speaker_0": "ana"}  # the Recorder is the only candidate
    confirm_speaker(admin_client, vid, "speaker_0", ben["id"])
    assert save(admin_client, vid)["kept_persons"] == {"speaker_0": ben["id"]}
    save(admin_client, vid)  # a later save that leaves the name out clears it
    assert suggested(admin_client, vid) == {"speaker_0": "ana"}
    assert clip_context(admin_client, vid)["clip"]["recorder"]["name"] == "ana"


# --- hand-labelled Speakers --------------------------------------------------------------

def test_an_imported_label_for_the_mic_names_the_recorder(admin_client, recorded, tmp_path, ana, ben):
    vid = recorded()
    said = [{"start": 0.1, "end": 0.7, "speaker_label": "me"}]
    ours = _labels(tmp_path, [{"id": vid, "speakers": {"me": "ana"}, "words": said}])
    assert "Imported 1, already imported 0" in _import(ours).output
    assert recorder(admin_client, vid) == "ana"
    assert "Imported 0, already imported 1" in _import(ours).output
    theirs = _labels(tmp_path, [{"id": vid, "speakers": {"me": "ben"}, "words": said}])
    assert "already confirmed as someone else" in _import(theirs).output
    assert recorder(admin_client, vid) == "ana"


def test_a_friend_keeps_name_and_voice_when_a_new_limit_for_silence_gives_them_another_label(
        app, admin_client, recorded, monkeypatch, ana, ben):
    from fireshare.enrichment import admin
    from fireshare.enrichment.steps import scribe
    monkeypatch.setattr(scribe, "SILENCE_DBFS", -80.0)
    vid = recorded(by=ana, voice=[word("Untertitel", 0.2, 0.5), word("Tach", 1.2, 1.6, speaker=1)],
                   sounds={"voice": [(0.1, 0.7, -70), (1.1, 1.8)]})
    confirm_speaker(admin_client, vid, "speaker_2", ben["id"])
    assert names_of(admin_client, vid) == {"mic": "ana", "speaker_1": None, "speaker_2": "ben"}
    monkeypatch.setattr(scribe, "SILENCE_DBFS", -60.0)
    with app.app_context():
        assert admin.renormalise_scribe() == 1
    assert names_of(admin_client, vid) == {"mic": "ana", "speaker_1": "ben"}
    run_enrichment(app)
    assert speakers_of(admin_client, vid)["speaker_1"]["has_voice"] is True


def test_the_mics_speaker_says_whether_a_revert_would_bring_another_person_back(admin_client, recorded, ana, ben):
    def chosen(vid):
        return speakers_of(admin_client, vid)["mic"]["chosen"]
    vid = recorded(by=ana)
    assert chosen(vid) is False
    assert confirm_speaker(admin_client, vid, "mic", ana["id"]).get_json()["chosen"] is False  # who it is anyway
    assert confirm_speaker(admin_client, vid, "mic", ben["id"]).get_json()["chosen"] is True
    assert chosen(vid) is True
    assert "chosen" not in speakers_of(admin_client, vid)["speaker_1"]
    revert(admin_client, vid)
    assert chosen(vid) is False
    confirm_speaker(admin_client, vid, "mic", None)
    assert chosen(vid) is True
