# ==============================================================================
# Kosmio OS — Multi-Resolution Wallpaper Builder
# Erzeugt für alle 8 OS-Stile hochauflösende Varianten:
#   - 4K UHD (16:9):        3840x2160
#   - Ultrawide UWQHD 21:9: 3440x1440
#   - Ultrawide 5K2K 21:9:  5120x2160
#
# Für die 6 KI-generierten Artworks erfolgt seitenverhältnistreues Cover-Framing
# (ohne Verzerrung!), für Windows 8 & Windows 11 echtes natives Vektor-Rendering
# in voller 4K-/5K2K-Auflösung!
# ==============================================================================
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Drawing

$wpRoot = 'C:\Users\itm\.gemini\antigravity\scratch\kosmio-os\wallpapers'
$dir4k  = Join-Path $wpRoot '4k-16x9'
$dir21  = Join-Path $wpRoot 'ultrawide-21x9'
$dir5k  = Join-Path $wpRoot 'ultrawide-5k2k'
New-Item -ItemType Directory -Force -Path $dir4k, $dir21, $dir5k | Out-Null

$jpgCodec = [System.Drawing.Imaging.ImageCodecInfo]::GetImageEncoders() | Where-Object { $_.MimeType -eq 'image/jpeg' }
$encParams = New-Object System.Drawing.Imaging.EncoderParameters(1)
$encParams.Param[0] = New-Object System.Drawing.Imaging.EncoderParameter([System.Drawing.Imaging.Encoder]::Quality, [long]95)

function Save-JpgHighQuality($bmp, $path) {
  $bmp.Save($path, $jpgCodec, $encParams)
}

function Render-CoverVariant($srcPath, $outPath, [int]$tw, [int]$th) {
  $img = [System.Drawing.Image]::FromFile($srcPath)
  $bmp = New-Object System.Drawing.Bitmap($tw, $th)
  $g = [System.Drawing.Graphics]::FromImage($bmp)
  $g.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
  $g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::HighQuality
  $g.PixelOffsetMode = [System.Drawing.Drawing2D.PixelOffsetMode]::HighQuality
  $g.CompositingQuality = [System.Drawing.Drawing2D.CompositingQuality]::HighQuality

  # Seitenverhältnistreues Cover-Cropping (keine Stauchung bei 21:9!)
  $srcAspect = $img.Width / [double]$img.Height
  $dstAspect = $tw / [double]$th
  if ($dstAspect -gt $srcAspect) {
    $cropW = [double]$img.Width
    $cropH = $img.Width / $dstAspect
    $cropX = 0.0
    $cropY = ($img.Height - $cropH) * 0.48
  } else {
    $cropH = [double]$img.Height
    $cropW = $img.Height * $dstAspect
    $cropX = ($img.Width - $cropW) / 2.0
    $cropY = 0.0
  }
  $srcRect = New-Object System.Drawing.RectangleF([float]$cropX, [float]$cropY, [float]$cropW, [float]$cropH)
  $dstRect = New-Object System.Drawing.RectangleF(0, 0, $tw, $th)
  $g.DrawImage($img, $dstRect, $srcRect, [System.Drawing.GraphicsUnit]::Pixel)
  Save-JpgHighQuality $bmp $outPath
  $g.Dispose(); $bmp.Dispose(); $img.Dispose()
}

