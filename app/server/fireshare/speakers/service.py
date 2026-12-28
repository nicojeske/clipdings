"""Speaker logic: Voice Profiles, suggestions, confirmation, replacing Speakers on (re-)embed.

All functions need an app context. Suggestions are computed at read time, never stored.
"""
import math

from .. import db
from ..corrections import Correction
from ..enrichment.models import DONE, RUNNING, EnrichmentStep
from ..models import Video
from ..persons import Person, candidate_persons, choose_recorder, recorder_for, recorder_was_chosen, tagged_persons
from . import CONFIRMED, MIC_SPEAKER, SEED, Speaker, VoiceSample, made_from_tracks
from .overlap import MATCH_THRESHOLD, best_match, speaker_spans

SUGGEST_CUTOFF = 0.35


def _norm(v):
    n = math.sqrt(sum(x * x for x in v))
    return [x / n for x in v] if n else list(v)


def cosine(a, b):
    return sum(x * y for x, y in zip(_norm(a), _norm(b)))


def centroids():
    """{person_id: unit centroid of that Person's samples} for everyone with a sample."""
    sums = {}
    for s in VoiceSample.query.all():
        v = _norm(s.embedding)
        if s.person_id not in sums:
            sums[s.person_id] = v
        elif len(sums[s.person_id]) == len(v):
            sums[s.person_id] = [a + b for a, b in zip(sums[s.person_id], v)]
    return {pid: _norm(v) for pid, v in sums.items()}


def suggest(embedding, candidate_ids, profiles):
    """(person_id, score) of the best candidate at or above the cutoff, else None.
    candidate_ids empty means everyone with a Voice Profile."""
    if not embedding:
        return None
    ids = [i for i in candidate_ids if i in profiles] if candidate_ids else list(profiles)
    scored = [(cosine(embedding, profiles[i]), i) for i in ids if len(profiles[i]) == len(embedding)]
    if not scored:
        return None
    score, pid = max(scored, key=lambda t: (t[0], -t[1]))
    return (pid, round(score, 3)) if score >= SUGGEST_CUTOFF else None


def _suggester(video, on_mic):
    """embedding -> `suggest`'s answer for a Speaker of this Clip. `on_mic`: `recorder_on_the_mic`.
    In a Transcript from the Tracks whoever is on the Mic is nobody else, so they are no candidate,
    and don't keep the others from being compared with everyone."""
    profiles = centroids()
    if not on_mic:
        candidate_ids = [p.id for p in candidate_persons(video)]
    else:
        recorder = on_mic[MIC_SPEAKER]
        profiles.pop(recorder, None)
        candidate_ids = [p.id for p in tagged_persons(video) if p.id != recorder]
    return lambda embedding: suggest(embedding, candidate_ids, profiles)


def _view(label, person=None, status='anonymous', score=None, has_voice=False):
    """`has_voice`: the label has a Speaker row with an embedding, i.e. a suggestion is possible.
    Without it (a label split off or added in an editor) "no suggestion" is a fact, not a miss."""
    return {'label': label, 'name': person.name if person else None,
            'person_id': person.id if person else None, 'status': status, 'score': score,
            'has_voice': has_voice}


def embed_done(video_id):
    return EnrichmentStep.query.filter_by(video_id=video_id, step='embed', status=DONE).first() is not None


def _clip(video_id):
    return Video.query.filter_by(video_id=video_id).one()


def recorder_on_the_mic(video_id):
    """{MIC_SPEAKER: the Recorder's person id, or None} on a Clip whose Transcript was made from the
    Tracks (a Correction's words, else the transcribed ones), {} on any other. Worked out when read and never kept with the Speaker: the Recorder
    can change without anybody touching the Transcript (an account linked later)."""
    correction = Correction.query.filter_by(video_id=video_id).first()
    step = EnrichmentStep.query.filter_by(video_id=video_id, step='scribe').first()
    said_by = {'made_from': correction.made_from} if correction else step and step.output
    if not made_from_tracks(said_by):  # a step's output is kept while a re-run is pending or running
        return {}
    recorder = recorder_for(_clip(video_id))
    return {MIC_SPEAKER: recorder.id if recorder else None}


