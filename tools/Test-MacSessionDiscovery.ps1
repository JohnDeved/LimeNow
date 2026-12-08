[CmdletBinding()]
param([string]$Manager = (Join-Path $PSScriptRoot '..\remote-access.ps1'))
$ErrorActionPreference = 'Stop'
$root = Join-Path ([IO.Path]::GetTempPath()) ([Guid]::NewGuid().ToString('N'))
$state = Join-Path $root 'state'
$published = [Collections.Generic.List[string]]::new()
function gh {
    $global:LASTEXITCODE = 0
    switch ($args[0]) {
        'api' { return 'test-owner' }
        'repo' { return 'PRIVATE' }
        'variable' { $published.Add($args[-1]) }
        default { throw "Unexpected gh invocation: $args" }
    }
}
function Read-Host { return 'Q' }
try {
    New-Item -ItemType Directory -Path $state -Force | Out-Null
    $options = @{
        Startup = $true
        StateRoot = $state
        InstallRoot = $root
        ConnectionPath = (Join-Path $root 'connection.txt')
        LimeSshPath = (Get-Process -Id $PID).Path
    }
    $status = @{ ProcessId=$PID; Host='uptermd.upterm.dev'; Port=22; SessionId='first'; SshCommand='test'; ShortSshCommand='test' }
    $path = Join-Path $state 'session.json'
    $status | ConvertTo-Json | Set-Content -LiteralPath $path
    $config = Join-Path $root 'config.json'
    @{ Version = 1; Enabled = $true } | ConvertTo-Json | Set-Content -LiteralPath $config
    & $Manager -Action Start @options | Out-Null
    & $Manager -Action Manage @options
    if ($published.Count) { throw 'An unpaired manager published its address.' }
    & $Manager -Action Share @options
    $status.SessionId = 'replacement'
    $status | ConvertTo-Json | Set-Content -LiteralPath $path
    & $Manager -Action Manage @options
    if (($published -join ',') -cne 'first,replacement') { throw 'The paired manager did not publish the replacement session.' }
    $status.SessionId = 'startup'
    $status | ConvertTo-Json | Set-Content -LiteralPath $path
    $running = & $Manager -Action Start @options
    if ($running.SessionId -cne 'startup' -or ($published -join ',') -cne 'first,replacement,startup') {
        throw 'Startup must reuse the active host and share its address with the paired Mac.'
    }
    Set-Content -LiteralPath (Join-Path $root 'mac-pairing.txt') -Value 'other-owner'
    $sharingFailed = $false
    try { & $Manager -Action Start @options | Out-Null }
    catch { $sharingFailed = $_.Exception.Message -like '*Mac session sharing failed*' }
    if (-not $sharingFailed) { throw 'Startup reported success after paired session publication failed.' }
    @{ Version = 1; Enabled = $false } | ConvertTo-Json | Set-Content -LiteralPath $config
    & $Manager -Action Start @options | Out-Null
    if ($published.Count -ne 3) { throw 'Disabled enrollment published an address during startup.' }
}
finally {
    if (Test-Path -LiteralPath $root) { Remove-Item -LiteralPath $root -Recurse -Force }
}
