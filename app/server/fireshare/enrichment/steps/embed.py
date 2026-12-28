"""embed: one voice embedding per Speaker, computed locally (SpeechBrain ECAPA, CPU).

Needs `scribe` done; reads the effective Transcript (a Correction's words when there is
one). Each voice is cut from the Track it was heard on, or from the Mix (`voice_sources`).
Embeddings never leave the server. The provider interface is
`embedder.embed(wav_path, spans_by_label) -> {label: [floats]}`; tests swap
`ADAPTER.embedder`. The real model (`EcapaEmbedder`) imports SpeechBrain/torch lazily on
first use, so the server and the test suite run without them (see
requirements-enrichment.txt). The step's side effect is the `speaker` rows
(`speakers.service.replace_speakers`); its stored output is only a small summary.
"""
import os
import subprocess
import tempfile
from pathlib import Path

from flask import current_app

from ...speakers import MIC_SPEAKER, made_from_tracks
from ...speakers.overlap import merge_spans, overlap_fraction, speaker_spans, subtract, voice_spans
from ...speakers.service import learn_after_embed, replace_speakers
from ...tracks import MIX, ON_THE_CLIPS_TIME, sound_args
from ..providers import Adapter
from ..registry import register_step

MODEL_SOURCE = 'speechbrain/spkrec-ecapa-voxceleb'
SAMPLE_RATE = 16000
SPAN_PAD_S = 0.1  # each word span is widened by this much on both sides before embedding


class EmbedderUnavailable(RuntimeError):
    """The embedder's dependencies (requirements-enrichment.txt) are not installed."""

    def __init__(self, cause):
        super().__init__(f'Voice embedder unavailable ({cause}); install requirements-enrichment.txt')


def extract_wav(media_path, out_path, track=MIX):
    on_time = [] if track == MIX else ['-af', ON_THE_CLIPS_TIME]
    proc = subprocess.run(
        ['ffmpeg', '-nostdin', '-y', '-v', 'error', '-i', str(media_path), *sound_args(media_path, track), '-vn',
         *on_time, '-ac', '1', '-ar', str(SAMPLE_RATE), '-c:a', 'pcm_s16le', str(out_path)],
        capture_output=True, text=True, timeout=600)
    if proc.returncode != 0:
        raise RuntimeError(f'ffmpeg wav extract failed: {proc.stderr[-300:]}')


def voice_sources(transcribed, transcript):
    """{'mic', 'voice' or the Mix: {label: spans to cut its voice from there}} for the effective
    `transcript`. `transcribed` is the scribe step's output, which knows where a Speaker was
    heard: a label that isn't in it was added by a Reviewer and is cut from the Mix.

    A word that a Reviewer moved between `mic` and a friend isn't heard on its new Speaker's Track, so
    it is left out. A Speaker left with nothing has no voice.

    All of it from the Mix when a Correction was made on another transcription than the one there is now:
    their labels don't mean the same Speakers."""
    words = transcript.get('words', [])
    spans = voice_spans(words)
    if not (made_from_tracks(transcribed) and made_from_tracks(transcript)):
        return {MIX: spans} if spans else {}
    said = speaker_spans(transcribed['words'])
    heard = {'mic': said.get(MIC_SPEAKER, []),
             'voice': merge_spans([s for label, sp in said.items() if label != MIC_SPEAKER for s in sp])}
    only_on = {'mic': subtract(heard['mic'], heard['voice']), 'voice': subtract(heard['voice'], heard['mic'])}
    out = {}
    for label, own in spans.items():
        track = MIX if label not in said else 'mic' if label == MIC_SPEAKER else 'voice'
        if track != MIX:
            elsewhere = only_on['voice' if track == 'mic' else 'mic']
            stretches = [(w['start'], w['end']) for w in words if w['speaker'] == label]
            own = subtract(own, merge_spans([s for s in stretches if overlap_fraction([s], elsewhere) > 0.5]))
        if own:
            out.setdefault(track, {})[label] = own
    return out


class EcapaEmbedder:
    """SpeechBrain ECAPA-TDNN (192-dim). Heavy imports and the model load happen on first use."""

    def __init__(self):
        self._model = None

    def _load(self):
        models = Path(current_app.config['PATHS']['data']) / 'enrichment' / 'models'
        # The image's app user has no writable home, and Hugging Face/torch cache under ~ by
        # default: keep every model download in the data dir (an explicit setting still wins).
        for var, sub in (('HF_HOME', 'huggingface'), ('TORCH_HOME', 'torch'), ('XDG_CACHE_HOME', 'cache')):
            os.environ.setdefault(var, str(models / sub))
        try:
            import torch
            from speechbrain.inference.speaker import EncoderClassifier
        except ImportError as e:
            raise EmbedderUnavailable(e) from e
        torch.set_num_threads(4)
        savedir = models / 'spkrec-ecapa'
        self._model = EncoderClassifier.from_hparams(
            source=MODEL_SOURCE, savedir=str(savedir), run_opts={'device': 'cpu'})

    def embed(self, wav_path, spans_by_label):
        try:
            import numpy as np
            import soundfile as sf
            import torch
        except ImportError as e:
            raise EmbedderUnavailable(e) from e
        if self._model is None:
            self._load()
        audio, sr = sf.read(str(wav_path), dtype='float32')
        if audio.ndim > 1:
            audio = audio.mean(axis=1)
        out = {}
        for label, spans in spans_by_label.items():
            parts = [audio[int(s * sr):int(e * sr)] for s, e in merge_spans(spans, pad=SPAN_PAD_S)]
            samples = np.concatenate(parts) if parts else np.zeros(0, dtype='float32')
            if samples.size == 0:
                continue
            with torch.no_grad():
                emb = self._model.encode_batch(torch.from_numpy(samples).unsqueeze(0)).squeeze().numpy()
            out[label] = [float(x) for x in emb]
        return out


class EmbedAdapter(Adapter):
    provider = 'speechbrain'
    model = 'spkrec-ecapa-voxceleb'
    prompt_version = '1'

    def __init__(self, embedder=None):
        self.embedder = embedder or EcapaEmbedder()

    def run(self, inp):
        from ...corrections.service import effective_transcript
        transcript = effective_transcript(inp.video_id) or {}
        spans, vectors = voice_spans(transcript.get('words', [])), {}
        with tempfile.TemporaryDirectory(prefix='embed-') as tmp:
            for track, cuts in voice_sources(inp.prerequisites.get('scribe'), transcript).items():
                wav = Path(tmp) / f'{inp.video_id}-{track}.wav'
                extract_wav(inp.media_path, wav, track)
                vectors.update(self.embedder.embed(wav, cuts))
        replace_speakers(inp.video_id, {
            label: {'spans': [list(s) for s in sp], 'embedding': vectors.get(label)}
            for label, sp in spans.items()}, transcript)
        learn_after_embed(inp.video_id)  # committed with the step's result
        summary = {'speakers': {label: {'embedded': label in vectors, 'dim': len(vectors.get(label) or [])}
                                for label in spans}}
        return summary, summary


ADAPTER = EmbedAdapter()
register_step('embed', prerequisites=('scribe',), adapter=ADAPTER)
