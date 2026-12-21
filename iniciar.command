#!/bin/bash
cd "$(dirname "$0")"

# O Python da Apple (/usr/bin/python3) tem um Tk 8.5 quebrado: usa o do python.org.
PY=""
for v in 3.13 3.12 3.11 3.10; do
  c="/Library/Frameworks/Python.framework/Versions/$v/bin/python3"
  if [ -x "$c" ]; then PY="$c"; break; fi
done
if [ -z "$PY" ]; then
  echo "Instale o Python 3.12 de https://www.python.org/downloads/macos/ e abra este arquivo de novo."
  read -n1; exit 1
fi

# recria o ambiente se ele foi criado com outro Python
if [ -f ".venv/python.txt" ] && [ "$(cat .venv/python.txt)" != "$PY" ]; then rm -rf .venv; fi
if [ ! -x ".venv/bin/python" ] || [ ! -f ".venv/python.txt" ]; then
  rm -rf .venv
  echo "Criando ambiente Python..."
  "$PY" -m venv .venv || { echo "Falha ao criar o ambiente."; read -n1; exit 1; }
  echo "$PY" > .venv/python.txt
fi
if [ ! -f ".venv/instalado.ok" ]; then
  echo "Instalando dependências (somente na primeira vez)..."
  .venv/bin/python -m pip install --upgrade pip
  .venv/bin/python -m pip install -r requirements.txt || { echo "Falha na instalação."; read -n1; exit 1; }
  touch .venv/instalado.ok
fi
.venv/bin/python transcritor.py
