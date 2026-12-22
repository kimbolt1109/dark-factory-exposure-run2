@echo off
rem Runs the event harness inside WSL Ubuntu-24.04. Pass Linux paths (/mnt/c/bw/...).
wsl.exe -d Ubuntu-24.04 --cd /mnt/c/bw/starfield-buildathon-2026 -u root -e /root/venv/bin/python -m harness %*
