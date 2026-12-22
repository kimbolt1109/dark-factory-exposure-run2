@echo off
rem Runs one Linux command line inside WSL Ubuntu-24.04 from /mnt/c/bw. Put anything with quotes in a script file.
wsl.exe -d Ubuntu-24.04 --cd /mnt/c/bw -e bash -lc "%*"
