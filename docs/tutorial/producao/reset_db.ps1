# Volta o banco provnoc_video ao estado-base (antes da gravação) e sobe a API de gravação de novo.
$ErrorActionPreference = "Stop"
Get-NetTCPConnection -LocalPort 8790 -State Listen -ErrorAction SilentlyContinue | % { Stop-Process -Id $_.OwningProcess -Force }
Get-CimInstance Win32_Process -Filter "Name='python.exe'" | ? { $_.CommandLine -like '*uvicorn app.main:app*8790*' } | % { Stop-Process -Id $_.ProcessId -Force }
Start-Sleep 1
docker exec provnoc-db-1 psql -U provnoc -d postgres -c "DROP DATABASE IF EXISTS provnoc_video WITH (FORCE)"
docker exec provnoc-db-1 psql -U provnoc -d postgres -c "CREATE DATABASE provnoc_video TEMPLATE provnoc_video_base"
