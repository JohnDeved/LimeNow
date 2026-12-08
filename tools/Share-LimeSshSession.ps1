[CmdletBinding()]
param([string]$InstallRoot = 'I:\Apps\LimeNow\LimeSSH')

$ErrorActionPreference = 'Stop'
& (Join-Path $InstallRoot 'remote-access.ps1') -Action Share -InstallRoot $InstallRoot
