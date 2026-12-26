# ==============================================================================
# Kosmio OS — Real-Animal Codename Wallpaper Renderer (Full Color + Greyscale)
# Erzeugt aus jedem echten Tier-Masterbild (wallpapers/codenames/_masters/*.jpg)
# alle 4 unterstützten Auflösungen x 2 Farbmodi (color & greyscale = 8 Varianten):
#   - 1920x1080 (Full HD 16:9)
#   - 3840x2160 (4K UHD 16:9)
#   - 3440x1440 (UWQHD 21:9)
#   - 5120x2160 (5K2K WUHD 21:9)
# ==============================================================================

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing

$RepoRoot = Split-Path -Parent $PSScriptRoot
$CodenamesJson = Join-Path $RepoRoot 'releases\codenames.json'
$OutBase = Join-Path $PSScriptRoot 'codenames'
$MastersDir = Join-Path $OutBase '_masters'

$codenames = (Get-Content -Raw -Encoding UTF8 $CodenamesJson | ConvertFrom-Json).animals
$attributions = @{}
$attrFile = Join-Path $MastersDir 'attribution.json'
if (Test-Path $attrFile) {
    $attrObj = Get-Content -Raw -Encoding UTF8 $attrFile | ConvertFrom-Json
    foreach ($p in $attrObj.PSObject.Properties) {
        $attributions[$p.Name] = $p.Value
    }
}

$jpegCodec = [System.Drawing.Imaging.ImageCodecInfo]::GetImageEncoders() | Where-Object { $_.MimeType -eq 'image/jpeg' } | Select-Object -First 1
$encParams = New-Object System.Drawing.Imaging.EncoderParameters(1)
$encParams.Param[0] = New-Object System.Drawing.Imaging.EncoderParameter([System.Drawing.Imaging.Encoder]::Quality, 86L)

# Rec.709 Luminance-Matrix für kontraststarke, natürliche Schwarzweiß-/Greyscale-Fotografie
$greyMatrix = New-Object System.Drawing.Imaging.ColorMatrix(,(
    [float[]]@(0.2126, 0.2126, 0.2126, 0, 0),
    [float[]]@(0.7152, 0.7152, 0.7152, 0, 0),
    [float[]]@(0.0722, 0.0722, 0.0722, 0, 0),
    [float[]]@(0,      0,      0,      1, 0),
    [float[]]@(0,      0,      0,      0, 1)
))

$resolutions = @(
    @{ Id = 'fhd-16x9';       Tag = '1920x1080'; W = 1920; H = 1080 },
    @{ Id = '4k-16x9';        Tag = '3840x2160'; W = 3840; H = 2160 },
    @{ Id = 'ultrawide-21x9'; Tag = '3440x1440'; W = 3440; H = 1440 },
    @{ Id = 'ultrawide-5k2k'; Tag = '5120x2160'; W = 5120; H = 2160 }
)

function Render-Variant {
    param(
        [System.Drawing.Image]$Src,
        [int]$TargetW,
        [int]$TargetH,
        [bool]$Greyscale,
        [string]$OutPath
    )
    $srcAspect = $Src.Width / [double]$Src.Height
    $dstAspect = $TargetW / [double]$TargetH
    if ($srcAspect -gt $dstAspect) {
        $cropH = $Src.Height
        $cropW = [int][Math]::Round($cropH * $dstAspect)
        $cropX = [int][Math]::Floor(($Src.Width - $cropW) / 2.0)
        $cropY = 0
    } else {
        $cropW = $Src.Width
        $cropH = [int][Math]::Round($cropW / $dstAspect)
        $cropX = 0
        # Leicht oberhalb der Mitte (42%) beschneiden, damit Tierköpfe/Augen im 21:9-Crop ideal im Bild bleiben
        $cropY = [int][Math]::Floor(($Src.Height - $cropH) * 0.42)
    }

    $bmp = New-Object System.Drawing.Bitmap($TargetW, $TargetH, [System.Drawing.Imaging.PixelFormat]::Format24bppRgb)
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
    $g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::HighQuality
    $g.PixelOffsetMode = [System.Drawing.Drawing2D.PixelOffsetMode]::HighQuality
    $g.CompositingQuality = [System.Drawing.Drawing2D.CompositingQuality]::HighQuality

    $destRect = New-Object System.Drawing.Rectangle(0, 0, $TargetW, $TargetH)
    if ($Greyscale) {
        $ia = New-Object System.Drawing.Imaging.ImageAttributes
        $ia.SetColorMatrix($greyMatrix)
        $g.DrawImage($Src, $destRect, $cropX, $cropY, $cropW, $cropH, [System.Drawing.GraphicsUnit]::Pixel, $ia)
        $ia.Dispose()
    } else {
        $g.DrawImage($Src, $destRect, (New-Object System.Drawing.Rectangle($cropX, $cropY, $cropW, $cropH)), [System.Drawing.GraphicsUnit]::Pixel)
    }

    $dir = Split-Path -Parent $OutPath
    if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
    $bmp.Save($OutPath, $jpegCodec, $encParams)
    $g.Dispose()
    $bmp.Dispose()
}

