#!/usr/bin/env bash
# =====================================================================
# DEPOT — deploy helper (run this on the LAPTOP, not the Pi)
# =====================================================================
# Pushes updated code from your laptop into the Pi and bounces the
# server. Usage:
#
#   bash deploy.sh            # push server.py + index.html + restart
#   bash deploy.sh html       # push ONLY index.html (no restart needed)
#   bash deploy.sh server     # push ONLY server.py + restart
#   bash deploy.sh clear      # wipe the chat history on the Pi
#
# NOTE: the Pi must be reachable over the ethernet cable (laptop ICS).
#       In the field, use the Pi's keyboard/serial instead.
PI="${DEPOT_PI:-netpie@netpie}"          # e.g. DEPOT_PI=netpie@192.168.137.142 ./deploy.sh
BASE="/home/netpie/depot"
# SSH uses your stored key (~/.ssh/id_ed25519). For sudo, the Pi's netpie user
# needs passwordless sudo OR set: DEPOT_SUDO="echo 'your-password' | sudo -S"
SUDO="${DEPOT_SUDO:-echo | sudo -S}"

case "$1" in
  ""|both)
    scp depot_server.py   "$PI:$BASE/server.py"
    scp depot_index.html  "$PI:$BASE/static/index.html"
    ssh $PI "$SUDO systemctl restart depot && systemctl is-active depot"
    ;;
  html)
    scp depot_index.html  "$PI:$BASE/static/index.html"
    echo "pushed — phones need to refresh their browser tab."
    ;;
  server)
    scp depot_server.py   "$PI:$BASE/server.py"
    ssh $PI "$SUDO systemctl restart depot && systemctl is-active depot"
    ;;
  clear)
    ssh $PI "rm $BASE/depot.db && $SUDO systemctl restart depot"
    echo "chat history wiped."
    ;;
  logs)
    ssh $PI "journalctl -u depot -f --no-pager -o cat"
    ;;
  *)
    echo "unknown mode: $1 (use: both | html | server | clear | logs)"
    ;;
esac
