[CmdletBinding()]
param(
    [ValidateRange(1024, 65515)][int]$FrontendPort = 3000,
    [ValidateRange(1024, 65515)][int]$BackendPort = 8001,
    [string]$Python = 'python'
)

$ErrorActionPreference = 'Stop'

function Get-FreePort([int]$PreferredPort, [int]$ExcludedPort = 0) {
    foreach ($port in $PreferredPort..($PreferredPort + 20)) {
        if ($port -eq $ExcludedPort) { continue }
        $listener = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback, $port)
        $listener.ExclusiveAddressUse = $true
        try {
            $listener.Start()
            return $port
        } catch [Net.Sockets.SocketException] {
            continue
        } finally {
            $listener.Stop()
        }
    }
    throw "No available port near $PreferredPort."
}

$pythonCommand = (Get-Command $Python -CommandType Application | Select-Object -First 1).Source
$nodeCommand = (Get-Command node -CommandType Application | Select-Object -First 1).Source
$frontend = Join-Path $PSScriptRoot 'frontend'
$next = Join-Path $frontend 'node_modules/next/dist/bin/next'
if (!(Test-Path -LiteralPath $next -PathType Leaf)) { throw 'Install the frontend dependencies with npm.cmd ci in frontend first.' }

$FrontendPort = Get-FreePort $FrontendPort
$BackendPort = Get-FreePort $BackendPort $FrontendPort
$env:NEXT_PUBLIC_REPOPULSE_API_URL = "http://127.0.0.1:$BackendPort"
$env:REPOPULSE_ORIGINS = "http://127.0.0.1:$FrontendPort,http://localhost:$FrontendPort"
$env:NEXT_TELEMETRY_DISABLED = '1'

$backend = $null
Push-Location $frontend
try {
    & $nodeCommand $next build
    if ($LASTEXITCODE -ne 0) { throw 'The frontend build failed.' }
} finally {
    Pop-Location
}

try {
    $backend = Start-Process -FilePath $pythonCommand -ArgumentList @('-B', '-m', 'uvicorn', 'api:app', '--host', '127.0.0.1', '--port', $BackendPort) -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -PassThru
    $ready = $false
    for ($attempt = 0; $attempt -lt 30; $attempt++) {
        if ($backend.HasExited) { throw 'The API exited. Check that Python dependencies are installed.' }
        try {
            $health = Invoke-RestMethod -Uri "http://127.0.0.1:$BackendPort/api/health" -TimeoutSec 1
            if ($health.status -eq 'healthy' -and $health.engine -eq 'rule-based') { $ready = $true; break }
        } catch { Start-Sleep -Milliseconds 300 }
    }
    if (!$ready) { throw 'The API did not become ready.' }
    Write-Host "Dashboard  http://127.0.0.1:$FrontendPort"
    Write-Host "API docs   http://127.0.0.1:$BackendPort/docs"
    Write-Host 'Press Ctrl+C here to stop this instance.'
    Push-Location $frontend
    try {
        & $nodeCommand $next start --hostname 127.0.0.1 --port $FrontendPort
        if ($LASTEXITCODE -ne 0) { throw 'The dashboard server exited with an error.' }
    } finally {
        Pop-Location
    }
} finally {
    if ($null -ne $backend -and !$backend.HasExited) {
        Stop-Process -InputObject $backend -ErrorAction SilentlyContinue
    }
}
