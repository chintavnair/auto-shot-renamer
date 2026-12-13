# shotrename

## App (no terminal)

Run `build.bat`, then share the whole `dist\ShotRenamer` folder. Users open `ShotRenamer.exe`, drop in clips or folders, press **Listen**, fix any names (double-click a row, untick to skip), then **Rename Ticked**. **Undo Last Rename** reverses it. First run downloads the speech model (~500 MB, needs internet). Windows may show a SmartScreen warning because the app is unsigned. For development: `uv run shotrename-gui`.

### Mac

Windows `.exe` files do not run on a Mac. Build the Mac app one of two ways:
- On a Mac with [uv](https://docs.astral.sh/uv/): `sh build.sh`, which makes `dist/ShotRenamer-mac.zip`.
- On GitHub: push this project, open **Actions → Build Mac app → Run workflow**, then download the zip. Use the `intel` zip for Intel Macs and `apple-silicon` for M-series Macs (Apple menu → About This Mac).

The app is unsigned. After unzipping, run `xattr -cr ShotRenamer.app` once in Terminal, or right-click the app and choose Open.

## Command line

Listens to the first 15 s of each clip. If someone says "scene 12A, shot 3, take 2", the file becomes `Scene12A_Shot03_Take02.ext`.

Needs [uv](https://docs.astral.sh/uv/). First run downloads the Whisper `small.en` model (~500 MB).

```
uv run shotrename D:\Footage\Day1            # preview, then confirm
uv run shotrename D:\Footage\Day1 --dry-run  # preview only
uv run shotrename D:\Footage\Day1 --yes      # no prompt
uv run shotrename --undo shotrename_undo_YYYYMMDD_HHMMSS.csv
```

Options: `--model` (e.g. `base.en`, `medium.en`), `--device cuda`, `--seconds 15`.

Files with no complete slate (scene, shot and take all heard) are left alone and listed. Existing files are never overwritten. Folders are not scanned recursively.

Tests: `uv run pytest`
