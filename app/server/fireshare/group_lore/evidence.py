"""What Lore Suggestions rest on, checked against the library: that a quote is in its Clip, on
which Gaming night the Clip was recorded, and when somebody reviewed it.
"""
import re
import unicodedata

from ..clock import gaming_night
from ..compilation import compilation_ids
from ..corrections.service import effective_transcript
from ..enrichment.models import EnrichmentStep
from ..enrichment.steps.scribe import group_turns
from ..models import Video
from ..review import REVIEWED, SKIPPED, Review
from .models import SPEECH, TITLE


def spoken_words(text):
    """A text reduced to its words, so that case, punctuation and line breaks make no difference."""
    return re.findall(r'\w+', unicodedata.normalize('NFKC', text).casefold())


def night_of(video):
    """The Gaming night a Clip belongs to: by its recording, else its upload; None without either."""
    when = video.recorded_at or video.created_at
    return gaming_night(when) if when else None


def nights_of(video_ids):
    """The Gaming nights these Clips are from."""
    return {night_of(v) for v in Video.query.filter(Video.video_id.in_(list(video_ids)))} - {None}


def reviewed_at(video_id):
    """When the Clip was last reviewed or skipped; None while it isn't."""
    row = Review.query.filter_by(video_id=video_id).first()
    return row.at if row is not None and row.state in (REVIEWED, SKIPPED) else None


class Library:
    """The Clips a send cites, each read once."""

    def __init__(self):
        self.compilations = compilation_ids()
        self._videos, self._texts = {}, {}

    def video(self, video_id):
        if video_id not in self._videos:
            self._videos[video_id] = Video.query.filter_by(video_id=video_id).first()
        return self._videos[video_id]

    def _lines(self, video_id, source):
        """The Clip's words from that source as [[(word, second or None)]]: a quote stands within
        one line. Speech is read three ways, because people talk over each other: everything by
        time, turn after turn as Clip Context shows it, and each Speaker alone."""
        if source == TITLE:
            info = self.video(video_id).info
            return [_line(info.title if info else None)]
        if source != SPEECH:
            row = EnrichmentStep.query.filter_by(video_id=video_id, step='gemini').first()
            output = (row.output or {}) if row else {}
            return [_line(output.get(part)) for part in ('summary', 'visual_summary')]
        words = (effective_transcript(video_id) or {'words': []})['words']
        turns = group_turns([{**w, 'at': i} for i, w in enumerate(words)], lambda w: str(w['at']))
        by_turn = [words[int(i)] for turn in turns for i in turn['text'].split()]
        speakers = [[w for w in words if w['speaker'] == s] for s in {w['speaker'] for w in words}]
        return [[pair for w in line for pair in _line(w['text'], w['start'])] for line in (words, by_turn, *speakers)]

    def find(self, video_id, source, quote, time):
        """The citation of a quote that is in the Clip, None when it isn't. Speech gets the second
        where the quote starts, the one nearest to `time` when it is said several times."""
        if (video_id, source) not in self._texts:
            self._texts[video_id, source] = self._lines(video_id, source)
        wanted = spoken_words(quote)
        starts = [line[i][1] for line in self._texts[video_id, source] for i in range(len(line) - len(wanted) + 1)
                  if wanted and [w for w, _ in line[i:i + len(wanted)]] == wanted]
        if not starts:
            return None
        if source == SPEECH:
            time = min(starts, key=lambda s: (abs(s - (time or 0)), s))
        return {'time': None if source == TITLE else time, 'quote': quote.strip(), 'source': source}


def _line(text, second=None):
    return [(word, second) for word in spoken_words(text or '')]