def speaker_views(video, labels):
    """One view per label: confirmed Person, suggested Person with score, or anonymous.
    On a Clip with a Correction the Persons come from the Correction, never from Speaker
    rows; otherwise a confirmation shows as soon as the Speaker exists (Scribe creates it).
    The Mic's Speaker is the Recorder, whom nobody has to confirm; `chosen` in its view (and in no other)
    says whether a Reviewer named them, which a revert undoes.
    A suggestion needs the embedding `embed` adds to the Speaker row with that label, so a
    label without a row (split off or added in an editor) never has one."""
    rows = {s.label: s for s in Speaker.query.filter_by(video_id=video.video_id)}
    people = {p.id: p for p in Person.query.all()}
    correction = Correction.query.filter_by(video_id=video.video_id).first()
    if correction is not None:
        confirmed = dict(correction.persons or {})
    else:
        confirmed = {label: row.person_id for label, row in rows.items()}
    on_mic = recorder_on_the_mic(video.video_id)
    confirmed.update(on_mic)
    suggestion = None
    views = []
    for label in labels:
        row = rows.get(label)
        voiced = bool(row is not None and row.embedding)
        if confirmed.get(label) in people:
            views.append(_view(label, people[confirmed[label]], 'confirmed', has_voice=voiced))
        elif row is None:
            views.append(_view(label))
        else:
            suggestion = suggestion or _suggester(video, on_mic)
            hit = suggestion(row.embedding)
            views.append(_view(label, people[hit[0]], 'suggested', hit[1], voiced) if hit and hit[0] in people
                         else _view(label, has_voice=voiced))
        if label in on_mic:
            views[-1]['chosen'] = recorder_was_chosen(video.video_id)
    return views


def persons_of_rows(video_id):
    """{label: person id} of a Clip's named Speaker rows, that is, without its Correction."""
    persons = {row.label: row.person_id for row in Speaker.query.filter_by(video_id=video_id)}
    persons.update((label, pid) for label, pid in recorder_on_the_mic(video_id).items() if label in persons)
    return {label: pid for label, pid in persons.items() if pid is not None}


def name_mic(video_id, person_id):
    """Stage: a Reviewer says that the Mic's Speaker is this Person (None: nobody), which corrects the
    Clip's Recorder."""
    choose_recorder(_clip(video_id), person_id)


def name_row(speaker, person_id):
    """Stage: a Speaker of a Clip without a Correction is this Person (None: nobody)."""
    if speaker.label in recorder_on_the_mic(speaker.video_id):
        name_mic(speaker.video_id, person_id)
    else:
        speaker.person_id = person_id


def set_person(speaker, person):
    """Confirm (or change to) `person`, or clear with None. Writes no voice sample: Voice
    Profiles learn only at Mark reviewed (`learn`)."""
    name_row(speaker, person.id if person else None)
    db.session.commit()


def learn(video_id):
    """Stage: replace the Clip's confirmed voice samples with one per Speaker that has a
    Person and an embedding (seed samples stay). Called at Mark reviewed, so reviewing a
    Clip twice never counts it twice."""
    rows = Speaker.query.filter_by(video_id=video_id).all()
    _drop_samples([s.id for s in rows])
    known = {i for (i,) in db.session.query(Person.id)}
    persons = persons_of_rows(video_id)
    for s in rows:
        if persons.get(s.label) in known and s.embedding:
            db.session.add(VoiceSample(person_id=persons[s.label], embedding=s.embedding,
                                       source_speaker_id=s.id, origin=CONFIRMED))


def add_sample(person_id, embedding, origin=CONFIRMED, source_speaker_id=None):
    """Stage: add one voice sample directly. Without a source Speaker a confirmed sample is
    an orphan, the shape older re-runs left behind (see migration fork_013)."""
    db.session.add(VoiceSample(person_id=person_id, embedding=embedding, origin=origin,
                               source_speaker_id=source_speaker_id))


def learn_at_review(video_id):
    """Stage: Voice Profile learning at Mark reviewed. Without a Correction the Speakers'
    embeddings are current and the Clip's samples are replaced at once (`learn`). With one,
    `embed` is queued: it rebuilds the Speakers from the Correction's labels and Persons,
    and learns when done (`learn_after_embed`). A running embed is left alone; it learns
    when it finishes too."""
    if Correction.query.filter_by(video_id=video_id).first() is None:
        learn(video_id)
    else:
        _queue_embed(video_id)


def _queue_embed(video_id):
    row = EnrichmentStep.query.filter_by(video_id=video_id, step='embed').first()
    if row is None:
        db.session.add(EnrichmentStep(video_id=video_id, step='embed'))
    elif row.status != RUNNING:
        row.reset()


def learn_after_embed(video_id):
    """Stage: an `embed` run that rebuilt a reviewed Clip's Speakers learns from them, with
    or without a Correction: the second half of Mark reviewed, and what makes up for the
    confirmed samples the rebuild just deleted."""
    from ..review import REVIEWED
    from ..review.service import get as review_of
    row = review_of(video_id)
    if row is not None and row.state == REVIEWED:
        learn(video_id)


