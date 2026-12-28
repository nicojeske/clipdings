"""Fork extension hooks: where the app's lifecycle calls into fork-only code.

Upstream files also call fork modules directly where they need an answer in the middle of their own
work: `tracks` and `track_files` (`util`, `api.video`, `api.admin`), `persons` and `source_note`
(`api.upload_tokens`), `compilation`. A route of the fork's own belongs in a blueprint registered here.

- `register(app, init_schedule)`: blueprints, models and the Enrichment worker (create_app).
- `on_clip_scanned(video)`: the streams of a new Clip's file are stored (`cli.sync_metadata`).
- `on_clip_deleted(video_id)`: stage the deletion of every fork row and file tied to a Clip
  (`api.helpers.delete_video_files`). It never commits; the caller's own commit covers it.
- `on_clips_reset()`: the same for every Clip at once (admin "reset database").

A deleted Person or User needs no hook: ORM relationships unlink the fork rows that name them.
"""
import os

from . import db, logger


def register(app, init_schedule=False):
    from .group_lore.routes import group_lore_admin
    from .group_lore.suggestion_routes import lore_suggestions_api
    from .library_api import library_api
    from .library_api.tokens import api_tokens_admin
    from .persons.routes import persons_api
    from .speakers.routes import speakers_api, voices_api
    from .corrections.routes import corrections_api
    from .review.routes import review_api
    from .enrichment.routes import enrichment_admin
    from .enrichment.clip_status import clip_enrichment
    from .track_routes import player_tracks
    for blueprint in (group_lore_admin, lore_suggestions_api, library_api, api_tokens_admin, persons_api, speakers_api,
                      voices_api, corrections_api, review_api, enrichment_admin, clip_enrichment, player_tracks):
        app.register_blueprint(blueprint)

    from . import enrichment
    from .enrichment import models as _enrichment_models  # noqa: F401
    if init_schedule:
        enrichment.log_status()
        if enrichment.enabled() and os.environ.get('FIRESHARE_START_SCHEDULER') == '1':
            from .enrichment.runner import start_worker
            start_worker(app)


def on_clip_scanned(video):
    from . import tracks
    video_id = video.video_id
    try:
        tracks.silent_tracks(video)
    except Exception as e:  # tried again when the Clip's Tracks are first needed
        db.session.rollback()
        logger.warning(f"Could not find out which Tracks of {video_id} are silent: {e}")


def on_clip_deleted(video_id):
    from . import compilation, persons, source_note, tracks
    from .enrichment import cleanup
    from .group_lore import service as lore, suggestions as lore_suggestions
    try:
        cleanup.delete_for_video(video_id)
        source_note.forget(video_id)
        compilation.forget(video_id)
        tracks.forget(video_id)
        persons.forget_recorder(video_id)
        lore.forget_clip(video_id)
        lore_suggestions.forget_clip(video_id)
    except Exception as e:
        logger.error(f"Could not clear fork data for video {video_id}: {e}")


def on_clips_reset():
    from .enrichment import storage
    from .models import Video
    for (video_id,) in db.session.query(Video.video_id).all():
        on_clip_deleted(video_id)
    storage.delete_all_raw()
