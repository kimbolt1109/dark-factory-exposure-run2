# Runs the Band daemon with clean, factory-only tool homes, so that no seat loads the user's own instructions.
# Nothing global changes: the variables below exist only in this PowerShell process and the daemon it starts.
#   powershell -ExecutionPolicy Bypass -File C:\bw\tools\start-clean-daemon.ps1
# Every seat is Claude Code. One-time login (you, not the agent), in a new PowerShell window:
#   $env:CLAUDE_CONFIG_DIR = 'C:\bw\home\claude'; claude        then /login with your Claude subscription, then /exit
# The Codex and OpenCode homes stay empty, so neither tool loads your global instructions if a seat calls it.
# Keep this window open while the factory runs; closing it stops the daemon.
param([string]$FactoryHome = 'C:\bw\home')
$ErrorActionPreference = 'Stop'
$band = Join-Path $env:LOCALAPPDATA 'Band\band.exe'

$claude = Join-Path $FactoryHome 'claude'
$codex = Join-Path $FactoryHome 'codex'
$xdg = Join-Path $FactoryHome 'xdg'
foreach ($d in @($claude, $codex, (Join-Path $xdg 'opencode'))) {
    if (-not (Test-Path -LiteralPath $d)) { New-Item -ItemType Directory -Path $d | Out-Null }
}

$missing = @()
if (-not (Test-Path -LiteralPath (Join-Path $claude '.credentials.json'))) { $missing += "Claude login in $claude" }
if ($missing.Count -gt 0) {
    Write-Output 'STOP: do the one-time logins at the top of this file first. Missing:'
    $missing | ForEach-Object { Write-Output "  - $_" }
    exit 1
}

$env:CLAUDE_CONFIG_DIR = $claude
$env:CODEX_HOME = $codex
$env:XDG_CONFIG_HOME = $xdg
$env:OPENCODE_DISABLE_CLAUDE_CODE = '1'
$env:CLAUDE_CODE_DISABLE_AUTO_MEMORY = '1'

try { & $band daemon stop 2>$null | Out-Null } catch { Write-Output 'No running daemon to stop.' }
Start-Sleep -Seconds 2
Write-Output "Starting the Band daemon with factory homes under $FactoryHome (Ctrl+C stops it)."
& $band daemon run
