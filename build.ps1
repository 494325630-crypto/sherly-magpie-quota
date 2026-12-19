$ErrorActionPreference = 'Stop'
$work = Join-Path ([IO.Path]::GetTempPath()) ('TokenGranary-' + [guid]::NewGuid())
New-Item -ItemType Directory -Path $work | Out-Null
$oldCache = $env:PYINSTALLER_CONFIG_DIR
$oldTemp = $env:TEMP
$oldTmp = $env:TMP
Push-Location $PSScriptRoot
try {
    $env:PYINSTALLER_CONFIG_DIR = $work
    $env:TEMP = $env:TMP = $work
    python -B -c "import platform, sys; sys.exit(0 if platform.machine().upper() == 'AMD64' and sys.maxsize > 2**32 else 'Use Windows x64 Python')"
    if ($LASTEXITCODE) { throw 'Windows x64 Python required' }
    $ErrorActionPreference = 'Continue'
    python -B -m PyInstaller --noconfirm `
        --distpath "$PSScriptRoot/bin" --workpath "$work/build" "$PSScriptRoot/TokenGranary.spec"
    if ($LASTEXITCODE) { throw 'PyInstaller failed' }
} finally {
    Pop-Location
    $env:PYINSTALLER_CONFIG_DIR = $oldCache
    $env:TEMP = $oldTemp
    $env:TMP = $oldTmp
}
