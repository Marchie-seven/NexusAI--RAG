param(
    [Parameter(Mandatory)]
    [ValidateSet('Migrate', 'Api', 'Worker', 'Web', 'Test')]
    [string] $Role,
    [ValidateRange(1024, 65535)]
    [int] $ApiPort = 8000,
    [ValidateRange(1024, 65535)]
    [int] $WebPort = 5173
)

$ErrorActionPreference = 'Stop'
$nexusRoot = Split-Path -Parent $PSScriptRoot
$nexusPython = Join-Path $nexusRoot '.venv\Scripts\python.exe'
$nexusTemp = New-Item -ItemType Directory -Force (Join-Path $nexusRoot '.tmp')
$nexusCache = New-Item -ItemType Directory -Force (Join-Path $nexusRoot '.cache')
$env:TEMP = $nexusTemp.FullName
$env:TMP = $env:TEMP
$env:npm_config_cache = Join-Path $nexusCache.FullName 'npm'

if ($Role -eq 'Web') {
    $env:NEXUS_API_TARGET = "http://127.0.0.1:$ApiPort"
    & npm.cmd --prefix (Join-Path $nexusRoot 'frontend') run dev -- --port $WebPort --strictPort
    exit $LASTEXITCODE
}

if (-not (Test-Path -LiteralPath $nexusPython -PathType Leaf)) {
    throw '请先根据 docs/WINDOWS.md 创建项目虚拟环境并安装依赖。'
}

Push-Location -LiteralPath (Join-Path $nexusRoot 'backend')
try {
    switch ($Role) {
        'Migrate' { & $nexusPython -m alembic upgrade head }
        'Api' { & $nexusPython -m uvicorn app.main:app --host 127.0.0.1 --port $ApiPort --no-access-log }
        'Worker' { & $nexusPython -m app.worker }
        'Test' { & $nexusPython -m pytest --basetemp (Join-Path $nexusTemp.FullName 'pytest') }
    }
    $nexusExit = $LASTEXITCODE
} finally {
    Pop-Location
}

exit $nexusExit
