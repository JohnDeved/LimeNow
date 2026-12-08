param([switch]$Web)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$base = Join-Path $env:USERPROFILE 'Downloads\GlitteringInferno\original'
$null = New-Item -ItemType Directory -Force $base
$python = Join-Path $base '.venv\Scripts\python.exe'
$server = Join-Path $PSScriptRoot 'original\native_chat.py'
$port = 18764

if ($Web) {
    $ownsServer = $false
    $gate = [Threading.Mutex]::new($true, 'Local\LimeNow-GlitteringInferno-Web-18764', [ref]$ownsServer)
    if (-not $ownsServer) {
        Write-Host 'Waiting on the existing chat server connection.'
        try { [void]$gate.WaitOne() }
        catch [Threading.AbandonedMutexException] { }
        finally { $gate.Dispose() }
        return
    }
    try { $running = Invoke-RestMethod "http://127.0.0.1:$port/v1/models" -TimeoutSec 2 }
    catch { $running = $null }
    if ($running) {
        if ('Cyclone-Labs/Glittering-Inferno-31B' -notin $running.data.id) { throw "Another model owns port $port." }
        Write-Host 'Using the original model already running on Windows.'
        while ($true) {
            Start-Sleep -Seconds 10
            $running = Invoke-RestMethod "http://127.0.0.1:$port/v1/models" -TimeoutSec 5
            if ('Cyclone-Labs/Glittering-Inferno-31B' -notin $running.data.id) { throw 'The original chat server stopped.' }
        }
    }
}

# Hold the mutex through setup and inference. Terminal and web launches share the cache and GPU.
$ownsModel = $false
$modelGate = [Threading.Mutex]::new($true, 'Local\LimeNow-OriginalInferno-Model', [ref]$ownsModel)
if (-not $ownsModel) { throw 'Another chat is using the model. Exit terminal chat or close its server connection first.' }

$env:UV_PYTHON_INSTALL_DIR = Join-Path $base 'python'
$env:UV_CACHE_DIR = Join-Path $base 'uv-cache'
$env:UV_SYSTEM_CERTS = 'true'
$env:UV_NO_MODIFY_PATH = '1'
$env:TEMP = $base
$env:TMP = $base
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:HF_HOME = Join-Path $base 'hf-cache'
$marker = Join-Path $base 'native-runtime-v1.ready'
if (!(Test-Path $marker) -or !(Test-Path $python)) {
    $uv = Join-Path $base 'bin\uv.exe'
    if (!(Test-Path $uv)) {
        $zip = Join-Path $base 'uv.zip'
        Invoke-WebRequest 'https://github.com/astral-sh/uv/releases/download/0.13.13/uv-x86_64-pc-windows-msvc.zip' -OutFile $zip
        if ((Get-FileHash $zip).Hash -ne 'b656d0fee47bfac6d2656743c74131b248aaadcfa7359fa0b0c05b07d8ed576a') { throw 'uv checksum mismatch.' }
        Expand-Archive $zip -DestinationPath (Join-Path $base 'bin') -Force
        Remove-Item -LiteralPath $zip
    }
    & $uv python install 3.12.16 --no-bin
    if ($LASTEXITCODE) { throw 'Python installation failed.' }
    if (!(Test-Path $python)) {
        & $uv venv --python 3.12.16 (Join-Path $base '.venv')
        if ($LASTEXITCODE) { throw 'Python environment creation failed.' }
    }
    & $uv pip install --python $python --no-cache --torch-backend cu128 'torch==2.9.1' 'torchvision==0.24.1' 'transformers==5.27.0' 'accelerate==1.16.0' 'safetensors==0.8.0' 'gradio==6.33.0' 'truststore==0.10.5'
    if ($LASTEXITCODE) { throw 'Native runtime installation failed.' }
    Set-Content -LiteralPath $marker -Value 'ready'
}
if ($Web) { & $python -u $server --web --port $port }
else { & $python -u $server }
exit $LASTEXITCODE
