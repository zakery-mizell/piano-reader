# FinalEncore (Windows) — Download, MIDI Export & Listening Plan

Goal: Download and install **FinalEncore** (free physical-modeling piano) on Windows, convert your edited `piano-reader` transcriptions into `.mid` files, listen to your own songs through FinalEncore's physical piano engine, and optionally export high-quality WAV/MP3 renders to listen back on your Mac.

---

## Quick Reference

- **Software:** `FinalEncore - 物理モデルのピアノ（単体版 / VST3 / Windows）`
- **Creator:** もももんが (Momomonga)
- **Download Page:** <https://momomonga-audio.booth.pm/items/9305686>
- **Version:** `1.3.1` (`FinalEncore_1.3.1_win64.zip`, `55.1 MB` download / ~`73 MB` installed)
- **Price / Tier to Choose:** **`無料版` (¥0 / Free)**
  - The paid tiers (`応援（開発支援）500円`, `1,000円`, `3,000円`) are strictly optional developer-support tiers with **identical contents** to the free download.
- **Included in the Free Installer:**
  1. **Standalone App (`単体版`)** — what you will use (includes piano-roll editor, velocity/pedal tools, finishing reverb/loudness effects, 3D piano view, and WAV/MP3/MIDI export).
  2. **VST3 Plugin** — optional DAW plugin (does *not* include the standalone finishing effects).
  3. **Calculation-Only Tool (`計算専用の道具`)** — helper tool installed alongside the app.
- **License / Output Rights:** Rendered audio has no usage restrictions (personal, streaming, commercial work all allowed). Do not redistribute or modify the software itself.

### Windows System Requirements
- **OS:** Windows 10 or Windows 11 (64-bit only; no 32-bit, Mac, or AAX versions).
- **CPU:** Must support **AVX** or higher (Intel Core ~2011 onward, Intel N100/N200, AMD Ryzen). Older Intel Celeron / Pentium / Atom CPUs typically lack AVX and will be blocked by the installer.
- **Permissions:** Administrator privileges required during installation.
- **GPU:** Optional — used only for the 3D moving-piano visualization. Audio playback, calculation, and editing work fine even without a dedicated GPU.

---

## Target Folder Structure on Windows

Keep exported MIDI files and rendered audio in local folders so you don't accidentally commit large audio files to Git:

```text
piano-reader/
├── analysis-output/api/<analysis_id>/
│   ├── metadata.json           # Original song filename
│   └── result.json             # Edited note events (source of truth)
├── FINALENCORE_WINDOWS_PLAN.md # This plan
├── midi-exports/               # Generated locally in Step 3 (*.mid)
└── finalencore-renders/        # Saved FinalEncore projects + exported *.wav / *.mp3
```

> **Git note:** Do not `git add` `midi-exports/` or `finalencore-renders/` unless you intentionally want those generated files tracked in the repo.

---

## Step 1: Pull Latest `piano-reader` & Ensure Python Env Exists (Windows)

Open **PowerShell** in your `piano-reader` folder on Windows and run:

```powershell
git pull
```

Make sure the project's Python 3.11 virtual environment (`backend\.venv`) exists (which already includes `pretty_midi` from `pyproject.toml`):

- If `backend\.venv\Scripts\python.exe` already exists, you're ready for Step 2.
- If not, either double-click **`Launch Piano Reader.bat`** once (it creates `backend\.venv` and installs all dependencies automatically), or run:

```powershell
uv venv --python 3.11 backend\.venv
uv pip install --python backend\.venv\Scripts\python.exe -e .
```

---

## Step 2: Download & Install FinalEncore (Free Version)

1. Open the BOOTH page in your browser on Windows:
   <https://momomonga-audio.booth.pm/items/9305686>
2. Find the **`無料版` (0 JPY / ¥0)** option (you may need to sign in with a free BOOTH / pixiv account) and click **Free Download** (`無料ダウンロード`) to download:
   `FinalEncore_1.3.1_win64.zip` (`55.1 MB`).
3. *(Optional)* Verify the download integrity using the included `SHA256.txt` after extracting, or check the zip hash in PowerShell:
   ```powershell
   Get-FileHash "$env:USERPROFILE\Downloads\FinalEncore_1.3.1_win64.zip" -Algorithm SHA256
   ```
