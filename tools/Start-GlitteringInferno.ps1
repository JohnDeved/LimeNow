param([switch]$Web)

$ErrorActionPreference = 'Stop'
$cache = Join-Path $env:USERPROFILE 'Downloads\GlitteringInferno'
$file = 'Glittering-Inferno-31B.Q8_0.gguf'
$model = Join-Path $cache $file
$size = 32635677856L
$sha = '6d880410bf3c9e29a2642bc7445fb405ef2f6d25247cb5ffa1af08fb3b050583'
$url = "https://huggingface.co/mradermacher/Glittering-Inferno-31B-GGUF/resolve/6244a6539974127b4b2895fa65221d3fa46d17c2/$file"
$modelAlias = 'Glittering-Inferno-31B-Q8_0'
$port = 18764
$contextSize = 131072
if ($Web) {
    # Concurrent launches share one model load while the first process downloads or starts.
    $ownsServer = $false
    $webGate = [Threading.Mutex]::new($true, 'Local\LimeNow-GlitteringInferno-Web-18764', [ref]$ownsServer)
    if (-not $ownsServer) {
        Write-Host 'Attaching to the chat server started by another connection.'
        try { [void]$webGate.WaitOne() }
        catch [Threading.AbandonedMutexException] { }
        finally { $webGate.Dispose() }
        return
    }
    $base = "http://127.0.0.1:$port"
    try {
        $served = Invoke-RestMethod "$base/v1/models" -TimeoutSec 2
    } catch {
        $served = $null
    }
    if ($served) {
        if ($modelAlias -notin $served.data.id) { throw "Port $port already serves another model." }
        Write-Host "Using the running chat server on port $port."
        while ($true) {
            Start-Sleep -Seconds 10
            $served = Invoke-RestMethod "$base/v1/models" -TimeoutSec 5
            if ($modelAlias -notin $served.data.id) { throw 'The original chat server stopped.' }
        }
    }
}
$runnerName = if ($Web) { 'llama-server.exe' } else { 'llama-cli.exe' }
$runner = Join-Path $PSScriptRoot "runner\$runnerName"
$cachedRunnerDir = Join-Path $cache 'llama-b13077-vulkan'
if (!(Test-Path -LiteralPath $runner -PathType Leaf)) {
    $runner = Join-Path $cachedRunnerDir $runnerName
}

[IO.Directory]::CreateDirectory($cache) | Out-Null
if (!(Test-Path -LiteralPath $runner -PathType Leaf) -or !(Test-Path -LiteralPath $model -PathType Leaf)) {
    $lock = [IO.File]::Open("$model.lock", 'OpenOrCreate', 'ReadWrite', 'None')
    try {
        if (!(Test-Path -LiteralPath $runner -PathType Leaf)) {
            $stage = Join-Path $cache ('runner-' + [guid]::NewGuid().ToString('N'))
            $null = New-Item -ItemType Directory -Path $stage
            try {
                Write-Host 'Downloading the llama.cpp Vulkan runner (b13077)...'
                $zip = Join-Path $stage 'runner.zip'
                Invoke-WebRequest 'https://github.com/ggml-org/llama.cpp/releases/download/b13077/llama-b13077-bin-win-vulkan-x64.zip' -OutFile $zip
                if ((Get-FileHash -LiteralPath $zip).Hash -ne 'fa068c7ffe6c52a3f4b1ecc91e169078f4790a0b171666e8f9990bd6078386ee') {
                    throw 'Runner checksum mismatch.'
                }
                $expanded = Join-Path $stage 'expanded'
                Expand-Archive -LiteralPath $zip -DestinationPath $expanded
                foreach ($name in @('llama-server.exe', 'llama-cli.exe')) {
                    if (!(Test-Path -LiteralPath (Join-Path $expanded $name) -PathType Leaf)) { throw "Runner archive is missing $name." }
                }
                [IO.Directory]::Move($expanded, $cachedRunnerDir)
            } finally {
                Remove-Item -LiteralPath $stage -Recurse -Force
            }
        }
        if (!(Test-Path -LiteralPath $model)) {
            Write-Host "Downloading Glittering Inferno 31B Q8_0 (32.64 GB) to $cache"
            $part = "$model.part"
            $ProgressPreference = 'SilentlyContinue'
            Invoke-WebRequest -Uri $url -OutFile $part -Resume
            Write-Host 'Verifying model checksum...'
            if ((Get-Item -LiteralPath $part).Length -ne $size -or (Get-FileHash -LiteralPath $part).Hash -ne $sha) {
                Remove-Item -LiteralPath $part
                throw 'Download failed verification. Run chat.cmd to retry.'
            }
            [IO.File]::Move($part, $model)
        }
    } finally {
        $lock.Dispose()
    }
}
if ((Get-Item -LiteralPath $model).Length -ne $size) {
    throw "Cached model has the wrong length. Move it out of $cache and relaunch."
}
$chatOptions = @('--reasoning', 'off')
$template = Join-Path $PSScriptRoot 'chat-template.jinja'
if (Test-Path -LiteralPath $template -PathType Leaf) {
    $chatOptions += @('--jinja', '--chat-template-file', $template)
}
if ($Web) {
    & $runner -m $model -c $contextSize -ngl auto -np 1 --alias $modelAlias --host 127.0.0.1 --port $port --cors-origins localhost @chatOptions
} else {
    & $runner -m $model -c $contextSize -ngl auto --simple-io @chatOptions @args
}
exit $LASTEXITCODE
