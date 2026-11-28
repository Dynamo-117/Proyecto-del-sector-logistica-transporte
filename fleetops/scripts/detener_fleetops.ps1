# Apaga los 6 microservicios y el frontend de FleetOps.
# Uso:  powershell -ExecutionPolicy Bypass -File scripts\detener_fleetops.ps1
Get-NetTCPConnection -LocalPort 8000, 8002, 8003, 8004, 8005, 8080, 5173 -State Listen -ErrorAction SilentlyContinue |
    ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }
Write-Host "FleetOps detenido." -ForegroundColor Cyan
