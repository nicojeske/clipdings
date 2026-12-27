"""Corrected words: pairs of what speech recognition heard and what a human made of it, worked out
from the stored original of every corrected Clip. They show an agent how lore is misheard.
"""
from difflib import SequenceMatcher

from ..corrections import Correction
from ..enrichment.models import EnrichmentStep
from .evidence import spoken_words


def _sayings(words):
    """[(the word reduced to what is said, word)] by time, without lone punctuation."""
    said = [(''.join(spoken_words(w['text'])), w) for w in sorted(words, key=lambda w: w['start'])]
    return [pair for pair in said if pair[0]]


def _pairs(heard, corrected):
    """Where the two word lists differ, both having words: {time, heard, corrected}. Words only
    added or only taken out say nothing about how something is misheard."""
    before, after = _sayings(heard), _sayings(corrected)
    matcher = SequenceMatcher(None, [s for s, _ in before], [s for s, _ in after], autojunk=False)
    return [{'time': before[i1][1]['start'], 'heard': ' '.join(w['text'] for _, w in before[i1:i2]),
             'corrected': ' '.join(w['text'] for _, w in after[j1:j2])}
            for op, i1, i2, j1, j2 in matcher.get_opcodes() if op == 'replace']


def corrected_words():
    """[{video_id, time, heard, corrected}] of all Clips."""
    corrections = {c.video_id: c for c in Correction.query.order_by(Correction.video_id)}
    originals = {r.video_id: r.output or {} for r in EnrichmentStep.query.filter(
        EnrichmentStep.step == 'scribe', EnrichmentStep.video_id.in_(corrections))}
    return [{'video_id': video_id, **pair} for video_id, correction in corrections.items()
            for pair in _pairs(originals.get(video_id, {}).get('words', []), correction.words)]
