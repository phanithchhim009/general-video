"""Khmer voice for the Security Awareness Training v2 video, in the user's chosen voice (2026-11-26):
voice_ref.wav ("សួស្តីអ្នកទាំងអស់..." made with VoxCPM2 on KamVox) is cloned with the open VoxCPM2 model on this PC.

  ..\\..\\video-tool\\tools\\voxcpm-venv\\Scripts\\python.exe make_voice.py            -> voice/<id>.wav + <id>.cues.json + durations.json
  ..\\..\\video-tool\\tools\\voxcpm-venv\\Scripts\\python.exe make_voice.py test "text"  -> voice/_test.wav

Every sentence is spoken on its own (natural rise and fall, stable voice), then joined with breathing pauses;
<id>.cues.json = start of every sentence (s), used by deck.html (data-cue) and the subtitles.
Phrases are cached in voice/_cache (delete a scene's wav to rebuild it; changed sentences are the only ones re-made).
Numbers are written as Khmer words (video-tool/voice.py km_normalize). CPU only: slow but offline after the download.
"""
import hashlib
import json
import os
import random
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).parent
TOOL = HERE.parent.parent / 'video-tool'
os.environ.setdefault('HF_HOME', str(TOOL / 'tools' / 'hf-cache'))
sys.path.insert(0, str(TOOL))
import numpy as np  # noqa: E402
import soundfile as sf  # noqa: E402
import voice  # noqa: E402  (km_normalize, split_km, finish chain, ffmpeg)

REF = HERE / os.environ.get('VOX_REF', 'voice_ref.wav')
STEPS = int(os.environ.get('VOX_STEPS', '10'))
OUT = HERE / 'voice'
CACHE = OUT / '_cache'
PAUSE = {'phrase': 0.16, 'sentence': 0.38, 'question': 0.45, 'paragraph': 0.65}
# English words the model reads better spelled out
SAY = {'GRC': 'G R C', 'BYOD': 'B Y O D', 'MFA': 'M F A', 'EDR': 'E D R', 'OTP': 'O T P', 'SMS': 'S M S', 'USB': 'U S B',
       'IT Helpdesk': 'I T Helpdesk', 'IT': 'I T', 'OS': 'O S', 'PCI DSS': 'P C I, D S S', 'HTTPS': 'H T T P S', 'https': 'H T T P S',
       'HTTP': 'H T T P', 'EXE': 'E X E', 'BAT': 'B A T', 'VBS': 'V B S', 'HTML': 'H T M L', 'SCR': 'S C R', 'PDF': 'P D F', 'QR': 'Q R'}

_model = None


def model():
    global _model
    if _model is None:
        import truststore
        truststore.inject_into_ssl()
        import torch
        torch.set_num_threads(os.cpu_count() or 4)
        from voxcpm import VoxCPM
        import voxcpm.model.voxcpm2 as vm
        from huggingface_hub import snapshot_download
        path = Path(snapshot_download('openbmb/VoxCPM2', local_files_only=True)) / 'model.safetensors'
        # 16 GB laptop: build the 2B model directly in bfloat16 (4.6 GB) instead of float32 (9 GB) then converting,
        # and stream the weights in one tensor at a time (the library maps the whole 4.6 GB file at once: no memory left)
        torch.set_default_dtype(torch.bfloat16)
        vm.load_file, orig = (lambda *a, **k: {}), vm.load_file
        try:
            _model = VoxCPM.from_pretrained('openbmb/VoxCPM2', load_denoiser=False, optimize=False, device='cpu')
        finally:
            torch.set_default_dtype(torch.float32)
            vm.load_file = orig
        n, total = stream_load(_model.tts_model, path)
        print(f'weights: {n}/{total} tensors loaded', flush=True)
    return _model


def stream_load(module, path: Path):
    import struct
    import torch
    DT = {'BF16': torch.bfloat16, 'F32': torch.float32, 'F16': torch.float16, 'I64': torch.int64, 'I32': torch.int32}
    sd = module.state_dict()
    n = 0
    with open(path, 'rb') as f:
        size = struct.unpack('<Q', f.read(8))[0]
        hdr = json.loads(f.read(size))
        base = 8 + size
        keys = [k for k in hdr if k != '__metadata__']
        for k in keys:
            if k not in sd:
                continue
            a, b = hdr[k]['data_offsets']
            f.seek(base + a)
            t = torch.frombuffer(bytearray(f.read(b - a)), dtype=DT[hdr[k]['dtype']]).reshape(hdr[k]['shape'])
            with torch.no_grad():
                sd[k].copy_(t)
            n += 1
    missing = [k for k in sd if k not in hdr and not k.startswith('audio_vae.')]
    if missing:
        print('not in the weights file:', missing[:8], flush=True)
    return n, len(keys)