function Render-Win8Native($outPath, [int]$w, [int]$h) {
  $s = $h / 1080.0
  $bmp = New-Object System.Drawing.Bitmap($w, $h)
  $g = [System.Drawing.Graphics]::FromImage($bmp)
  $g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
  $g.CompositingQuality = [System.Drawing.Drawing2D.CompositingQuality]::HighQuality

  $sky = New-Object System.Drawing.Drawing2D.LinearGradientBrush(
    [System.Drawing.Point]::new(0, 0), [System.Drawing.Point]::new($w, $h),
    [System.Drawing.Color]::FromArgb(255, 0, 122, 204),
    [System.Drawing.Color]::FromArgb(255, 72, 202, 245)
  )
  $g.FillRectangle($sky, 0, 0, $w, $h)

  $sunPath = New-Object System.Drawing.Drawing2D.GraphicsPath
  $sunPath.AddEllipse([float](-300 * $s), [float](-350 * $s), [float](1650 * $s), [float](1350 * $s))
  $sunBrush = New-Object System.Drawing.Drawing2D.PathGradientBrush($sunPath)
  $sunBrush.CenterColor = [System.Drawing.Color]::FromArgb(120, 210, 245, 255)
  $sunBrush.SurroundColors = @([System.Drawing.Color]::FromArgb(0, 0, 160, 230))
  $g.FillPath($sunBrush, $sunPath)

  $planes = @(
    @([System.Drawing.PointF]::new(0, 0.2*$h), [System.Drawing.PointF]::new(0.50*$w, 0), [System.Drawing.PointF]::new(0.72*$w, 0), [System.Drawing.PointF]::new(0.18*$w, $h), [System.Drawing.PointF]::new(0, $h), 34),
    @([System.Drawing.PointF]::new(0.24*$w, $h), [System.Drawing.PointF]::new(0.76*$w, 0), [System.Drawing.PointF]::new($w, 0), [System.Drawing.PointF]::new($w, 0.52*$h), [System.Drawing.PointF]::new(0.65*$w, $h), 26)
  )
  foreach ($pl in $planes) {
    $pts = [System.Drawing.PointF[]]@($pl[0], $pl[1], $pl[2], $pl[3], $pl[4])
    $b = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb($pl[5], 255, 255, 255))
    $g.FillPolygon($b, $pts)
    $b.Dispose()
  }

  $cx = [float]($w * 0.73)
  $cy = [float]($h * 0.71)
  $stemPen = New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(220, 74, 185, 86), [float](22 * $s))
  $g.DrawBezier($stemPen, $cx, $cy + 20*$s, $cx - 80*$s, $cy + 140*$s, $cx - 130*$s, $cy + 230*$s, $cx - 170*$s, $h + 20*$s)
  $stemPen.Dispose()

  foreach ($layer in @(0, 1)) {
    for ($i = 0; $i -lt 16; $i++) {
      $ang = ($i * 360.0 / 16.0) + ($layer * 11.25)
      $st = $g.Save()
      $g.TranslateTransform($cx, $cy)
      $g.RotateTransform($ang)
      if ($layer -eq 0) { $plen = 430.0 * $s; $pw = 96.0 * $s } else { $plen = 395.0 * $s; $pw = 84.0 * $s }
      $pPath = New-Object System.Drawing.Drawing2D.GraphicsPath
      $pPath.AddBezier(0, [float](-45*$s), [float](-$pw), [float](-150*$s), [float](-$pw*0.85), [float](-$plen*0.86), 0, [float](-$plen))
      $pPath.AddBezier(0, [float](-$plen), [float]($pw*0.85), [float](-$plen*0.86), [float]($pw), [float](-150*$s), 0, [float](-45*$s))
      $pPath.CloseFigure()
      $c1 = if ($layer -eq 0) { [System.Drawing.Color]::FromArgb(235, 224, 240, 252) } else { [System.Drawing.Color]::FromArgb(250, 255, 255, 255) }
      $c2 = if ($layer -eq 0) { [System.Drawing.Color]::FromArgb(245, 244, 250, 255) } else { [System.Drawing.Color]::FromArgb(255, 236, 246, 255) }
      $pb = New-Object System.Drawing.Drawing2D.LinearGradientBrush([System.Drawing.PointF]::new(0, [float](-40*$s)), [System.Drawing.PointF]::new(0, [float](-$plen)), $c1, $c2)
      $g.FillPath($pb, $pPath)
      $ep = New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(70, 120, 185, 225), [float](2 * $s))
      $g.DrawPath($ep, $pPath)
      $pb.Dispose(); $ep.Dispose(); $pPath.Dispose()
      $g.Restore($st)
    }
  }

  $cPath = New-Object System.Drawing.Drawing2D.GraphicsPath
  $cPath.AddEllipse([float]($cx - 125*$s), [float]($cy - 125*$s), [float](250*$s), [float](250*$s))
  $cBrush = New-Object System.Drawing.Drawing2D.PathGradientBrush($cPath)
  $cBrush.CenterColor = [System.Drawing.Color]::FromArgb(255, 255, 232, 92)
  $cBrush.SurroundColors = @([System.Drawing.Color]::FromArgb(255, 235, 138, 12))
  $g.FillPath($cBrush, $cPath)
  $cBrush.Dispose(); $cPath.Dispose()
  Save-JpgHighQuality $bmp $outPath
  $sky.Dispose(); $sunBrush.Dispose(); $sunPath.Dispose(); $g.Dispose(); $bmp.Dispose()
}

