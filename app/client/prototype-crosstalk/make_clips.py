"""PROTOTYPE, throwaway (#100). Builds media/<clip>/ from made-up conversations: spoken audio (piper), a plain
video, and the Clip Context as Fireshare would answer it once Mic and Voice are transcribed separately (#95).
Usage: <python with piper-tts> make_clips.py <folder with the piper voices>
Every name and sentence is invented. Word times are shared out by letters, so they are off by up to ~0.1 s."""
import ast, json, random, subprocess, sys, wave
from bisect import bisect_left, bisect_right
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
from piper_tts import PiperVoice, SynthesisConfig

HERE, VOICES, R = Path(__file__).parent, Path(sys.argv[1]), 48000
# The server's own merge rules, read from its source so that nothing else of the server is needed.
src = (HERE / '../../server/fireshare/enrichment/steps/scribe.py').read_text()
ns = {'bisect_left': bisect_left, 'bisect_right': bisect_right, 'TURN_GAP_S': 2.0, 'SENTENCE_GAP_S': 0.8}
for n in ast.parse(src).body:
    if isinstance(n, ast.FunctionDef) and n.name in ('group_turns', 'join_sentences'):
        exec(ast.unparse(n), ns)

PEOPLE = {  # letter -> name, voice, length scale, label on Tracks, label on the Mix
    'J': ('Jonas', 'de_DE-thorsten-medium', 0.80, 'mic', 'speaker_0'),
    'L': ('Lena', 'de_DE-kerstin-low', 0.80, 'speaker_1', 'speaker_1'),
    'T': ('Tim', 'de_DE-karlsson-low', 0.78, 'speaker_2', 'speaker_2'),
    'M': ('Murat', 'de_DE-pavoque-low', 0.78, 'speaker_3', 'speaker_3'),
}
# (who, when, text): a number is seconds after the end of the line before (negative: talks over it),
# '@n' is seconds after the start of the last line marked with '*'.
BUSY = [
    ('J', 1, '*Leute, Leute, da kommt einer von links, passt auf, der hat die Schrotflinte!'),
    ('L', '@1.2', 'Wo denn?'), ('T', '@2.0', 'Ich seh nichts, ich seh gar nichts.'), ('M', '@2.6', 'Links ist doch keiner.'),
    ('J', -0.6, '*Doch, hinter dem Auto! Hinter dem roten Auto, Murat, dreh dich um, dreh dich um!'),
    ('M', '@0.9', 'Welches Auto?'), ('L', '@1.6', 'Oh Gott, oh Gott, oh Gott.'), ('T', '@2.4', 'Ich komm rüber, ich bin gleich da.'), ('M', '@3.4', 'Ah, ich bin tot. Ich bin einfach tot.'),
    ('L', -0.9, '*Nein! Tim, hol ihn hoch, hol ihn hoch, ich geb dir Deckung!'),
    ('T', '@0.5', 'Ja, ja, ja, mach ich doch.'), ('J', '@0.8', 'Ich hab keine Munition mehr. Hat jemand Munition? Irgendjemand?'), ('M', '@2.2', 'Ich lieg hier, nimm meine.'),
    ('T', 0.2, '*Warte, warte, ich werf eine Granate, geht alle weg da!'),
    ('L', '@1.0', 'Nicht auf uns!'), ('J', '@1.3', 'Tim, nein, nicht hier drin!'), ('M', '@2.0', 'Oh nein.'),
    ('J', 0.7, '*Du hast uns alle umgebracht. Alle. Mit einer Granate.'),
    ('L', '@0.6', 'Ich kann nicht mehr.'), ('T', '@1.5', 'Das war Absicht, das war Taktik.'), ('M', '@2.1', 'Taktik, sagt er.'),
]
ORDINARY = [
    ('J', 1, 'So, was machen wir jetzt? Nochmal die gleiche Karte?'), ('L', 0.4, 'Können wir machen, aber diesmal nehmen wir den Aufzug.'),
    ('T', 0.3, '*Der Aufzug ist doch kaputt, seit dem letzten Update geht der nicht mehr, da bleibst du einfach drin stecken.'), ('L', '@2.4', 'Echt?'),
    ('J', 0.3, 'Dann halt die Treppe.'), ('M', 0.5, 'Ich brauch noch zwei Minuten, ich hol mir was zu trinken.'), ('J', -0.2, 'Ja, mach mal.'),
    ('L', 1.2, 'Hast du eigentlich den Film gesehen, den ich dir geschickt hab?'),
    ('J', 0.3, '*Noch nicht, ich hatte am Wochenende keine Zeit, wir waren bei meinen Eltern und da gibt es quasi kein Internet.'), ('L', '@1.9', 'Ach stimmt.'), ('T', '@3.6', 'Klassiker.'),
    ('L', 0.5, 'Der ist wirklich gut, du musst den bis zum Ende schauen.'), ('T', 0.2, 'Verrat nichts!'), ('L', 0.1, 'Ich verrat doch gar nichts.'),
    ('M', 1.6, 'So, bin wieder da. Was hab ich verpasst?'), ('J', 0.3, 'Nichts. Wir nehmen die Treppe.'),
]
BLEED = [
    ('L', 1, 'Jonas, hast du den Schlüssel?'), ('J', 0.3, 'Welchen Schlüssel?'),
    ('T', 0.2, 'Den für den Keller, der lag doch oben auf dem Tisch, den solltest du mitnehmen.'),
    ('J', -0.5, 'Davon hat mir keiner was gesagt.'), ('M', 0.2, 'Doch, das haben wir dreimal gesagt. Dreimal, Jonas.'),
    ('L', 0.4, 'Dann müssen wir jetzt nochmal komplett hoch, an dem Monster vorbei, durch die Küche und wieder zurück.'),
    ('J', 0.3, 'Ich geh schon, ich geh schon.'), ('T', -0.4, 'Nimm wenigstens die Taschenlampe mit.'),
    ('J', 1.5, '*Okay, ich bin in der Küche. Hier ist alles dunkel, ich seh überhaupt nichts, und irgendwas atmet hier.'),
    ('L', '@2.0', 'Das bin ich, mein Mikro ist an.'), ('M', '@3.8', 'Hinter dir, Jonas, hinter dir!'),
    ('J', 0.2, 'Wo? Wo denn?'), ('T', -0.3, 'Lauf einfach, lauf, lauf, lauf!'),
    ('M', 0.6, 'Und weg ist er. Mit dem Schlüssel, nehm ich mal an.'), ('L', 0.3, 'Dann fangen wir wohl wieder von vorne an.'),
    ('J', 0.5, 'Ich hatte ihn nicht mal gefunden.'),
]
CLIPS = {'busy': ('Everyone at once', BUSY), 'ordinary': ('Ordinary conversation', ORDINARY), 'bleed': ('Open speakers', BLEED)}
WRONG = {'Schlüssel': 'Schüssel', 'Keller': 'Teller', 'dreimal': 'drei Mal', 'Küche': 'Kirche', 'Monster': 'Muster', 'Taschenlampe': 'Tischlampe', 'Mikro': 'Micro', 'vorne': 'worden'}

