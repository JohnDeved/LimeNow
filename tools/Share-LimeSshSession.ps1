[CmdletBinding()]
param([string]$InstallRoot = 'I:\Apps\LimeNow\LimeSSH')

$ErrorActionPreference = 'Stop'
$status = & (Join-Path $InstallRoot 'remote-access.ps1') -Action Status -Startup -InstallRoot $InstallRoot
if (-not $status.SessionId) { throw 'Start LimeSSH before sharing a session.' }
if ($status.Host -ne 'uptermd.upterm.dev' -or $status.Port -ne 22 -or
    $status.SessionId -cnotmatch '^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,127}$') {
    throw 'This Mac client supports sessions on uptermd.upterm.dev port 22.'
}
$owner = gh api --hostname github.com user --jq .login
if ($LASTEXITCODE -ne 0 -or -not $owner) { throw 'Sign in to GitHub CLI first.' }
$repo = "github.com/$owner/limessh-sessions"
$visibility = gh repo view $repo --json visibility --jq .visibility
if ($LASTEXITCODE -ne 0 -or $visibility -cne 'PRIVATE') {
    throw "Create a private limessh-sessions repository under $owner first."
}
gh variable set LIMESSH_SESSION --repo $repo --body $status.SessionId
if ($LASTEXITCODE -ne 0) { throw "Could not share the session in $repo." }
Write-Host 'Shared the current session. Run limessh or limessh chat on your Mac.'