def _unused():
    return _model


def prep(text: str) -> str:
    for w, s in sorted(SAY.items(), key=lambda kv: -len(kv[0])):
        text = re.sub(rf'(?<![A-Za-z]){re.escape(w)}(?![A-Za-z])', s, text)
    return voice.km_normalize(text, {})


def clip(text: str) -> tuple[np.ndarray, int]:
    """One phrase in the cloned voice (cached)."""
    CACHE.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha1(f'v1|{REF.stat().st_size}|{STEPS}|{text}'.encode()).hexdigest()[:16]
    f = CACHE / f'{key}.wav'
    if not f.exists():
        m = model()
        t0 = time.time()
        wav = m.generate(text=text, reference_wav_path=str(REF), cfg_value=2.0, inference_timesteps=STEPS)
        sr = m.tts_model.sample_rate
        sf.write(f.with_suffix('.part.wav'), np.asarray(wav, dtype='float32'), sr)
        f.with_suffix('.part.wav').replace(f)
        print(f'    {len(wav) / sr:5.1f}s audio in {time.time() - t0:5.0f}s  {text[:50]}', flush=True)
    a, sr = sf.read(f, dtype='float32')
    return a, sr


def trim(a: np.ndarray, sr: int, margin: float = 0.05) -> np.ndarray:
    loud = np.where(np.abs(a) > 0.015 * max(1e-3, np.abs(a).max()) * 4)[0]
    if len(loud) == 0:
        return a
    m = int(margin * sr)
    return a[max(0, loud[0] - m): loud[-1] + m]


def level(a: np.ndarray, target: float = 0.09) -> np.ndarray:
    rms = float(np.sqrt(np.mean(np.square(a)))) if len(a) else 0.0
    return a if rms < 1e-4 else (a * (target / rms)).astype('float32')


def speak(text: str, out: Path, seed: int = 7) -> float:
    rnd = random.Random(seed)
    parts = voice.split_km(text.translate(voice.KM_DIGITS), 200)
    pieces, cues, length, sr, new = [], [], 0, None, True
    for i, (phrase, end) in enumerate(parts):
        a, sr = clip(prep(phrase))
        a = level(trim(a, sr))
        if new:
            cues.append(round(length / sr, 3))
        pieces.append(a)
        length += len(a)
        if i < len(parts) - 1:
            gap = np.zeros(int((PAUSE[end] + rnd.uniform(-0.04, 0.05)) * sr), dtype='float32')
            pieces.append(gap)
            length += len(gap)
        new = end != 'phrase'
    audio = np.concatenate(pieces)
    # same studio finish as the other videos (pad 0.15 s, EQ, de-ess, compress, -16 LUFS, 48 kHz mono)
    import tempfile
    pad = np.zeros(int(0.15 * sr), dtype='float32')
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as d:
        raw = Path(d) / 'raw.wav'
        sf.write(raw, np.concatenate([pad, audio, pad]), sr)
        voice._ff('-i', str(raw), '-af', voice.FINISH, '-ar', '48000', '-ac', '1', str(out))
    out.with_suffix('.cues.json').write_text(json.dumps([round(c + 0.15, 3) for c in cues]))
    info = sf.info(out)
    return info.frames / info.samplerate


if __name__ == '__main__':
    if len(sys.argv) > 2 and sys.argv[1] == 'test':
        print(f"{speak(sys.argv[2], OUT / '_test.wav'):.1f}s -> voice/_test.wav")
        sys.exit(0)
    lines = json.loads((HERE / 'narration.json').read_text(encoding='utf-8'))
    only = sys.argv[1].split(',') if len(sys.argv) > 1 else None
    durations = {}
    for n in lines:
        wav = OUT / f"{n['id']}.wav"
        if (not only or n['id'] in only) and not wav.exists():
            print(f"{n['id']} ...", flush=True)
            speak(n['say'], wav)
        if wav.exists():
            info = sf.info(wav)
            durations[n['id']] = round(info.frames / info.samplerate, 2)
            print(f"{n['id']:12} {durations[n['id']]:6.1f}s", flush=True)
    (OUT / 'durations.json').write_text(json.dumps(durations, indent=2))
    print(f'voice total {sum(durations.values()):.0f}s')
