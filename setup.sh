#!/usr/bin/env bash
# Prepara uma máquina Linux (Debian/Ubuntu) limpa para rodar o pipeline.
# Uso, da raiz do repo:  ./setup.sh
# Pode rodar de novo sem problema: o que já está instalado é pulado.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

# sudo só quando não somos root (em container geralmente já somos)
SUDO=""
if [ "$(id -u)" -ne 0 ]; then
    SUDO="sudo"
fi

echo "==> Pacotes do sistema (tesseract, ffmpeg, python venv)"
$SUDO apt-get update -qq
$SUDO apt-get install -y -qq \
    tesseract-ocr tesseract-ocr-eng ffmpeg \
    python3 python3-venv python3-pip \
    curl unzip ca-certificates

echo "==> Deno (runtime JS que o yt-dlp usa para os desafios do YouTube)"
if ! command -v deno >/dev/null 2>&1; then
    # instalador oficial; se deno.land estiver bloqueado (proxy), tenta via npm
    if curl -fsSL https://deno.land/install.sh | sh -s -- -y; then
        # o instalador põe o binário em ~/.deno/bin; link pro PATH padrão
        $SUDO ln -sf "$HOME/.deno/bin/deno" /usr/local/bin/deno
    elif command -v npm >/dev/null 2>&1; then
        echo "deno.land inacessível, instalando deno pelo npm"
        $SUDO npm install -g --silent deno
    else
        echo "ERRO: não consegui instalar o deno (sem acesso a deno.land e sem npm)." >&2
        exit 1
    fi
fi
deno --version | head -1

echo "==> venv + dependências Python"
if [ ! -d .venv ]; then
    python3 -m venv .venv
fi
.venv/bin/python -m pip install -q --upgrade pip
.venv/bin/python -m pip install -q -r requirements.txt

echo "==> .env"
if [ ! -f .env ] && [ -z "${DISCORD_WEBHOOK_URL:-}" ]; then
    echo "AVISO: sem .env e sem DISCORD_WEBHOOK_URL no ambiente."
    echo "       Crie o .env a partir do .env.example antes de rodar o pipeline."
fi

echo
echo "Pronto. Versões:"
tesseract --version 2>&1 | head -1
ffmpeg -version | head -1
.venv/bin/python --version
.venv/bin/python -m yt_dlp --version
echo
echo "Testes:   .venv/bin/python -m pytest"
echo "Pipeline: cd src && ../.venv/bin/python main.py"
