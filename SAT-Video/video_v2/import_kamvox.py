r"""Voice made on KamVox -> voice_km/<id>.wav + <id>.cues.json (start of every sentence) for make_video.py.

KamVox reads at most 5000 characters, so the narration is given as 3 part files (made by `import_kamvox.py parts`):
  KamVox_part1.txt .. KamVox_part3.txt  ->  user saves  voice_kamvox/part1.wav .. part3.wav
Each long part recording is cut back into its scenes: it is lined up (DTW on MFCC, librosa) with the Microsoft
draft of the same text (voice_draft/, make_draft_voice.py), every sentence start of the draft is mapped onto the
recording and snapped to the nearest real pause. Tested on the cloned voice: all scene cuts exact, sentence starts
within ~0.6 s. Without librosa or the draft it falls back to pause/text-length matching (less reliable).
Also accepted, per scene: voice_kamvox/<id>.wav or 01.wav .. 33.wav (paragraph order of KamVox_clean.txt),
split scenes as <name>_1.wav, <name>_2.wav ...

  ..\..\video-tool\tools\voxcpm-venv\Scripts\python.exe import_kamvox.py parts     # write the KamVox_part*.txt files
  ..\..\video-tool\tools\voxcpm-venv\Scripts\python.exe import_kamvox.py           # import -> voice_km/ (needs librosa)
  $env:VOICE_DIR="voice_km"; python make_video.py render ..\SAT_v2_KH.mp4
"""
import json
import sys
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent.parent / 'video-tool'))
import voice  # noqa: E402

SRC, OUT, SR = HERE / 'voice_kamvox', HERE / 'voice_km', 48000
HOP = 0.02            # analysis frame, s
MAX_PART = 4500       # characters per KamVox part (KamVox limit 5000, keep a margin)


def paragraphs() -> list:
    """The 33 narration texts exactly as given to KamVox (abbreviations spelled out, numbers in words)."""
    p = [x.strip() for x in (HERE / 'KamVox_clean.txt').read_text(encoding='utf-8').split('\n\n') if x.strip()]
    ids = [n['id'] for n in json.loads((HERE / 'narration.json').read_text(encoding='utf-8'))]
    assert len(p) == len(ids), f'KamVox_clean.txt has {len(p)} paragraphs, narration.json {len(ids)} scenes'
    return list(zip(ids, p))


def sentences(text: str) -> list:
    return [s for s, end in voice.split_km(text, 10 ** 6) if end != 'phrase'] or [text]


