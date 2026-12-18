param(
    [ValidateSet("PP-OCRv6_medium_rec", "PP-OCRv6_small_rec", "PP-OCRv6_tiny_rec")]
    [string]$ModelName = "PP-OCRv6_medium_rec"
)

$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $PSScriptRoot
$modelDirectory = Join-Path $projectRoot "models\$ModelName"
if (Test-Path -LiteralPath $modelDirectory) {
    throw "Model directory already exists; remove or rename it before preparing a new copy: $modelDirectory"
}
$modelsRoot = Join-Path $projectRoot "models"
$archivePath = Join-Path $modelsRoot "${ModelName}_infer.tar"
$extractPath = Join-Path $modelsRoot "_extract_$ModelName"
$modelUrl = "https://paddle-model-ecology.bj.bcebos.com/paddlex/official_inference_model/paddle3.0.0/${ModelName}_infer.tar"

New-Item -ItemType Directory -Force -Path $extractPath | Out-Null
try {
    Invoke-WebRequest -Uri $modelUrl -OutFile $archivePath
    tar -xf $archivePath -C $extractPath
    $metadata = Get-ChildItem -LiteralPath $extractPath -Recurse -Filter "inference.json" -File | Select-Object -First 1
    if (-not $metadata) { throw "The model archive does not contain inference.json" }
    $sourceDirectory = $metadata.Directory.FullName
    New-Item -ItemType Directory -Path $modelDirectory | Out-Null
    Copy-Item -Path (Join-Path $sourceDirectory "*") -Destination $modelDirectory -Recurse -Force
    if (-not (Test-Path -LiteralPath (Join-Path $modelDirectory "inference.pdiparams"))) {
        throw "The extracted model does not contain inference.pdiparams"
    }
    Write-Output "Prepared PaddleOCR model at $modelDirectory"
} finally {
    if (Test-Path -LiteralPath $archivePath) { Remove-Item -LiteralPath $archivePath -Force }
    if (Test-Path -LiteralPath $extractPath) { Remove-Item -LiteralPath $extractPath -Recurse -Force }
}
