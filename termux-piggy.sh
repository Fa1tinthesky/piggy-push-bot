#!/data/data/com.termux/files/usr/bin/bash
# Connects to this phone's wireless debugging if needed, then plays.
if ! adb get-state >/dev/null 2>&1; then
  adb disconnect >/dev/null 2>&1
  read -rp "Port from Bezdratove ladeni (number after the colon): " port
  adb connect "127.0.0.1:$port"
fi
termux-wake-lock
trap termux-wake-unlock EXIT
cd ~ && python piggy.py