$catalogEntries = New-Object System.Collections.ArrayList
$totalFiles = 0

foreach ($animal in $codenames) {
    $cid = $animal.codename.ToLowerInvariant()
    $masterPath = Join-Path $MastersDir "$cid.jpg"
    if (-not (Test-Path $masterPath)) {
        throw "Fehlendes Masterbild für Codename '$($animal.codename)': $masterPath"
    }

    $variantsColor = @{}
    $variantsGrey = @{}
    $needsRender = $false
    foreach ($r in $resolutions) {
        $relColor = "codenames/$cid/color/kosmio-codename-$cid-color-$($r.Tag).jpg"
        $relGrey  = "codenames/$cid/greyscale/kosmio-codename-$cid-greyscale-$($r.Tag).jpg"
        $variantsColor[$r.Tag] = $relColor
        $variantsGrey[$r.Tag]  = $relGrey
        $totalFiles += 2
        if (-not (Test-Path (Join-Path $PSScriptRoot $relColor)) -or -not (Test-Path (Join-Path $PSScriptRoot $relGrey))) {
            $needsRender = $true
        }
    }
    if ($needsRender) {
        Write-Host "[Render] $($animal.codename) ($($animal.german)) -> 4 Auflösungen x (Color + Greyscale)..."
        $img = [System.Drawing.Image]::FromFile($masterPath)
        try {
            foreach ($r in $resolutions) {
                $outColor = Join-Path $PSScriptRoot $variantsColor[$r.Tag]
                $outGrey  = Join-Path $PSScriptRoot $variantsGrey[$r.Tag]
                if (-not (Test-Path $outColor)) { Render-Variant -Src $img -TargetW $r.W -TargetH $r.H -Greyscale $false -OutPath $outColor }
                if (-not (Test-Path $outGrey))  { Render-Variant -Src $img -TargetW $r.W -TargetH $r.H -Greyscale $true  -OutPath $outGrey  }
            }
        } finally {
            $img.Dispose()
        }
    }
    $attr = $attributions[$cid]
    [void]$catalogEntries.Add([ordered]@{
        id        = $cid
        codename  = $animal.codename
        german    = $animal.german
        english   = $animal.english
        source    = if ($attr) { $attr.source } else { 'Kosmio OS' }
        license   = if ($attr) { $attr.license } else { 'CC0' }
        artist    = if ($attr) { $attr.artist } else { 'Kosmio OS' }
        url       = if ($attr) { $attr.url } else { '' }
        color     = $variantsColor
        greyscale = $variantsGrey
    })
}

$manifest = [ordered]@{
    collection     = 'Kosmio OS Codename Real-Animal Wallpaper Pack (Full Color & Greyscale)'
    copyright      = 'Copyright © 2026 Thomas Müller (itm)'
    total_animals  = $catalogEntries.Count
    total_files    = $totalFiles
    resolutions    = @('1920x1080', '3840x2160', '3440x1440', '5120x2160')
    tones          = @('color', 'greyscale')
    animals        = $catalogEntries
}
$manifestJson = ($manifest | ConvertTo-Json -Depth 6) + "`n"
$manifestPath = Join-Path $OutBase 'codenames-wallpapers.json'
[System.IO.File]::WriteAllText($manifestPath, $manifestJson.Replace("`r`n", "`n"), (New-Object System.Text.UTF8Encoding($false)))

Write-Host "[FERTIG] $totalFiles echte Tier-Wallpapers (Full Color & Greyscale) für $($catalogEntries.Count) Codenames gerendert!"
