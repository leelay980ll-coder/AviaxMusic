#!/usr/bin/env bash
# One-time setup: sudo bash auto.sh
set -e
cd "$(dirname "$(readlink -f "$0")")"
DIR="$PWD"
[ "$(id -u)" = 0 ] || { echo "Run: sudo bash auto.sh"; exit 1; }
[ -f .env ] || { echo ".env missing: copy sample.env to .env and fill it in."; exit 1; }

apt-get update
apt-get install -y ffmpeg python3-venv python3-pip curl unzip
[ -d venv ] || python3 -m venv venv
venv/bin/pip install -U pip
venv/bin/pip install -U -r requirements.txt

cat > /etc/systemd/system/aviax.service <<UNIT
[Unit]
Description=AviaxMusic bot
After=network-online.target
Wants=network-online.target

[Service]
WorkingDirectory=$DIR
ExecStartPre=-$DIR/venv/bin/pip install -U yt-dlp
ExecStart=/usr/bin/env bash $DIR/start-venv.sh
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
UNIT

printf '#!/usr/bin/env bash\ncd "%s"\nexport PATH="%s/venv/bin:$PATH"\nexec bash start\n' "$DIR" "$DIR" > start-venv.sh

# Daily restart at 04:00 (server time), which also updates yt-dlp.
cat > /etc/cron.d/aviax <<CRON
0 4 * * * root systemctl restart aviax
CRON

# Saved for checking how this PyTgCalls version builds FFmpeg commands.
venv/bin/python -c 'import pytgcalls,os,shutil;shutil.copy(os.path.join(os.path.dirname(pytgcalls.__file__),"ffmpeg.py"),"pytgcalls_ffmpeg.txt")' || true

systemctl daemon-reload
systemctl enable aviax
systemctl restart aviax
sleep 5
systemctl --no-pager status aviax || true
echo "Logs: journalctl -u aviax -f"