function Render-Win11Native($outPath, [int]$w, [int]$h) {
  $s = $h / 1080.0
  $cx = $w / 2.0
  $cy = $h / 2.0
  $bmp = New-Object System.Drawing.Bitmap($w, $h)
  $g = [System.Drawing.Graphics]::FromImage($bmp)
  $g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
  $g.CompositingQuality = [System.Drawing.Drawing2D.CompositingQuality]::HighQuality

  $bg = New-Object System.Drawing.Drawing2D.LinearGradientBrush(
    [System.Drawing.Point]::new(0, 0), [System.Drawing.Point]::new($w, $h),
    [System.Drawing.Color]::FromArgb(255, 6, 13, 34),
    [System.Drawing.Color]::FromArgb(255, 14, 34, 82)
  )
  $g.FillRectangle($bg, 0, 0, $w, $h)

  $aura = New-Object System.Drawing.Drawing2D.GraphicsPath
  $aura.AddEllipse([float]($cx - 780*$s), [float]($cy - 580*$s), [float](1560*$s), [float](1160*$s))
  $ab = New-Object System.Drawing.Drawing2D.PathGradientBrush($aura)
  $ab.CenterColor = [System.Drawing.Color]::FromArgb(140, 26, 98, 238)
  $ab.SurroundColors = @([System.Drawing.Color]::FromArgb(0, 6, 13, 34))
  $g.FillPath($ab, $aura)

  $petals = @(
    @{ ang = -38; dx = -100; dy = 20;  rw = 620; rh = 340; c1 = @(220, 11, 34, 118);  c2 = @(235, 36, 110, 240) },
    @{ ang = 22;  dx = 110;  dy = 50;  rw = 610; rh = 330; c1 = @(225, 14, 44, 138);  c2 = @(240, 48, 132, 248) },
    @{ ang = -72; dx = -55;  dy = -95; rw = 570; rh = 310; c1 = @(230, 18, 56, 168);  c2 = @(245, 72, 162, 255) },
    @{ ang = -12; dx = 85;   dy = -75; rw = 540; rh = 290; c1 = @(232, 24, 76, 198);  c2 = @(248, 102, 188, 255) },
    @{ ang = 48;  dx = 50;   dy = 95;  rw = 510; rh = 270; c1 = @(228, 16, 52, 162);  c2 = @(242, 66, 154, 250) },
    @{ ang = -52; dx = -20;  dy = -25; rw = 430; rh = 235; c1 = @(236, 40, 112, 232); c2 = @(252, 146, 214, 255) },
    @{ ang = 8;   dx = 45;   dy = -15; rw = 390; rh = 215; c1 = @(240, 62, 144, 248); c2 = @(255, 188, 232, 255) },
    @{ ang = -22; dx = 5;    dy = 5;   rw = 290; rh = 165; c1 = @(242, 92, 174, 255); c2 = @(255, 224, 244, 255) }
  )
  foreach ($p in $petals) {
    $st = $g.Save()
    $g.TranslateTransform([float]($cx + $p.dx*$s), [float]($cy + $p.dy*$s))
    $g.RotateTransform($p.ang)
    $rw = $p.rw * $s; $rh = $p.rh * $s

    $sh = New-Object System.Drawing.Drawing2D.GraphicsPath
    $sh.AddEllipse([float](-$rw/2 - 12*$s), [float](-$rh/2 + 18*$s), [float]($rw + 24*$s), [float]($rh + 24*$s))
    $shb = New-Object System.Drawing.Drawing2D.PathGradientBrush($sh)
    $shb.CenterColor = [System.Drawing.Color]::FromArgb(115, 2, 7, 22)
    $shb.SurroundColors = @([System.Drawing.Color]::FromArgb(0, 2, 7, 22))
    $g.FillPath($shb, $sh)
    $shb.Dispose(); $sh.Dispose()

    $rect = New-Object System.Drawing.RectangleF([float](-$rw/2), [float](-$rh/2), [float]$rw, [float]$rh)
    $br = New-Object System.Drawing.Drawing2D.LinearGradientBrush(
      [System.Drawing.PointF]::new([float](-$rw/2), [float]($rh/2)),
      [System.Drawing.PointF]::new([float]($rw/2), [float](-$rh/2)),
      [System.Drawing.Color]::FromArgb($p.c1[0], $p.c1[1], $p.c1[2], $p.c1[3]),
      [System.Drawing.Color]::FromArgb($p.c2[0], $p.c2[1], $p.c2[2], $p.c2[3])
    )
    $g.FillEllipse($br, $rect)
    $br.Dispose()

    $rim = New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(90, 225, 242, 255), [float](2.0 * $s))
    $g.DrawArc($rim, $rect, 200, 130)
    $rim.Dispose()
    $g.Restore($st)
  }

  Save-JpgHighQuality $bmp $outPath
  $bg.Dispose(); $ab.Dispose(); $aura.Dispose(); $g.Dispose(); $bmp.Dispose()
}

