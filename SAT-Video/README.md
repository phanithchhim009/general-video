# Security Awareness Training v1.2 — Khmer video

Made only from `Security Awareness Training_V1.2.pptx` (GRC team, 23 slides), with new animated UI.
Khmer voice (one voice; English words said the English way, ISO = "eye-so"), English subtitles,
presented by the GRC robot (no name — it says "ខ្ញុំជា Robot").

The finished video is now **`SAT_v2_KH.mp4`** (+ `.srt`, 13:15, see below). The v1.2 video (`SAT_v1.2_KH.mp4`, 8:52) was
removed on 2026-11-27 (still in git history); its project files in `video/` stay, the PowerPoint v2.0 is built from them.

| File | What it is |
|---|---|
| `video/narration.json` | 23 scenes, one per slide: Khmer narration (`say`) + English subtitle (`sub`) |
| `video/deck.html` | All visuals: password-strength simulator, crack-time gauges, HTTP vs HTTPS browser, desk (Win+L lock), BYOD, classification chevrons, phishing SMS on an iPhone, the deck's phishing email with animated red flags, file-type wall, and the four Telegram steps on an iPhone (iOS screens in `SCR`, step-by-step taps in `FLOWS`) |
| `video/robot.svg` | GRC robot (badge "GRC") |
| `video/img/` | Pictures taken from the .pptx (phishing email, quiz QR) |

```
cd video
..\..\video-tool\tools\tts-venv\Scripts\python.exe make_voice.py     # voice (delete a scene's wav to redo it)
python make_video.py preview 20,120,300                               # still frames
python make_video.py render ..\SAT_v1.2_KH.mp4
```

## v2 video — with cartoon examples (`video_v2/`, 2026-11-26)

`SAT_v2_KH.mp4` (+ `.srt`): 1920×1080, 13:15, 143 English subtitles.
For non-technical staff: the 23 scenes of v1.2 plus 10 cartoon examples with **សន លក្ខណា (Sorn Leakhna)**
(the Telegram simulator shows Sorn Leakhna, +855 87 222 045). Each example shows the mistake (✕ ខុស) and the right way (✓ ត្រូវ).

| After | Example |
|---|---|
| crack | ex_password — "Leakhna1995" guessed from a Facebook birthday post; passphrase `Nham-BayCha-2Chan-Pruk!` |
| internet | ex_internet — "You won an iPhone!" pop-up → fake card form → close it |
| desk | ex_desk — coffee break with the screen open, visitor photographs salaries; try again with Win + L |
| byod | ex_byod — phone left on a tuk-tuk; passcode + call IT Helpdesk → remote wipe |
| classify | ex_classify — sorting game: brochure / staff phone list / salary table / business plan |
| phishing | ex_call — "IT team" phone call asking for the OTP |
| email | ex_boss — fake Managing Director email from Gmail asking for an urgent transfer |
| files | ex_files — `Salary_2026.pdf.exe` in a Telegram group → ransomware |
| telegram | ex_telegram — "send me back the code" from a stolen friend's account |
| tgpasscode | ex_oops — clicked by mistake: disconnect, change password, report to IT + GRC |

Voice: `voice_ref.wav` (the chosen voice, made with VoxCPM2 on KamVox) cloned on this PC with the open VoxCPM2 model
(`video-tool/tools/voxcpm-venv`, weights in `video-tool/tools/hf-cache`, CPU only, about 40 s per second of speech).

```
cd video_v2
$env:VOX_REF="voice_ref_short.wav"; $env:VOX_STEPS="5"
..\..\video-tool\tools\voxcpm-venv\Scripts\python.exe make_voice.py          # all scenes (or: make_voice.py ex_desk,intro)
python make_video.py preview 160,300                                          # still frames
python make_video.py render ..\SAT_v2_KH.mp4
```
`make_draft_voice.py` makes a quick Microsoft-voice draft in `voice_draft/` (set `VOICE_DIR=voice_draft`) to lay out
animations without waiting for the cloned voice.

## PowerPoint v3.0 — the v2 video as slides (2026-11-27)

`Security Awareness Training_V3.0.pptx` — 33 slides in the order of `SAT_v2_KH.mp4`: the 23 slides of v2.0 (Telegram
screens now show Sorn Leakhna, +855 87 222 045; title slide introduces Leakhna) plus the 10 cartoon examples. Each
example slide shows two moments of the cartoon — ✕ the mistake and ✓ the right way — with Khmer + English captions and
the lesson in a green box (the sorting game and "clicked by mistake" use one picture + the four levels / three steps).
Same build as v2.0: editable shapes, fade transitions, items appear one after another, narration in the speaker notes.

```
cd video_v2; python make_video.py preview 1; copy _video.html _cap.html     # the page the pictures come from
cd ..\pptx_v3
python capture.py        # -> cap/ (cartoon panels as JPEG; moments are listed in SHOTS)
python build_pptx.py     # -> ../Security Awareness Training_V3.0.pptx
```

## PowerPoint v2.0 in the video's look

`Security Awareness Training_V2.0.pptx` — 23 slides, same order as v1.2. Titles, bullets, cards, numbers and the
classification chevrons are editable PowerPoint shapes (Khmer: Khmer OS Siemreap / Battambang, Latin: Segoe UI);
phones, simulators and icons are the video's visuals. Fade transitions (push on the Telegram steps), items appear one
after another automatically, and each slide's speaker notes hold the video's Khmer narration + English text.

```
cd pptx_v2
python capture.py        # visuals from ../video/_cap.html (copy of the page make_video.py builds) -> cap/
python build_pptx.py     # -> ../Security Awareness Training_V2.0.pptx
```

Not part of the public general-video repository (only `GRC/` is published).
