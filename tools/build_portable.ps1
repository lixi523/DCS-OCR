$ErrorActionPreference = "Stop"
# Keep only the newest $PrevReleaseKeep full release backups. Older backups and
# all PyInstaller work directories are deleted after a successful build so the
# .tmp tree cannot grow without bound.
$PrevReleaseKeep = 3

function Invoke-BuildArtifactCleanup {
    param([string]$ProjectRoot, [int]$PrevReleaseKeepCount)

    $tmpRoot = Join-Path $ProjectRoot ".tmp"
    if (-not (Test-Path -LiteralPath $tmpRoot)) {
        return
    }

    Get-ChildItem -LiteralPath $tmpRoot -Directory -Filter "pyinstaller-work-*" -ErrorAction SilentlyContinue | ForEach-Object {
        Write-Output "Removed PyInstaller work directory: $($_.FullName)"
        Remove-Item -LiteralPath $_.FullName -Recurse -Force -ErrorAction SilentlyContinue
    }

    Get-ChildItem -LiteralPath $tmpRoot -Directory -Filter "previous-release-*" -ErrorAction SilentlyContinue |
        Sort-Object Name -Descending | Select-Object -Skip $PrevReleaseKeepCount | ForEach-Object {
            Write-Output "Removed old release backup: $($_.FullName)"
            Remove-Item -LiteralPath $_.FullName -Recurse -Force -ErrorAction SilentlyContinue
    }
}

$projectRoot = Split-Path -Parent $PSScriptRoot
$pythonExecutable = Join-Path $projectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $pythonExecutable -PathType Leaf)) {
    $pythonExecutable = "python"
}
$projectVersionLine = Get-Content -LiteralPath (Join-Path $projectRoot "pyproject.toml") |
    Select-String -Pattern '^version\s*=\s*"([^"]+)"$' | Select-Object -First 1
if (-not $projectVersionLine) { throw "Unable to determine project version from pyproject.toml" }
$releaseVersion = $projectVersionLine.Matches.Groups[1].Value
Write-Output "Building DCS-OCR v$releaseVersion"
$pythonVersion = & $pythonExecutable -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"
if ($LASTEXITCODE -ne 0) { throw "Unable to query Python version" }
$versionParts = $pythonVersion.Split('.') | ForEach-Object { [int]$_ }
if ($versionParts[0] -ne 3 -or $versionParts[1] -lt 10 -or $versionParts[1] -ge 14) {
    throw "Build requires Python 3.10 through 3.13; found $pythonVersion"
}
& $pythonExecutable -c "import paddle, paddleocr, paddlex, PyInstaller"
if ($LASTEXITCODE -ne 0) { throw "PaddlePaddle, PaddleOCR, PaddleX and PyInstaller must be installed in the build environment" }

$modelDirectory = Join-Path $projectRoot "models\PP-OCRv6_medium_rec"
$modelsRoot = Join-Path $projectRoot "models"
$smallModelDirectory = Join-Path $projectRoot "models\PP-OCRv6_small_rec"
$releaseDirectory = Join-Path $projectRoot "dist\DCS-OCR"
$runningRelease = Get-Process -Name "DCS-OCR" -ErrorAction SilentlyContinue |
    Where-Object { $_.Path -and $_.Path.StartsWith($releaseDirectory, [System.StringComparison]::OrdinalIgnoreCase) }
if ($runningRelease) {
    $processIds = ($runningRelease | ForEach-Object { $_.Id }) -join ", "
    throw "Close the running DCS-OCR release process (PID: $processIds) before rebuilding: $releaseDirectory"
}
if (-not (Test-Path -LiteralPath $modelDirectory -PathType Container)) {
    throw "OCR model directory is missing: $modelDirectory"
}
$modelFiles = Get-ChildItem -LiteralPath $modelDirectory -Recurse -File
if ($modelFiles.Count -eq 0) {
    throw "OCR model directory is empty: $modelDirectory"
}
if (-not (Get-ChildItem -LiteralPath $modelDirectory -Recurse -Filter "inference.json" -File | Select-Object -First 1)) {
    throw "PaddleX inference.json metadata is missing from $modelDirectory"
}
if (-not (Get-ChildItem -LiteralPath $modelDirectory -Recurse -Filter "inference.pdiparams" -File | Select-Object -First 1)) {
    throw "Paddle inference.pdiparams weights are missing from $modelDirectory"
}