$photoStyles = @(
  @{ id = 'macos-x';       src = 'C:\Users\itm\.gemini\antigravity\brain\d20ec97e-5442-4ca7-86a9-5a5cad7fa9ae\macos_aqua_aurora_wallpaper_1797688311572.jpg' },
  @{ id = 'ubuntu';        src = 'C:\Users\itm\.gemini\antigravity\brain\d20ec97e-5442-4ca7-86a9-5a5cad7fa9ae\ubuntu_inspired_wallpaper_1797688303705.jpg' },
  @{ id = 'windows-xp';    src = 'C:\Users\itm\.gemini\antigravity\brain\d20ec97e-5442-4ca7-86a9-5a5cad7fa9ae\sunlit_rolling_hills_wallpaper_1797688303941.jpg' },
  @{ id = 'windows-vista'; src = 'C:\Users\itm\.gemini\antigravity\brain\d20ec97e-5442-4ca7-86a9-5a5cad7fa9ae\aurora_glass_wallpaper_1797688303254.jpg' },
  @{ id = 'windows-7';     src = 'C:\Users\itm\.gemini\antigravity\brain\d20ec97e-5442-4ca7-86a9-5a5cad7fa9ae\aero_glass_sky_wallpaper_1797688304120.jpg' },
  @{ id = 'windows-10';    src = 'C:\Users\itm\.gemini\antigravity\brain\d20ec97e-5442-4ca7-86a9-5a5cad7fa9ae\volumetric_blue_laser_wallpaper_1797688315581.jpg' }
)

foreach ($st in $photoStyles) {
  $id = $st.id
  $src = if (Test-Path $st.src) { $st.src } else { Join-Path $wpRoot "kosmio-$id.png" }
  Render-CoverVariant $src (Join-Path $dir4k "kosmio-$id-3840x2160.jpg") 3840 2160
  Render-CoverVariant $src (Join-Path $dir21 "kosmio-$id-3440x1440.jpg") 3440 1440
  Render-CoverVariant $src (Join-Path $dir5k "kosmio-$id-5120x2160.jpg") 5120 2160
  Write-Output "Built 4K + 21:9 UWQHD + 21:9 5K2K for $id"
}

Render-Win8Native  (Join-Path $dir4k "kosmio-windows-8-3840x2160.jpg") 3840 2160
Render-Win8Native  (Join-Path $dir21 "kosmio-windows-8-3440x1440.jpg") 3440 1440
Render-Win8Native  (Join-Path $dir5k "kosmio-windows-8-5120x2160.jpg") 5120 2160
Write-Output "Built native vector 4K + 21:9 UWQHD + 21:9 5K2K for windows-8"

Render-Win11Native (Join-Path $dir4k "kosmio-windows-11-3840x2160.jpg") 3840 2160
Render-Win11Native (Join-Path $dir21 "kosmio-windows-11-3440x1440.jpg") 3440 1440
Render-Win11Native (Join-Path $dir5k "kosmio-windows-11-5120x2160.jpg") 5120 2160
Write-Output "Built native vector 4K + 21:9 UWQHD + 21:9 5K2K for windows-11"