4. Extract `FinalEncore_1.3.1_win64.zip` into a temporary folder. Inside you'll find:
   - The installer (`.exe`)
   - Installation manual (`入れ方の説明書` — available in English, Japanese, Chinese, Korean)
   - `SHA256.txt`
5. **Close any open DAW** (if you use one) so VST3 installation succeeds cleanly.
6. Run the installer as **Administrator**.
   - **Windows SmartScreen warning (expected):** Because the app is not code-signed, Windows will show a blue SmartScreen prompt on first run. Click **More info** (`詳細情報`) → **Run anyway** (`実行`).
   - The installer automatically checks whether your CPU supports AVX before installing.
7. Launch **FinalEncore (Standalone)** once installed, and switch the UI language to **English** in settings (9 languages supported: English, Japanese, Chinese Simplified/Traditional, Korean, German, French, Italian, Spanish).

---

## Step 3: Export Your `piano-reader` Songs to `.mid` Files

`piano-reader` stores your transcribed and edited notes inside `analysis-output/api/<analysis_id>/result.json` (using `pitch`, `onset_s`, `offset_s`, and `velocity`), not as `.mid` files.

Run this PowerShell command from the root of `piano-reader` to convert **all saved analyses** into `.mid` files inside `midi-exports\`:

```powershell
@'
import json, pathlib, re
import pretty_midi

out_dir = pathlib.Path("midi-exports")
out_dir.mkdir(exist_ok=True)

api_dir = pathlib.Path("analysis-output/api")
exported = 0

for d in sorted(api_dir.iterdir()):
    if not d.is_dir():
        continue
    meta_path = d / "metadata.json"
    res_path = d / "result.json"
    if not (meta_path.exists() and res_path.exists()):
        continue

    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    res = json.loads(res_path.read_text(encoding="utf-8"))
    notes = res.get("notes", [])
    if not notes:
        continue

    orig = meta.get("original_filename") or d.name
    stem = pathlib.Path(orig).stem
    safe = re.sub(r'[<>:"/\\|?*]+', "_", stem).strip()

    pm = pretty_midi.PrettyMIDI()
    piano = pretty_midi.Instrument(program=0, name="Acoustic Grand Piano")

    for n in notes:
        pitch = max(0, min(127, int(round(n["pitch"]))))
        start = max(0.0, float(n["onset_s"]))
        end = max(start + 0.02, float(n["offset_s"]))
        vel = max(1, min(127, int(round(n.get("velocity", 80)))))
        piano.notes.append(pretty_midi.Note(velocity=vel, pitch=pitch, start=start, end=end))

    pm.instruments.append(piano)
    out_path = out_dir / f"{safe}.mid"
    pm.write(str(out_path))
    exported += 1
    print(f"[ok] {out_path} ({len(piano.notes)} notes)")

