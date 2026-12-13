#!/bin/sh
# Builds dist/ShotRenamer.app on macOS. Run on a Mac: sh build.sh
set -e
uv run pyinstaller --noconfirm --windowed --name ShotRenamer \
  --collect-all faster_whisper --collect-all ctranslate2 --collect-all tkinterdnd2 --collect-all av \
  --collect-binaries onnxruntime gui.py
# zip keeps the .app intact for sharing
ditto -c -k --keepParent dist/ShotRenamer.app dist/ShotRenamer-mac.zip
echo "Built dist/ShotRenamer-mac.zip"