_v = {}
def speak(who, text):
    _, name, scale, *_ = PEOPLE[who]
    v = _v.setdefault(name, PiperVoice.load(VOICES / f'{name}.onnx'))
    chunks = list(v.synthesize(text, SynthesisConfig(length_scale=scale)))
    a = np.concatenate([c.audio_float_array for c in chunks])
    rate = chunks[0].sample_rate
    a = np.interp(np.arange(int(len(a) * R / rate)) * rate / R, np.arange(len(a)), a)
    loud = np.flatnonzero(np.abs(a) > 0.02)
    return a[max(0, loud[0] - 500):loud[-1] + 2000]

def words_of(text, start, dur):
    ws = text.split()
    size = [len(w) + 1.5 + (4 if w[-1] in '.!?' else 1.5 if w[-1] == ',' else 0) for w in ws]
    size[-1] = len(ws[-1]) + 1.5
    t, out = start, []
    for w, s in zip(ws, size):
        d = dur * s / sum(size)
        out.append({'text': w, 'start': round(t, 2), 'end': round(t + d * (len(w) + 1) / s, 2)})
        t += d
    return out

def one_reply(words):
    """MAI never overlaps words in one reply: where two talk at once it alternates."""
    ws = sorted((dict(w) for w in words), key=lambda w: w['start'])
    for a, b in zip(ws, ws[1:]):
        if b['start'] < a['start'] + 0.04:
            b['start'] = round(a['start'] + 0.04, 2)
        a['end'] = min(a['end'], b['start'])
        b['end'] = max(b['end'], round(b['start'] + 0.04, 2))
    return ws

