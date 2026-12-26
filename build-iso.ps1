<#
.SYNOPSIS
    Kosmio OS — Turnkey Docker ISO Builder für Windows (PowerShell)

.DESCRIPTION
    Baut die bootfähige Kosmio OS ISO inkl. aktueller Build-Time-Paketversionen
    (/opt/kosmio-offline-repo), geführtem grafischem Installer (openSUSE/Ubuntu-Stil),
    COSMIC Desktop (Wayland), allen Treibern, Vivaldi, Steam/Proton, dynamischem
    Esperanto-Tier-Bootscreen und Android/macOS/Windows-Subsystemen.

.EXAMPLE
    .\build-iso.ps1 -CheckOnly
    Prüft Docker-Image, profiledef.sh (mit set -u), Bootscreen, GUI-Installer & Tests.

.EXAMPLE
    .\build-iso.ps1
    Lädt alle tagesaktuellen Paketversionen herunter und baut die bootfähige ISO nach .\out\

.EXAMPLE
    .\build-iso.ps1 -Edition slim
    Baut die kompakte Slim-Edition (~4 GB) ohne Schwergewicht-Pakete und Offline-Repo.

.EXAMPLE
    .\build-iso.ps1 -NoOfflineRepo
    Baut eine kompaktere ISO ohne eingebettetes Offline-Paket-Repository.

.EXAMPLE
    .\build-iso.ps1 -WithAur
    Baut zusätzlich Waydroid & Darling aus den enthaltenen PKGBUILDs direkt mit ein.
#>

[CmdletBinding()]
param(
    [ValidateSet("full", "slim")]
    [string]$Edition = "full",
    [switch]$CheckOnly,
    [switch]$WithAur,
    [switch]$NoOfflineRepo,
    [switch]$NoWaydroidImages,
    [switch]$BumpFix,
    [switch]$BumpFeature,
    [switch]$RebuildImage
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$ImageName = "kosmio-os-builder:v3"

Write-Host "=================================================================" -ForegroundColor Cyan
Write-Host "  Kosmio OS — Docker ISO Builder (Windows PowerShell)" -ForegroundColor Cyan
Write-Host "=================================================================" -ForegroundColor Cyan

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw "Docker wurde nicht gefunden. Bitte Docker Desktop starten."
}

$dockerInfo = docker info 2>&1
if ($LASTEXITCODE -ne 0) {
    throw "Docker Daemon ist nicht erreichbar. Bitte Docker Desktop starten.`n$dockerInfo"
}

$existingImage = docker images -q $ImageName
if (-not $existingImage -or $RebuildImage) {
    Write-Host "[1/2] Baue Archiso Docker-Builder-Image ($ImageName)..." -ForegroundColor Yellow
    docker build -f (Join-Path $RepoRoot "docker\Dockerfile.builder") -t $ImageName $RepoRoot
    if ($LASTEXITCODE -ne 0) { throw "Docker-Image-Build fehlgeschlagen." }
} else {
    Write-Host "[1/2] Nutze vorhandenes Builder-Image ($ImageName)..." -ForegroundColor Green
}

$containerArgs = @("--edition", $Edition)
if ($CheckOnly)     { $containerArgs += "--check-only" }
if ($WithAur)       { $containerArgs += "--with-aur" }
if ($NoOfflineRepo)    { $containerArgs += "--no-offline-repo" }
if ($NoWaydroidImages) { $containerArgs += "--no-waydroid-images" }
if ($BumpFix)       { $containerArgs += "--bump-fix" }
if ($BumpFeature)   { $containerArgs += "--bump-feature" }

Write-Host "[2/2] Starte Kosmio OS ISO-Build im privilegierten Arch-Container..." -ForegroundColor Yellow
$mountSpec = "${RepoRoot}:/workspace"

docker run --rm --privileged `
    -v $mountSpec `
    -v kosmio-pacman-cache:/var/cache/pacman/pkg `
    $ImageName @containerArgs

if ($LASTEXITCODE -ne 0) {
    throw "ISO-Build im Docker-Container fehlgeschlagen (Exit-Code $LASTEXITCODE)."
}

Write-Host "`n[OK] Fertig! Ausgabe liegt in: $(Join-Path $RepoRoot 'out')" -ForegroundColor Green
