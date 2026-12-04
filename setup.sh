#!/bin/bash
# Настройка облачной среды Claude Code для монтажа Reels · Бұлт ортасын баптау
# Запускается сам при старте каждой новой сессии (поле «Setup script» в настройках среды).
cd "$(dirname "$0")"
command -v ffmpeg >/dev/null || { apt-get update -qq && apt-get install -y -qq ffmpeg >/dev/null; }
python3 .claude/skills/montazh/scripts/reels.py setup
# заранее скачиваем модель распознавания речи, чтобы первый монтаж не ждал
/opt/montazh/bin/python -c "from faster_whisper import WhisperModel; WhisperModel('medium', device='cpu', compute_type='int8')" >/dev/null 2>&1 || true
echo "montazh: готово"