def context(cid, title, dur, words, labels, laughs):
    words = ns['join_sentences'](sorted(words, key=lambda w: w['start']))
    speakers = [{'label': PEOPLE[p][labels], 'name': PEOPLE[p][0], 'person_id': i + 1, 'status': 'confirmed', 'score': None, 'has_voice': True}
                for i, p in enumerate(PEOPLE) if any(w['speaker'] == PEOPLE[p][labels] for w in words)]
    turns = ns['group_turns'](words)
    done = {'status': 'done', 'finished_at': '2026-12-27T21:20:00Z', 'error': None, 'warning': None}
    print(f"{cid:14} {len(words):3} words {len(turns):3} turns, {sum(any(a is not b and a['start'] < b['start'] < a['end'] for a in turns) for b in turns)} start inside another")
    return {'clip': {'id': cid, 'title': title, 'duration': dur, 'start_time': None, 'end_time': None},
            'transcript': {'language': 'deu', 'speakers': speakers, 'turns': turns, 'words': words, 'correction': None},
            'visual': None, 'audio_cues': [{'source': 'scribe', 'kind': 'laughter', 't': a, 'end': b} for a, b in laughs],
            'steps': {s: done for s in ('ebur128', 'scribe', 'embed', 'gemini')}, 'review': {'state': 'awaiting_review'}, 'hints': None}

def build(cid):
    title, lines = CLIPS[cid]
    rnd, spoken, prev_end, mark, own = random.Random(7), [], 0.0, 0.0, {}
    for who, when, text in lines:
        a = speak(who, text.lstrip('*'))
        start = mark + float(when[1:]) if isinstance(when, str) else prev_end + when
        start = max(start, own.get(who, 0) + 0.08)
        if text[0] == '*':
            mark = start
        end = start + len(a) / R
        own[who], prev_end = end, max(prev_end, end)
        spoken.append((who, start, a, words_of(text.lstrip('*'), start, len(a) / R)))
    dur = round(prev_end + 1.5, 2)
    audio = {p: np.zeros(int(dur * R) + R) for p in PEOPLE}
    for who, start, a, _ in spoken:
        i = int(start * R); audio[who][i:i + len(a)] += a
    def heard(p, label):
        return [{**w, 'speaker': label, **({'unsure': True} if rnd.random() < 0.07 else {})} for who, _, _, ws in spoken if who == p for w in ws]
    mic = heard('J', 'mic')
    if cid == 'bleed':  # friends from the loudspeakers: later, quieter, some lost under the Recorder's own voice, some misheard
        for p in 'LTM':
            for w in heard(p, 'mic'):
                under = any(m['start'] < w['end'] and w['start'] < m['end'] for m in mic if 'echo' not in m)
                if rnd.random() < (0.6 if under else 0.1):
                    continue
                bare = w['text'].strip('.,!?')
                mic.append({**w, 'text': w['text'].replace(bare, WRONG.get(bare, bare)), 'start': round(w['start'] + 0.06, 2), 'end': round(w['end'] + 0.06, 2), 'echo': True,
                            **({'unsure': True} if bare in WRONG or rnd.random() < 0.15 else {})})
    voice = [w for p in 'LTM' for w in heard(p, PEOPLE[p][3])]
    merged = one_reply(mic) + one_reply(voice)
    out = HERE / 'media' / cid; out.mkdir(parents=True, exist_ok=True)
    laughs = [[round(dur - 2.2, 2), round(dur - 1.2, 2)]]
    (out / 'context.json').write_text(json.dumps(context(cid, title, dur, merged, 3, laughs), ensure_ascii=False, indent=1))
    mix = one_reply([w for p in PEOPLE for w in heard(p, PEOPLE[p][4])])
    if cid != 'bleed':
        (out / 'context-mix.json').write_text(json.dumps(context(cid + ' (mix)', title, dur, mix, 4, laughs), ensure_ascii=False, indent=1))
    pan = {'J': (1, 1), 'L': (1, .7), 'T': (.7, 1), 'M': (.85, .85)}
    st = np.stack([sum(audio[p] * pan[p][c] for p in PEOPLE) for c in (0, 1)], 1)
    st = (st / np.abs(st).max() * 0.9 * 32767).astype('<i2')
    with wave.open(str(out / 'mix.wav'), 'wb') as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(R); w.writeframes(st.tobytes())
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', f'gradients=s=960x540:r=30:d={dur}:c0=0x14213d:c1=0x3a2a4d:speed=0.02', '-i', out / 'mix.wav',
                    '-c:v', 'libx264', '-preset', 'veryfast', '-pix_fmt', 'yuv420p', '-g', '30', '-c:a', 'aac', '-b:a', '128k', '-t', str(dur), '-movflags', '+faststart', out / 'video.mp4'], check=True)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', '1', '-i', out / 'video.mp4', '-frames:v', '1', out / 'poster.jpg'], check=True)

for c in CLIPS:
    build(c)