def _drop_samples(speaker_ids):
    """Stage: delete the confirmed voice samples taken from these Speakers. Seed samples
    (hand-labelled, imported) are never taken away by a rebuild, revert or re-review."""
    if speaker_ids:
        VoiceSample.query.filter(VoiceSample.source_speaker_id.in_(list(speaker_ids)),
                                 VoiceSample.origin == CONFIRMED).delete(synchronize_session=False)


def _release_seeds(speaker_ids):
    """Stage: seed samples of Speakers about to be deleted lose their source (SQLite does
    not enforce the foreign key's SET NULL, and a stale id could be handed to a new Speaker)."""
    if speaker_ids:
        VoiceSample.query.filter(VoiceSample.source_speaker_id.in_(list(speaker_ids)),
                                 VoiceSample.origin == SEED) \
            .update({'source_speaker_id': None}, synchronize_session=False)


def speakers_of_words(video_id, transcript):
    """Stage: the Clip's Speakers are those of the `transcript`'s words from now on, still without voices.
    They exist as soon as the Transcript does, so that a confirmed Person carries over without waiting
    for `embed`, which adds the voices."""
    replace_speakers(video_id, {label: {'spans': [list(s) for s in spans], 'embedding': None}
                                for label, spans in speaker_spans(transcript['words']).items()}, transcript)


def follow_transcript(video_id, transcript):
    """Stage: the Clip shows words of another transcription now, whose labels mean other Speakers."""
    speakers_of_words(video_id, transcript)
    _queue_embed(video_id)


def replace_speakers(video_id, new, transcript):
    """Stage: rebuild a Clip's Speakers from `new` = {label: {'spans': [...], 'embedding': [...]}}, found in
    `transcript` (a scribe output or an effective one).

    The old Speakers are deleted with their confirmed samples, which `embed` learns again
    when the Clip is reviewed (`learn_after_embed`); seed samples stay. On a Clip with a Correction each new Speaker takes its
    Person from the Correction; otherwise it inherits the Person of the old Speaker whose
    spans cover at least 50% of its own (`overlap.best_match`), without a sample.

    In a Transcript from the Tracks the Mic's Speaker is there as long as it has words, also
    without a voice, so that it can be named. It is the Recorder by its label alone, and nobody
    else takes over their name, neither from the old Mic nor from an old Speaker who had it."""
    from_tracks = made_from_tracks(transcript)
    if from_tracks and any(w['speaker'] == MIC_SPEAKER for w in transcript['words']):
        new = {MIC_SPEAKER: {'spans': []}, **new}
    correction = Correction.query.filter_by(video_id=video_id).first()
    old = Speaker.query.filter_by(video_id=video_id).all()
    old_spans = {s.id: [tuple(x) for x in s.spans or []] for s in old}
    old_person = {s.id: s.person_id for s in old}
    inheritable = old_spans
    if from_tracks:
        recorder = recorder_for(_clip(video_id))
        inheritable = {s.id: old_spans[s.id] for s in old if s.label != MIC_SPEAKER
                       and (recorder is None or s.person_id != recorder.id)}
    persons = {}  # new label -> Person id
    for label, data in new.items():
        if from_tracks and label == MIC_SPEAKER:
            persons[label] = None  # see `recorder_on_the_mic`
        elif correction is not None:
            persons[label] = (correction.persons or {}).get(label)
        else:
            match = best_match([tuple(x) for x in data['spans']], inheritable, MATCH_THRESHOLD)
            persons[label] = old_person[match] if match is not None else None
    known = {i for (i,) in db.session.query(Person.id)}
    _drop_samples(old_spans)
    _release_seeds(old_spans)
    for s in old:
        db.session.delete(s)
    db.session.flush()
    for label, data in new.items():
        pid = persons[label]
        db.session.add(Speaker(video_id=video_id, label=label, embedding=data.get('embedding'),
                               spans=data['spans'], person_id=pid if pid in known else None))
    db.session.flush()


def delete_samples_for_video(video_id):
    """Stage: delete the confirmed voice samples taken from a Clip's Speakers (Revert to
    Scribe, forced re-run); seed samples and the Speakers stay. The caller commits."""
    _drop_samples([i for (i,) in db.session.query(Speaker.id).filter_by(video_id=video_id)])


def delete_for_video(video_id):
    """A deleted Clip takes its Speakers and the voice samples taken from them along.
    Stages the deletes only; the caller commits."""
    ids = [i for (i,) in db.session.query(Speaker.id).filter_by(video_id=video_id)]
    if ids:
        VoiceSample.query.filter(VoiceSample.source_speaker_id.in_(ids)).delete(synchronize_session=False)
        Speaker.query.filter(Speaker.id.in_(ids)).delete(synchronize_session=False)