print(f"\nExported {exported} MIDI files to {out_dir.resolve()}")
'@ | backend\.venv\Scripts\python.exe -
```

### Current Songs in This Repo (13 Saved Analyses)

| Song Name | Analysis ID | Notes | Length |
| --- | --- | ---: | ---: |
| `1008 Blues For Getting Lost.MP3` | `c7cc10b690ec43699592da85ecb4a293` | 322 | 63.7s |
| `1017 selection Blues for death march.mp3` | `7012bb06a5e64088a132e0f553c731c9` | 505 | 97.2s |
| `1062 blues for the world as it seems.wav` | `0f8a259508874611b2a498b199c9f5a1` | 348 | 70.0s |
| `Recording_277_how insensitive.wav` | `2af16d6cce4344c39b824ddb7405d72a` | 230 | 68.2s |
| `Recording_295_the true treasures_edit.wav` | `45332457a0794c78a36e469a51adf19e` | 120 | 35.0s |
| `Recording_307x Farther Deep.wav` | `bd3915a0e72641b1854cceabce286176` | 230 | 82.4s |
| `Recording_320_Non Newtonian Density_edit.wav` | `87ed73794a0e4523a9dc547066bb270c` | 323 | 71.8s |
| `Recording_331x Behind The Sky.wav` | `51d62311447046f6bc37415e8bbcfc12` | 118 | 30.0s |
| `Recording_332 (blues)_edit.wav` | `2d0bc7ce948941b1bac462987290e8c9` | 394 | 80.8s |
| `Recording_404.4 disparate stability (alt).wav` | `0d233adb63b34414957d346bfcb33f95` | 450 | 65.8s |
| `Recording_434 blues sweet.wav` | `968ed5032bf942afba220bac75132fa9` | 265 | 65.0s |
| `Recording_527 Blues connecting and disconnecting.wav` | `f9715c70fbf94bcba3c0291404d9ce6c` | 325 | 50.2s |
| `Recording_560 lost memories.wav` | `b9320ff3153a4ebc9e598356c6c39ba4` | 405 | 117.0s |

---

## Step 4: Load, Render & Listen in FinalEncore (Standalone)

1. Open **FinalEncore (Standalone)** (uses Windows Audio output).
2. Open one of your `.mid` files from `piano-reader\midi-exports\`.
3. Pick a piano model to audition:
   - **Grand 220cm** (concert/salon grand feel)
   - **Upright** (intimate/bluesy character — great to A/B test on your blues pieces)
   - Or try the other available piano sizes.
4. **Let the physical model finish calculating:**
   - FinalEncore starts computing the physical string/hammer/soundboard audio automatically when you open a song.
   - Already-calculated sections play back with the **full physical model**; not-yet-calculated sections temporarily play with a lightweight preview sound.
   - Remaining calculation finishes while playback is stopped — pause for a moment and let the progress complete so you hear the real physical tone across the entire song.
   - **Save the FinalEncore project** (e.g., inside `finalencore-renders\`) so the pre-calculated sound data is stored with the song and plays immediately next time.

### Important Tip for Expressiveness (Velocity & Sustain Pedal)
All 13 songs currently in `analysis-output/api/` were transcribed with **`muscriptor-large`**, which recovers pitch and timing accurately but writes a **flat/neutral MIDI velocity (`80–81`)** and does not capture sustain-pedal curves. Because physical-modeling pianos respond dramatically to hammer velocity and pedal resonance, your songs will sound *much* more alive if you spend 1–2 minutes in FinalEncore's editor:

- **Shape dynamics:** Select phrases (or separate right-hand melody vs. left-hand accompaniment) and use FinalEncore's **line-drawing velocity tool** or numeric velocity editor to add accents and soften accompaniment.
- **Add subtle humanization:** Use the built-in **humanize** feature lightly on velocity (and optionally micro-timing/duration) so chords don't hit with identical hammer force.
- **Draw sustain-pedal curves:** Add pedal depressions on chord changes — FinalEncore physically models sympathetic string resonance and key-release noise when the pedal is engaged.
- **Use Standalone Finishing Effects:** Adjust the built-in **stereo width**, **hall reverb**, and **loudness/dynamics** finishing controls (these are baked into both playback and exported audio in Standalone mode).

---

## Step 5: Export Audio to Listen on Your Mac

1. Create a local output folder: `piano-reader\finalencore-renders\`.
2. In FinalEncore Standalone, export each song as:
   - **WAV (24-bit)** for uncompressed archival/master quality, and/or
   - **MP3 (320 kbps)** for quick listening on Mac/phone.
3. Copy the exported `.wav` / `.mp3` files back to your Mac (via cloud drive, USB, or local network share).

---

## Step 6: Troubleshooting & Optional Future Improvements

- **Installer refuses to run (AVX error):** Your Windows PC's CPU does not support AVX instructions (common on older Celeron/Pentium/Atom laptops). You'll need a 64-bit Windows 10/11 PC with an Intel Core (2011+), Intel N100/N200, or AMD Ryzen CPU.
- **3D piano view is laggy or blank:** The 3D view relies on a GPU (tested smooth on RTX 3050, lighter mode on GTX 1050 Ti). Audio calculation, playback, piano-roll editing, and WAV/MP3 export still work without a GPU.
- **Audio sounds flat/robotic on first import:** Expected with `muscriptor-large` flat velocity (`80–81`) — apply velocity shaping + sustain pedal in Step 4.
- **Optional next code upgrade in `piano-reader`:**
  1. Add a one-click **Export MIDI** button to `piano-reader`'s web UI (`backend/app.py` + `frontend/app.js`).
  2. Estimate per-note MIDI velocities from each song's original `.wav`/`.mp3` amplitude envelope (or blend velocity from `piano_transcription_inference`) so exported `.mid` files already carry your real dynamics into FinalEncore.
