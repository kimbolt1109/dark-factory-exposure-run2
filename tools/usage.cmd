@echo off
rem Writes C:\bw\result\usage.json. Run only after every seat is stopped in Band:
rem a live session log has an unfinished last line and the harness stops with JSONDecodeError.
rem Runs with Windows Python on purpose: the seats' logs record C:\bw\result, and the harness
rem matches the workspace path as text, so a Linux run (/mnt/c/bw/result) counts nothing.
rem Extra arguments pass through, e.g.  usage.cmd --exclude <session-id-of-a-non-seat-session>
setlocal
if "%BW_CLAUDE_HOME%"=="" set "BW_CLAUDE_HOME=C:\bw\home\claude"
set "PYTHONIOENCODING=utf-8"
cd /d C:\bw\starfield-buildathon-2026 || exit /b 1
python -m harness usage C:\bw\result --home "%BW_CLAUDE_HOME%" --out C:\bw\result\usage.json %*
