"""Quick draft voice (Microsoft km-female, like v1.2) in voice_draft/: only to lay out and preview the animations
while the cloned voice (make_voice.py, hours on CPU) is being made. Not used for the final video."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent.parent / 'video-tool'))
import voice  # noqa: E402

out = HERE / 'voice_draft'
for n in json.loads((HERE / 'narration.json').read_text(encoding='utf-8')):
    wav = out / f"{n['id']}.wav"
    if not wav.exists():
        print(f"{n['id']:12} {voice.say('km-female', n['say'], wav, 'natural', en='same'):6.1f}s", flush=True)
