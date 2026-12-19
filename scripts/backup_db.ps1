# SQLite database backup script for API Pilot (Windows)
# Usage: .\scripts\backup_db.ps1 [backup_dir]
# 使用 Python sqlite3 Connection.backup() 在线备份 API，避免运行中直接复制文件损坏。

param([string]$BackupDir = ".\backups")

$ErrorActionPreference = "Stop"

$DbPath = ".\data\api_pilot.db"
$Timestamp = Get-Date -Format "yyyyMMdd_HHmmss"
$BackupFile = Join-Path $BackupDir "api_pilot_${Timestamp}.db"

if (-not (Test-Path $DbPath)) {
    Write-Error "Database not found at $DbPath"
    exit 1
}

$pythonCmd = Get-Command python -ErrorAction SilentlyContinue
if (-not $pythonCmd) {
    Write-Error "python not found in PATH; required for SQLite online backup"
    exit 1
}

New-Item -ItemType Directory -Force -Path $BackupDir | Out-Null
if (Test-Path $BackupFile) {
    Remove-Item -Force $BackupFile
}

# sqlite3 backup API：一致快照，数据库被占用/运行中时同样安全
$pyCode = @'
import sqlite3, sys, os
src, dst = sys.argv[1], sys.argv[2]
s = sqlite3.connect(src, timeout=30)
d = sqlite3.connect(dst)
try:
    with d:
        s.backup(d)
finally:
    d.close()
    s.close()
if not os.path.exists(dst) or os.path.getsize(dst) == 0:
    sys.exit("backup file missing or empty")
'@

& python -c $pyCode $DbPath $BackupFile
if ($LASTEXITCODE -ne 0 -or -not (Test-Path $BackupFile) -or ((Get-Item $BackupFile).Length -le 0)) {
    if (Test-Path $BackupFile) { Remove-Item -Force $BackupFile }
    Write-Error "SQLite backup failed (exit code $LASTEXITCODE)"
    exit 1
}

Write-Host "Backup created: $BackupFile"

# Cleanup old backups (keep last 7)
Get-ChildItem "$BackupDir\api_pilot_*.db" | Sort-Object LastWriteTime -Descending | Select-Object -Skip 7 | Remove-Item -Force
