# Restart the Windows/Docker Desktop stack using the existing PostgreSQL and graph volumes.
[CmdletBinding()]
param(
    [string]$EnvFile = (Join-Path $PSScriptRoot '..\.env'),
    [string]$ReaderDirectory = (Join-Path $env:LOCALAPPDATA 'HomeMatch\reader'),
    [ValidateRange(1,65535)][int]$Port = 17827,
    [string]$Device = 'Vulkan1',
    [string]$ModelFile = '35.gguf',
    [ValidateSet('corroborated','linked')][string]$ReaderPolicy,
    [ValidatePattern('^(auto|all|[0-9]+)$')][string]$GpuLayers = '99',
    [ValidateRange(0,4096)][int]$MicroBatchSize = 0,
    [switch]$Build
)
$ErrorActionPreference = 'Stop'
$EnvFile = (Resolve-Path -LiteralPath $EnvFile).Path
$exe = (Resolve-Path -LiteralPath (Join-Path $ReaderDirectory 'vulkan\llama-server.exe')).Path
$model = (Resolve-Path -LiteralPath (Join-Path $ReaderDirectory $ModelFile)).Path
$root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
docker info --format '{{.ServerVersion}}'
if ($LASTEXITCODE) { throw 'Start Docker Desktop first.' }

$listener = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
if ($listener) {
    $process = Get-CimInstance Win32_Process -Filter "ProcessId = $($listener.OwningProcess)"
    if ($listener.LocalAddress -ne '127.0.0.1' -or $process.ExecutablePath -ne $exe -or
        (Invoke-RestMethod -Uri "http://127.0.0.1:$Port/props" -TimeoutSec 5).model_path -ne $model) {
        throw "Reader port $Port is in use by another service."
    }
} else {
    $arguments = @('-m', ('"' + $model + '"'), '--offline', '--no-webui', '--host', '127.0.0.1',
        '--port', $Port, '-np', 1, '-c', 4096, '--device', $Device, '-ngl', $GpuLayers, '--fit-target', 256, '--cache-ram', 0,
        '-t', 5, '--reasoning', 'off', '--load-mode', 'none')
    if ($MicroBatchSize) { $arguments += @('--ubatch-size', $MicroBatchSize) }
    $reader = Start-Process -FilePath $exe -ArgumentList $arguments -WindowStyle Hidden -PassThru
}
$ready = $false
for ($i = 0; $i -lt 60; $i++) {
    if ($reader -and $reader.HasExited) { throw 'Local reader exited during startup.' }
    try {
        $check = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/health" -TimeoutSec 2
        if ($check.status -eq 'ok') { $ready = $true; break }
    } catch { }
    Start-Sleep -Seconds 1
}
if (-not $ready) { throw 'Local reader did not become ready.' }

$priorPolicy = $env:F02_READER_POLICY
$priorDigest = $env:F02_READER_SHA256
$priorNetwork = $env:F02_READER_NETWORK
$priorPort = $env:F02_PORTAL_LOCAL_PORT
try {
    if ($ReaderPolicy) { $env:F02_READER_POLICY = $ReaderPolicy.ToLowerInvariant() }
    $env:F02_READER_SHA256 = (Get-FileHash -Algorithm SHA256 -LiteralPath $model).Hash.ToLowerInvariant()
    $env:F02_READER_NETWORK = 'docker-desktop'
    $env:F02_PORTAL_LOCAL_PORT = "$Port"
    $compose = @('--project-name', 'homematch', '--env-file', $EnvFile, '-f', "$root\compose.yaml", '-f', "$root\compose.graphiti.yaml")
    $options = @('up', '--wait', '--wait-timeout', '180')
    if ($Build) { $options += '--build' }
    docker compose @compose @options
    if ($LASTEXITCODE) { throw 'HomeMatch did not start successfully.' }
    # ChatRuntime runs the F02 dispatcher inside api. The worker handles memory.
    docker compose @compose exec -T api python -c "import urllib.request; from app.research_local import Loopback; from app.research_runtime import configured_engine, configured_reader; print(configured_engine(), configured_reader().value, urllib.request.urlopen(Loopback.configured().base_url + '/health', timeout=3).status)"
    if ($LASTEXITCODE) { throw 'Research API cannot reach the local reader.' }
} finally {
    $env:F02_READER_POLICY = $priorPolicy
    $env:F02_READER_SHA256 = $priorDigest
    $env:F02_READER_NETWORK = $priorNetwork
    $env:F02_PORTAL_LOCAL_PORT = $priorPort
}