def part_plan(paras: list) -> list:
    """Split the scenes into as few parts as KamVox allows, balanced, cut only between scenes."""
    sep = 2  # blank line between paragraphs
    total = sum(len(t) + sep for _, t in paras)
    n = -(-total // MAX_PART)
    while True:
        target, parts, cur, size = total / n, [], [], 0
        for i, (sid, t) in enumerate(paras):
            add = len(t) + sep
            left = len(paras) - i
            if cur and (size + add > MAX_PART or (size + add / 2 > target and len(parts) < n - 1 and left >= n - len(parts) - 1)):
                parts.append(cur)
                cur, size = [], 0
            cur.append(sid)
            size += add
        parts.append(cur)
        if len(parts) <= n and all(sum(len(dict(paras)[s]) + sep for s in p) <= MAX_PART for p in parts):
            return parts
        n += 1


def write_parts():
    paras = paragraphs()
    text = dict(paras)
    plan = part_plan(paras)
    for k, ids in enumerate(plan, 1):
        body = '\n\n'.join(text[i] for i in ids) + '\n'
        (HERE / f'KamVox_part{k}.txt').write_text(body, encoding='utf-8')
        print(f'KamVox_part{k}.txt  {len(body):5} characters  {len(ids):2} scenes  ({ids[0]} .. {ids[-1]})')
    (HERE / 'kamvox_parts.json').write_text(json.dumps(plan, indent=1))


# ---------------------------------------------------------------- audio helpers
def decode(p: Path) -> np.ndarray:
    with tempfile.TemporaryDirectory() as d:
        w = Path(d) / 'a.wav'
        voice._ff('-i', str(p), '-ac', '1', '-ar', str(SR), str(w))
        a, _ = sf.read(w, dtype='float32')
    return a


def trim(a: np.ndarray):
    """-> (trimmed audio, offset of the trimmed start in seconds)"""
    if not len(a):
        return a, 0.0
    loud = np.where(np.abs(a) > 0.02 * np.abs(a).max())[0]
    if not len(loud):
        return a, 0.0
    s = max(0, loud[0] - int(.05 * SR))
    return a[s: loud[-1] + int(.08 * SR)], s / SR


def pauses(a: np.ndarray, min_len: float):
    """Interior quiet runs -> list of (start s, end s)."""
    hop = int(HOP * SR)
    n = len(a) // hop
    rms = np.sqrt(np.mean(a[:n * hop].reshape(n, hop) ** 2, axis=1))
    quiet = rms < max(1e-4, np.percentile(rms, 95) * 0.06)
    out, i = [], 0
    while i < n:
        if quiet[i]:
            j = i
            while j < n and quiet[j]:
                j += 1
            if (j - i) * HOP >= min_len and i > 0 and j < n:
                out.append((i * HOP, j * HOP))
            i = j
        else:
            i += 1
    return out


def weights(sid: str, sents: list):
    """Relative length of each sentence: from the Microsoft draft voice of the same text (voice_draft/, much better
    than text length: spelled-out letters, English words), else from the number of characters."""
    w = HERE / 'voice_draft' / f'{sid}.wav'
    c = HERE / 'voice_draft' / f'{sid}.cues.json'
    if w.exists() and c.exists():
        cues = json.loads(c.read_text())
        if len(cues) == len(sents):
            end = sf.info(str(w)).duration
            return [b - a for a, b in zip(cues, cues[1:] + [end])], 0.25
    return [len(s) + 6 for s in sents], 0.35     # +6 chars ~ the pause after a sentence


def align(a: np.ndarray, w: list, sig: float = 0.35):
    """Choose one pause after each sentence but the last.
    Score: reward long pauses, penalise sentence durations far from their expected share (w) of the recording.
    -> list of chosen pauses (start, end), len = len(w) - 1."""
    S = len(w)
    if S == 1:
        return []
    cand = pauses(a, 0.12)
    if len(cand) < S - 1:
        raise RuntimeError(f'only {len(cand)} pauses for {S} sentences')
    T = len(a) / SR
    w = np.array(w, float)
    exp = T * w / w.sum()                        # expected duration of each sentence (incl. its pause)
    mid = np.array([(s + e) / 2 for s, e in cand])
    plen = np.minimum(np.array([e - s for s, e in cand]), 1.2)
    C, SIG, W = len(cand), sig, 9.0
    INF = 1e18
    dp = np.full((S - 1, C), INF)
    back = np.zeros((S - 1, C), int)
    dp[0] = (np.log(np.maximum(mid, 1e-3) / exp[0]) / SIG) ** 2 - W * plen
    for k in range(1, S - 1):
        for j in range(k, C):
            d = mid[j] - mid[:j]
            c = dp[k - 1, :j] + (np.log(np.maximum(d, 1e-3) / exp[k]) / SIG) ** 2
            b = int(np.argmin(c))
            dp[k, j] = c[b] - W * plen[j]
            back[k, j] = b
    last = dp[S - 2] + (np.log(np.maximum(T - mid, 1e-3) / exp[S - 1]) / SIG) ** 2
    j = int(np.argmin(last))
    pick = [j]
    for k in range(S - 2, 0, -1):
        j = back[k, j]
        pick.append(j)
    return [cand[j] for j in reversed(pick)]


def draft_ref(scenes: list):
    """Microsoft draft of the same scenes, joined like one recording -> (audio, sentence start times) or None."""
    parts, starts, t = [], [], 0.0
    for sid, ss in scenes:
        w, c = HERE / 'voice_draft' / f'{sid}.wav', HERE / 'voice_draft' / f'{sid}.cues.json'
        if not (w.exists() and c.exists()):
            return None
        cues = json.loads(c.read_text())
        if len(cues) != len(ss):
            return None
        a, off = trim(decode(w))
        starts += [t + max(0.0, x - off) for x in cues]
        parts += [a, np.zeros(int(.45 * SR), 'float32')]
        t += len(a) / SR + .45
    return np.concatenate(parts[:-1]), starts


def feats(a: np.ndarray, hop_s: float):
    import librosa
    y = a[::3]                                   # 48 kHz -> 16 kHz
    m = librosa.feature.mfcc(y=y, sr=16000, n_mfcc=14, n_fft=1024, hop_length=int(16000 * hop_s))
    m = (m - m.mean(axis=1, keepdims=True)) / (m.std(axis=1, keepdims=True) + 1e-6)
    m[0] *= 0.5                                  # loudness counts, but less than the sound itself
    return m


def dtw_cuts(a: np.ndarray, ref: np.ndarray, ref_starts: list):
    """Line the recording up with the draft of the same text (DTW on MFCC), map every sentence start of the draft
    onto the recording, then snap it to the nearest real pause. -> list of (pause start, pause end) like align()."""
    import librosa
    hop = 0.08
    X, Y = feats(ref, hop), feats(a, hop)
    _, wp = librosa.sequence.dtw(X=X, Y=Y, metric='euclidean', subseq=False)
    wp = wp[::-1]
    cand = pauses(a, 0.10)
    out, last = [], 0.0
    for r in ref_starts[1:]:
        fr = int(round(r / hop))
        ys = wp[wp[:, 0] == min(fr, wp[-1, 0]), 1]
        est = float(np.median(ys)) * hop if len(ys) else r * len(a) / len(ref)
        near = [(abs(e - est), s, e) for s, e in cand if e > last + .3 and abs(e - est) < 1.2]
        if near:
            _, s, e = min(near, key=lambda x: x[0] - 0.4 * min(x[2] - x[1], 1.0))   # close, and prefer longer pauses
        else:
            s, e = est - .1, est
        out.append((s, e))
        last = e
    return out


def split_part(a: np.ndarray, scenes: list) -> dict:
    """scenes = [(id, [sentences])] in order -> {id: (audio, cues relative to that audio)}"""
    flat = [(sid, s) for sid, ss in scenes for s in ss]
    ref = draft_ref(scenes)
    try:
        import librosa  # noqa: F401
    except ImportError:
        ref = None
    if ref is not None:
        cuts = dtw_cuts(a, *ref)
    else:
        cuts = align(a, [len(s) + 6 for _, s in flat])
    starts = [0.0] + [e - .04 for _, e in cuts]                  # sentence starts in the part
    ends = [s + .08 for s, _ in cuts] + [len(a) / SR]            # sentence ends
    out, i = {}, 0
    for sid, ss in scenes:
        j = i + len(ss) - 1
        t0 = 0.0 if i == 0 else (cuts[i - 1][0] + cuts[i - 1][1]) / 2
        t1 = len(a) / SR if j == len(flat) - 1 else (cuts[j][0] + cuts[j][1]) / 2
        seg, off = trim(a[int(t0 * SR): int(t1 * SR)])
        base = t0 + off
        cues = [max(0.0, round(starts[k] - base, 3)) for k in range(i, j + 1)]
        cues[0] = 0.0
        out[sid] = (seg, cues)
        i = j + 1
    return out


def cues_by_pauses(a: np.ndarray, sid: str, sents: list) -> list:
    if len(sents) <= 1:
        return [0.0]
    ref = draft_ref([(sid, sents)])
    try:
        import librosa  # noqa: F401
    except ImportError:
        ref = None
    cuts = dtw_cuts(a, *ref) if ref is not None else align(a, *weights(sid, sents))
    return [0.0] + [round(e - .04, 3) for _, e in cuts]


# ---------------------------------------------------------------- import
def collect() -> dict:
    """{scene id: (audio, cues)} from whatever KamVox files are in voice_kamvox/."""
    paras = paragraphs()
    got = {}
    plan_f = HERE / 'kamvox_parts.json'
    if plan_f.exists():
        text = dict(paras)
        for k, ids in enumerate(json.loads(plan_f.read_text()), 1):
            f = SRC / f'part{k}.wav'
            if f.exists():
                a, _ = trim(decode(f))
                got.update(split_part(a, [(i, sentences(text[i])) for i in ids]))
                print(f'part{k}.wav  {len(a) / SR:6.1f}s  -> {len(ids)} scenes', flush=True)
    gap = np.zeros(int(.45 * SR), dtype='float32')
    for idx, (sid, t) in enumerate(paras, 1):
        for name in (sid, f'{idx:02d}', str(idx)):
            one = SRC / f'{name}.wav'
            parts = sorted(SRC.glob(f'{name}_*.wav'),
                           key=lambda p: int(p.stem.rsplit('_', 1)[1]) if p.stem.rsplit('_', 1)[1].isdigit() else 0)
            files = [one] if one.exists() else parts
            if files:   # a single-scene file wins over the part recording (retakes)
                a = np.concatenate([x for f in files for x in (trim(decode(f))[0], gap)][:-1])
                got[sid] = (a, cues_by_pauses(a, sid, sentences(t)))
                break
    return got


def main():
    OUT.mkdir(exist_ok=True)
    got = collect()
    missing = []
    pad = np.zeros(int(.15 * SR), dtype='float32')
    for sid, t in paragraphs():
        if sid not in got:
            missing.append(sid)
            continue
        a, cs = got[sid]
        with tempfile.TemporaryDirectory() as d:
            raw = Path(d) / 'raw.wav'
            sf.write(raw, np.concatenate([pad, a, pad]), SR)
            voice._ff('-i', str(raw), '-af', voice.FINISH_PLAIN, '-ar', '48000', '-ac', '1', str(OUT / f'{sid}.wav'))
        (OUT / f'{sid}.cues.json').write_text(json.dumps([round(c + .15, 3) for c in cs]))
        print(f'{sid:12} {len(a) / SR:6.1f}s  {len(cs)} sentences  cues {cs}', flush=True)
    print('MISSING:', ', '.join(missing) if missing else 'none')


if __name__ == '__main__':
    write_parts() if sys.argv[1:] == ['parts'] else main()
