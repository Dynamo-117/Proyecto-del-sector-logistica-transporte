# Enciende los 6 microservicios y el frontend de FleetOps (una ventana minimizada por componente).
# Requisito: PostgreSQL y RabbitMQ en marcha (en Windows arrancan solos).
# Uso:  powershell -ExecutionPolicy Bypass -File scripts\iniciar_fleetops.ps1
$raiz = Split-Path -Parent $PSScriptRoot
$servicios = [ordered]@{
    "fleet-management-service"       = 8000
    "vehicle-tracking-service"       = 8002
    "route-optimization-service"     = 8003
    "predictive-maintenance-service" = 8004
    "navigation-integration-service" = 8005
    "api-gateway"                    = 8080
}
foreach ($s in $servicios.Keys) {
    $carpeta = "$raiz\services\$s"
    $puerto = $servicios[$s]
    $uvicorn = ".\.venv\Scripts\python.exe -m uvicorn app.main:app --port $puerto"
    Start-Process powershell -WindowStyle Minimized -ArgumentList "-NoExit", "-Command", "cd '$carpeta'; $uvicorn"
}
Start-Process powershell -WindowStyle Minimized -ArgumentList "-NoExit", "-Command", "cd '$raiz\frontend'; npm run dev"

Write-Host "Iniciando... espere unos 20 segundos y abra http://localhost:5173" -ForegroundColor Cyan
Start-Sleep -Seconds 20
foreach ($p in 8000, 8002, 8003, 8004, 8005, 8080, 5173) {
    $ok = [bool](Get-NetTCPConnection -LocalPort $p -State Listen -ErrorAction SilentlyContinue)
    Write-Host ("Puerto {0}: {1}" -f $p, $(if ($ok) { "listo" } else { "NO responde" }))
}
