@echo off
rem Builds dist\ShotRenamer\ShotRenamer.exe. Share the whole dist\ShotRenamer folder.
uv run pyinstaller --noconfirm --windowed --name ShotRenamer ^
  --collect-all faster_whisper --collect-all ctranslate2 --collect-all tkinterdnd2 --collect-all av ^
  --collect-binaries onnxruntime gui.py
