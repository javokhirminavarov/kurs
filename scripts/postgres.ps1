param(
    [ValidateSet('setup','start','stop','status')][string]$Action = 'status',
    [int]$Port = 56432,
    [switch]$AllowLocalServices
)
$ErrorActionPreference = 'Stop'
if ($Action -in @('setup','start') -and -not $AllowLocalServices) {
    throw 'Local PostgreSQL is disabled by workplace policy. Use isolated GitHub Actions; only after an explicit local-run request, pass -AllowLocalServices.'
}
$projectRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$localRoot = Join-Path $projectRoot '.local'
$dataPath = Join-Path $localRoot 'pgdata'
$binPath = Join-Path $localRoot 'pgsql/bin'
if (-not (Test-Path (Join-Path $binPath 'pg_ctl.exe'))) {
    throw 'Extract the official PostgreSQL Windows binary archive into .local first (see README.md).'
}
if ($Action -eq 'setup' -and -not (Test-Path (Join-Path $dataPath 'PG_VERSION'))) {
    $pwPath = Join-Path $localRoot 'init-password.txt'
    [IO.File]::WriteAllText($pwPath, 'kurs_local')
    try {
        & (Join-Path $binPath 'initdb.exe') -D $dataPath -U kurs --auth=scram-sha-256 --encoding=UTF8 --locale=C --pwfile=$pwPath
        if ($LASTEXITCODE -ne 0) { throw 'initdb failed' }
    } finally { Remove-Item -LiteralPath $pwPath -ErrorAction SilentlyContinue }
}
if ($Action -in @('setup','start')) {
    & (Join-Path $binPath 'pg_ctl.exe') -D $dataPath status | Out-Null
    if ($LASTEXITCODE -ne 0) {
        & (Join-Path $binPath 'pg_ctl.exe') -D $dataPath -l (Join-Path $localRoot 'postgresql.log') -o "-h 127.0.0.1 -p $Port" -w start
        if ($LASTEXITCODE -ne 0) { throw 'PostgreSQL failed to start; inspect .local/postgresql.log' }
    }
}
if ($Action -eq 'setup') {
    $priorPassword = $env:PGPASSWORD
    $env:PGPASSWORD = 'kurs_local'
    try {
        & (Join-Path $binPath 'psql.exe') -h 127.0.0.1 -p $Port -U kurs -d postgres -v ON_ERROR_STOP=1 -c "ALTER ROLE kurs PASSWORD 'kurs_local'"
        if ($LASTEXITCODE -ne 0) { throw 'Local role setup failed' }
        foreach ($databaseName in @('kurs','kurs_test')) {
            $exists = & (Join-Path $binPath 'psql.exe') -h 127.0.0.1 -p $Port -U kurs -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname='$databaseName'"
            if (([string]$exists).Trim() -ne '1') {
                & (Join-Path $binPath 'createdb.exe') -h 127.0.0.1 -p $Port -U kurs $databaseName
                if ($LASTEXITCODE -ne 0) { throw "Could not create $databaseName" }
            }
        }
        # This is the dedicated project cluster; require password authentication.
        [IO.File]::WriteAllText((Join-Path $dataPath 'pg_hba.conf'), "host all all 127.0.0.1/32 scram-sha-256`nhost all all ::1/128 scram-sha-256`n")
        & (Join-Path $binPath 'pg_ctl.exe') -D $dataPath reload
    } finally { $env:PGPASSWORD = $priorPassword }
}
if ($Action -eq 'stop') { & (Join-Path $binPath 'pg_ctl.exe') -D $dataPath -m fast -w stop }
if ($Action -eq 'status') { & (Join-Path $binPath 'pg_ctl.exe') -D $dataPath status }