Push-Location $projectRoot
try {
    $workDirectory = Join-Path $projectRoot (".tmp\pyinstaller-work-$(Get-Date -Format 'yyyyMMdd-HHmmss')")
    New-Item -ItemType Directory -Path $workDirectory | Out-Null
    $stagingDistDirectory = Join-Path $workDirectory "dist"
    New-Item -ItemType Directory -Path $stagingDistDirectory | Out-Null
    & $pythonExecutable -m PyInstaller --noconfirm --clean --windowed --onedir `
        --uac-admin `
        --distpath $stagingDistDirectory `
        --workpath $workDirectory `
        --name DCS-OCR `
        --paths src `
        --collect-all paddleocr `
        --collect-all paddlex `
        --collect-all paddle `
        --collect-all pypdfium2 `
        --collect-all pystray `
        --copy-metadata python-bidi `
        --copy-metadata pypdfium2 `
        --copy-metadata opencv-contrib-python `
        --copy-metadata pystray `
        --add-data "models;models" `
        --add-data "docs\二维码.png;docs" `
        src\dcs_ocr\launcher.py
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed with exit code $LASTEXITCODE" }

    $builtReleaseDirectory = Join-Path $stagingDistDirectory "DCS-OCR"
    New-Item -ItemType Directory -Force -Path (Join-Path $builtReleaseDirectory "config") | Out-Null
    New-Item -ItemType Directory -Force -Path (Join-Path $builtReleaseDirectory "logs") | Out-Null
    Copy-Item -LiteralPath (Join-Path $projectRoot "README.md") -Destination $builtReleaseDirectory -Force
    Copy-Item -LiteralPath (Join-Path $projectRoot "docs\设计方案.md") -Destination $builtReleaseDirectory -Force
    Copy-Item -LiteralPath (Join-Path $projectRoot "docs\开发与打包.md") -Destination $builtReleaseDirectory -Force
    & $pythonExecutable -m pip freeze | Out-File -LiteralPath (Join-Path $builtReleaseDirectory "release-dependencies.txt") -Encoding utf8
    if ($LASTEXITCODE -ne 0) { throw "Failed to write dependency manifest" }
    $manifestPath = Join-Path $builtReleaseDirectory "model-manifest.sha256"
    Get-ChildItem -LiteralPath $modelsRoot -Recurse -File |
        Where-Object { $_.Name -ne ".gitkeep" } |
        Sort-Object FullName |
        ForEach-Object {
            $relativePath = $_.FullName.Substring($modelsRoot.Length + 1)
            $hash = (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
            "$hash  $relativePath"
        } | Out-File -LiteralPath $manifestPath -Encoding utf8

    $pythonDll = "_internal\python$($pythonVersion.Replace('.', '')).dll"
    $requiredReleaseFiles = @(
        "DCS-OCR.exe",
        $pythonDll,
        "_internal\vcruntime140.dll",
        "_internal\vcruntime140_1.dll",
        "_internal\paddle\base\libpaddle.pyd",
        "_internal\paddle\libs\common.dll",
        "_internal\paddle\libs\phi.dll",
        "_internal\paddle\libs\mklml.dll",
        "_internal\paddle\libs\mkldnn.dll",
        "_internal\pypdfium2\__init__.py",
        "_internal\pystray\_win32.py",
        "_internal\docs\二维码.png",
        "_internal\models\PP-OCRv6_medium_rec\inference.json",
        "_internal\models\PP-OCRv6_medium_rec\inference.pdiparams",
        "release-dependencies.txt",
        "model-manifest.sha256"
    )
    if (Test-Path -LiteralPath $smallModelDirectory -PathType Container) {
        $requiredReleaseFiles += @(
            "_internal\models\PP-OCRv6_small_rec\inference.json",
            "_internal\models\PP-OCRv6_small_rec\inference.pdiparams"
        )
    }
    foreach ($relativePath in $requiredReleaseFiles) {
        if (-not (Test-Path -LiteralPath (Join-Path $builtReleaseDirectory $relativePath) -PathType Leaf)) {
            throw "Portable release is incomplete; required file is missing: $relativePath"
        }
    }
    if (-not (Get-ChildItem -LiteralPath (Join-Path $builtReleaseDirectory "_internal\numpy.libs") -Filter "*.dll" -File | Select-Object -First 1)) {
        throw "Portable release is incomplete; NumPy native DLLs are missing from _internal\numpy.libs"
    }
    $metadataDirectory = Join-Path $builtReleaseDirectory "_internal"
    foreach ($metadataPattern in @("python_bidi-*.dist-info", "pypdfium2-*.dist-info", "opencv_contrib_python-*.dist-info", "pystray-*.dist-info")) {
        if (-not (Get-ChildItem -LiteralPath $metadataDirectory -Directory -Filter $metadataPattern | Select-Object -First 1)) {
            throw "Portable release is incomplete; required Python metadata is missing: $metadataPattern"
        }
    }
    $previousReleaseDirectory = Join-Path $projectRoot (".tmp\previous-release-$(Get-Date -Format 'yyyyMMdd-HHmmss')")
    if (Test-Path -LiteralPath $releaseDirectory) {
        Copy-Item -LiteralPath $releaseDirectory -Destination $previousReleaseDirectory -Recurse -Force
        Write-Output "Previous release preserved: $previousReleaseDirectory"
    }
    New-Item -ItemType Directory -Force -Path $releaseDirectory | Out-Null
    Copy-Item -Path (Join-Path $builtReleaseDirectory "*") -Destination $releaseDirectory -Recurse -Force
    Write-Output "Portable release ready: $releaseDirectory"
    Write-Output "Copy the entire dist\DCS-OCR folder to a Windows 10/11 x64 computer and run DCS-OCR.exe. Do not copy from build."
    Invoke-BuildArtifactCleanup -ProjectRoot $projectRoot -PrevReleaseKeepCount $PrevReleaseKeep
} finally {
    Pop-Location
}
