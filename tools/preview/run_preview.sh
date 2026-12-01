#!/bin/zsh
# Start the native Python/Tk previewer with a runtime that has Tk and Pillow.
set -euo pipefail

if [[ -n "${PREVIEW_PYTHON:-}" ]]; then
  exec "$PREVIEW_PYTHON" "${0:A:h}/preview.py"
fi

for preview_python in "$(command -v python3 || true)" /opt/homebrew/bin/python3 /usr/bin/python3; do
  if [[ -x "$preview_python" ]] && "$preview_python" -c "import tkinter, PIL" >/dev/null 2>&1; then
    exec "$preview_python" "${0:A:h}/preview.py"
  fi
done

print -u2 "No local Python runtime with both Tk and Pillow was found."
print -u2 "Set PREVIEW_PYTHON to one that provides them, then run this script again."
exit 1
