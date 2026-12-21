#!/bin/bash
# Gera dist/Transcritor.app (rode no Mac, com o Python 3.12 do python.org)
set -e
cd "$(dirname "$0")"
PY="${PY:-}"
if [ -z "$PY" ]; then
  for v in 3.12 3.11 3.10 3.13; do
    c="/Library/Frameworks/Python.framework/Versions/$v/bin/python3"
    if [ -x "$c" ]; then PY="$c"; break; fi
  done
fi
PY="${PY:-python3}"
[ -x ".venv-build/bin/python" ] || "$PY" -m venv .venv-build
.venv-build/bin/python -m pip install --upgrade pip
.venv-build/bin/python -m pip install -r requirements-build.txt
.venv-build/bin/python -m PyInstaller transcritor.spec --noconfirm --clean
# assinatura local (ad-hoc), para o macOS lembrar das permissões
codesign --force --deep --sign - dist/Transcritor.app || true
echo "Pronto: dist/Transcritor.app"
