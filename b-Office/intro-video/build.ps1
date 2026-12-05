[CmdletBinding()]
param(
    [switch]$KeyframesOnly,
    [switch]$CoverOnly,
    [switch]$SkipMusic,
    [int]$Workers = 4,
    [int]$Fps = 30
)

$ErrorActionPreference = 'Stop'
$here = $PSScriptRoot

if (-not $SkipMusic -and -not $KeyframesOnly -and -not $CoverOnly) {
    Write-Host 'Synthesizing custom soundtrack...'
    python (Join-Path $here 'compose_music.py')
    if ($LASTEXITCODE -ne 0) { throw "compose_music.py failed with exit code $LASTEXITCODE" }
}

if ($CoverOnly) {
    Write-Host 'Rendering video cover...'
    node (Join-Path $here 'render_video.mjs') --cover
    if ($LASTEXITCODE -ne 0) { throw "render_video.mjs --cover failed with exit code $LASTEXITCODE" }
}
elseif ($KeyframesOnly) {
    Write-Host 'Capturing visual QA keyframes...'
    node (Join-Path $here 'render_video.mjs') --keyframes
    if ($LASTEXITCODE -ne 0) { throw "render_video.mjs --keyframes failed with exit code $LASTEXITCODE" }
}
else {
    Write-Host "Rendering full 1080p video (workers=$Workers, fps=$Fps)..."
    node (Join-Path $here 'render_video.mjs') --workers $Workers --fps $Fps
    if ($LASTEXITCODE -ne 0) { throw "render_video.mjs failed with exit code $LASTEXITCODE" }
}
