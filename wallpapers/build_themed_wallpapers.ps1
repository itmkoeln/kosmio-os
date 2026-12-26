# ==============================================================================
# Kosmio OS — Light & Dark Multi-Resolution Theme Wallpaper Builder
# Erzeugt für alle 10 OS-Stile jeweils eine Light- UND Dark-Mode-Variante
# in 4K UHD (3840x2160) UND 21:9 Ultrawide (3440x1440):
#   macos-x, windows-98, windows-2000, windows-xp, windows-vista,
#   windows-7, windows-8, windows-10, windows-11, ubuntu
# ==============================================================================
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing

$wpRoot = 'C:\Users\itm\.gemini\antigravity\scratch\kosmio-os\wallpapers'
$themeRoot = Join-Path $wpRoot 'themes'
New-Item -ItemType Directory -Force -Path $themeRoot | Out-Null

$jpgCodec = [System.Drawing.Imaging.ImageCodecInfo]::GetImageEncoders() | Where-Object { $_.MimeType -eq 'image/jpeg' }
$encParams = New-Object System.Drawing.Imaging.EncoderParameters(1)
$encParams.Param[0] = New-Object System.Drawing.Imaging.EncoderParameter([System.Drawing.Imaging.Encoder]::Quality, [long]94)

function Save-Jpg($bmp, $path) {
  $dir = Split-Path -Parent $path
  New-Item -ItemType Directory -Force -Path $dir | Out-Null
  $bmp.Save($path, $jpgCodec, $encParams)
}

function Draw-GradedCover($srcPath, $outPath, [int]$tw, [int]$th, [float]$brightness, [float]$contrast, $tintColor, [int]$tintAlpha, [bool]$addStars) {
  $img = [System.Drawing.Image]::FromFile($srcPath)
  $bmp = New-Object System.Drawing.Bitmap($tw, $th)
  $g = [System.Drawing.Graphics]::FromImage($bmp)
  $g.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
  $g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
  $g.CompositingQuality = [System.Drawing.Drawing2D.CompositingQuality]::HighQuality

  $srcAspect = $img.Width / [double]$img.Height
  $dstAspect = $tw / [double]$th
  if ($dstAspect -gt $srcAspect) {
    $cropW = [double]$img.Width; $cropH = $img.Width / $dstAspect; $cropX = 0.0; $cropY = ($img.Height - $cropH) * 0.48
  } else {
    $cropH = [double]$img.Height; $cropW = $img.Height * $dstAspect; $cropX = ($img.Width - $cropW) / 2.0; $cropY = 0.0
  }

  $c = $contrast; $t = $brightness + (1.0 - $c) * 0.5
  $cm = New-Object System.Drawing.Imaging.ColorMatrix
  $cm.Matrix00 = $c; $cm.Matrix11 = $c; $cm.Matrix22 = $c; $cm.Matrix33 = 1.0; $cm.Matrix44 = 1.0
  $cm.Matrix40 = $t; $cm.Matrix41 = $t; $cm.Matrix42 = $t
  $ia = New-Object System.Drawing.Imaging.ImageAttributes
  $ia.SetColorMatrix($cm)

  $dstRect = New-Object System.Drawing.Rectangle(0, 0, $tw, $th)
  $g.DrawImage($img, $dstRect, [int]$cropX, [int]$cropY, [int]$cropW, [int]$cropH, [System.Drawing.GraphicsUnit]::Pixel, $ia)

  if ($tintAlpha -gt 0) {
    $tb = New-Object System.Drawing.Drawing2D.LinearGradientBrush(
      [System.Drawing.Point]::new(0, 0), [System.Drawing.Point]::new($tw, $th),
      [System.Drawing.Color]::FromArgb($tintAlpha, $tintColor.R, $tintColor.G, $tintColor.B),
      [System.Drawing.Color]::FromArgb([int]($tintAlpha * 0.65), $tintColor.R, $tintColor.G, $tintColor.B)
    )
    $g.FillRectangle($tb, 0, 0, $tw, $th)
    $tb.Dispose()
  }

  if ($addStars) {
    $rng = New-Object System.Random(42)
    for ($i = 0; $i -lt 95; $i++) {
      $sx = $rng.Next(0, $tw); $sy = $rng.Next(0, [int]($th * 0.52)); $sr = $rng.Next(2, 6)
      $sb = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb($rng.Next(110, 235), 225, 240, 255))
      $g.FillEllipse($sb, $sx, $sy, $sr, $sr)
      $sb.Dispose()
    }
  }

  Save-Jpg $bmp $outPath
  $ia.Dispose(); $g.Dispose(); $bmp.Dispose(); $img.Dispose()
}

function Render-Win98($outPath, [int]$w, [int]$h, [bool]$isDark) {
  $s = $h / 1080.0
  $bmp = New-Object System.Drawing.Bitmap($w, $h)
  $g = [System.Drawing.Graphics]::FromImage($bmp)
  $g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias

  $cTop = if ($isDark) { [System.Drawing.Color]::FromArgb(255, 3, 28, 34) } else { [System.Drawing.Color]::FromArgb(255, 0, 138, 138) }
  $cBot = if ($isDark) { [System.Drawing.Color]::FromArgb(255, 6, 56, 62) } else { [System.Drawing.Color]::FromArgb(255, 0, 108, 114) }
  $bg = New-Object System.Drawing.Drawing2D.LinearGradientBrush([System.Drawing.Point]::new(0, 0), [System.Drawing.Point]::new($w, $h), $cTop, $cBot)
  $g.FillRectangle($bg, 0, 0, $w, $h)

  # Subtle retro 98 architectural pixel grid + glowing horizon band
  $gridColor = if ($isDark) { [System.Drawing.Color]::FromArgb(30, 0, 229, 255) } else { [System.Drawing.Color]::FromArgb(28, 255, 255, 255) }
  $pen = New-Object System.Drawing.Pen($gridColor, [float](1.5 * $s))
  $step = [int](96 * $s)
  for ($x = 0; $x -lt $w; $x += $step) { $g.DrawLine($pen, $x, 0, $x, $h) }
  for ($y = 0; $y -lt $h; $y += $step) { $g.DrawLine($pen, 0, $y, $w, $y) }

  # Soft classic-inspired radial centerpiece glow
  $gp = New-Object System.Drawing.Drawing2D.GraphicsPath
  $gp.AddEllipse([float]($w * 0.18), [float]($h * 0.14), [float]($w * 0.64), [float]($h * 0.72))
  $gb = New-Object System.Drawing.Drawing2D.PathGradientBrush($gp)
  $gb.CenterColor = if ($isDark) { [System.Drawing.Color]::FromArgb(110, 0, 198, 198) } else { [System.Drawing.Color]::FromArgb(95, 165, 255, 250) }
  $gb.SurroundColors = @([System.Drawing.Color]::FromArgb(0, 0, 128, 128))
  $g.FillPath($gb, $gp)

  # Crisp classic beveled geometric accent tiles (nod to 98 desktop motif, no logo)
  $tileCols = if ($isDark) {
    @([System.Drawing.Color]::FromArgb(75, 0, 210, 210), [System.Drawing.Color]::FromArgb(55, 40, 160, 255))
  } else {
    @([System.Drawing.Color]::FromArgb(65, 255, 255, 255), [System.Drawing.Color]::FromArgb(55, 190, 255, 245))
  }
  $b1 = New-Object System.Drawing.SolidBrush($tileCols[0])
  $b2 = New-Object System.Drawing.SolidBrush($tileCols[1])
  $g.FillRectangle($b1, [float]($w*0.07), [float]($h*0.14), [float](240*$s), [float](180*$s))
  $g.FillRectangle($b2, [float]($w*0.76), [float]($h*0.64), [float](310*$s), [float](210*$s))

  Save-Jpg $bmp $outPath
  $b1.Dispose(); $b2.Dispose(); $gb.Dispose(); $gp.Dispose(); $pen.Dispose(); $bg.Dispose(); $g.Dispose(); $bmp.Dispose()
}

function Render-Win2000($outPath, [int]$w, [int]$h, [bool]$isDark) {
  $s = $h / 1080.0
  $bmp = New-Object System.Drawing.Bitmap($w, $h)
  $g = [System.Drawing.Graphics]::FromImage($bmp)
  $g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias

  $cTop = if ($isDark) { [System.Drawing.Color]::FromArgb(255, 10, 22, 44) } else { [System.Drawing.Color]::FromArgb(255, 62, 118, 174) }
  $cBot = if ($isDark) { [System.Drawing.Color]::FromArgb(255, 22, 46, 82) } else { [System.Drawing.Color]::FromArgb(255, 42, 86, 138) }
  $bg = New-Object System.Drawing.Drawing2D.LinearGradientBrush([System.Drawing.Point]::new(0, 0), [System.Drawing.Point]::new($w, $h), $cTop, $cBot)
  $g.FillRectangle($bg, 0, 0, $w, $h)

  # Clean enterprise architectural diagonal panels (Win2000 Professional aesthetic)
  $p1Col = if ($isDark) { [System.Drawing.Color]::FromArgb(42, 92, 168, 245) } else { [System.Drawing.Color]::FromArgb(38, 235, 246, 255) }
  $p2Col = if ($isDark) { [System.Drawing.Color]::FromArgb(30, 140, 200, 255) } else { [System.Drawing.Color]::FromArgb(26, 255, 255, 255) }
  $b1 = New-Object System.Drawing.SolidBrush($p1Col)
  $b2 = New-Object System.Drawing.SolidBrush($p2Col)
  $g.FillPolygon($b1, [System.Drawing.PointF[]]@([System.Drawing.PointF]::new(0,0),[System.Drawing.PointF]::new($w*0.42,0),[System.Drawing.PointF]::new($w*0.26,$h),[System.Drawing.PointF]::new(0,$h)))
  $g.FillPolygon($b2, [System.Drawing.PointF[]]@([System.Drawing.PointF]::new($w*0.64,0),[System.Drawing.PointF]::new($w,0),[System.Drawing.PointF]::new($w,$h),[System.Drawing.PointF]::new($w*0.80,$h)))

  $linePen = New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(75, 160, 210, 255), [float](2.2 * $s))
  $g.DrawLine($linePen, [float]($w*0.42), 0, [float]($w*0.26), $h)
  $g.DrawLine($linePen, [float]($w*0.64), 0, [float]($w*0.80), $h)

  Save-Jpg $bmp $outPath
  $linePen.Dispose(); $b1.Dispose(); $b2.Dispose(); $bg.Dispose(); $g.Dispose(); $bmp.Dispose()
}

function Render-Win8($outPath, [int]$w, [int]$h, [bool]$isDark) {
  $s = $h / 1080.0
  $bmp = New-Object System.Drawing.Bitmap($w, $h)
  $g = [System.Drawing.Graphics]::FromImage($bmp)
  $g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias

  $c1 = if ($isDark) { [System.Drawing.Color]::FromArgb(255, 6, 18, 46) } else { [System.Drawing.Color]::FromArgb(255, 0, 122, 204) }
  $c2 = if ($isDark) { [System.Drawing.Color]::FromArgb(255, 12, 58, 114) } else { [System.Drawing.Color]::FromArgb(255, 72, 202, 245) }
  $sky = New-Object System.Drawing.Drawing2D.LinearGradientBrush([System.Drawing.Point]::new(0,0), [System.Drawing.Point]::new($w,$h), $c1, $c2)
  $g.FillRectangle($sky, 0, 0, $w, $h)

  $planeAlpha = if ($isDark) { 20 } else { 32 }
  $pb0 = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb($planeAlpha, 160, 230, 255))
  $g.FillPolygon($pb0, [System.Drawing.PointF[]]@([System.Drawing.PointF]::new(0,0.2*$h),[System.Drawing.PointF]::new(0.50*$w,0),[System.Drawing.PointF]::new(0.72*$w,0),[System.Drawing.PointF]::new(0.18*$w,$h),[System.Drawing.PointF]::new(0,$h)))
  $pb0.Dispose()

  $cx = [float]($w * 0.73); $cy = [float]($h * 0.71)
  foreach ($layer in @(0, 1)) {
    for ($i = 0; $i -lt 16; $i++) {
      $ang = ($i * 360.0 / 16.0) + ($layer * 11.25)
      $st = $g.Save(); $g.TranslateTransform($cx, $cy); $g.RotateTransform($ang)
      if ($layer -eq 0) { $plen = 430.0 * $s; $pw = 96.0 * $s } else { $plen = 395.0 * $s; $pw = 84.0 * $s }
      $pPath = New-Object System.Drawing.Drawing2D.GraphicsPath
      $pPath.AddBezier(0, [float](-45*$s), [float](-$pw), [float](-150*$s), [float](-$pw*0.85), [float](-$plen*0.86), 0, [float](-$plen))
      $pPath.AddBezier(0, [float](-$plen), [float]($pw*0.85), [float](-$plen*0.86), [float]($pw), [float](-150*$s), 0, [float](-45*$s))
      $pPath.CloseFigure()
      $pc1 = if ($isDark) { [System.Drawing.Color]::FromArgb(225, 110, 188, 255) } else { [System.Drawing.Color]::FromArgb(242, 232, 245, 255) }
      $pc2 = if ($isDark) { [System.Drawing.Color]::FromArgb(245, 215, 242, 255) } else { [System.Drawing.Color]::FromArgb(255, 255, 255, 255) }
      $pb = New-Object System.Drawing.Drawing2D.LinearGradientBrush([System.Drawing.PointF]::new(0,[float](-40*$s)), [System.Drawing.PointF]::new(0,[float](-$plen)), $pc1, $pc2)
      $g.FillPath($pb, $pPath)
      $pb.Dispose(); $pPath.Dispose(); $g.Restore($st)
    }
  }
  $cPath = New-Object System.Drawing.Drawing2D.GraphicsPath
  $cPath.AddEllipse([float]($cx - 125*$s), [float]($cy - 125*$s), [float](250*$s), [float](250*$s))
  $cBrush = New-Object System.Drawing.Drawing2D.PathGradientBrush($cPath)
  $cBrush.CenterColor = [System.Drawing.Color]::FromArgb(255, 255, 232, 92)
  $cBrush.SurroundColors = @([System.Drawing.Color]::FromArgb(255, 235, 138, 12))
  $g.FillPath($cBrush, $cPath)
  Save-Jpg $bmp $outPath
  $cBrush.Dispose(); $cPath.Dispose(); $sky.Dispose(); $g.Dispose(); $bmp.Dispose()
}

function Render-Win11($outPath, [int]$w, [int]$h, [bool]$isDark) {
  $s = $h / 1080.0; $cx = $w / 2.0; $cy = $h / 2.0
  $bmp = New-Object System.Drawing.Bitmap($w, $h)
  $g = [System.Drawing.Graphics]::FromImage($bmp)
  $g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias

  $bg1 = if ($isDark) { [System.Drawing.Color]::FromArgb(255, 6, 13, 34) } else { [System.Drawing.Color]::FromArgb(255, 224, 239, 255) }
  $bg2 = if ($isDark) { [System.Drawing.Color]::FromArgb(255, 14, 34, 82) } else { [System.Drawing.Color]::FromArgb(255, 244, 249, 255) }
  $bg = New-Object System.Drawing.Drawing2D.LinearGradientBrush([System.Drawing.Point]::new(0,0), [System.Drawing.Point]::new($w,$h), $bg1, $bg2)
  $g.FillRectangle($bg, 0, 0, $w, $h)

  $petals = @(
    @{ ang = -38; dx = -100; dy = 20;  rw = 620; rh = 340 },
    @{ ang = 22;  dx = 110;  dy = 50;  rw = 610; rh = 330 },
    @{ ang = -72; dx = -55;  dy = -95; rw = 570; rh = 310 },
    @{ ang = -12; dx = 85;   dy = -75; rw = 540; rh = 290 },
    @{ ang = 48;  dx = 50;   dy = 95;  rw = 510; rh = 270 },
    @{ ang = -52; dx = -20;  dy = -25; rw = 430; rh = 235 },
    @{ ang = 8;   dx = 45;   dy = -15; rw = 390; rh = 215 },
    @{ ang = -22; dx = 5;    dy = 5;   rw = 290; rh = 165 }
  )
  $idx = 0
  foreach ($p in $petals) {
    $idx++
    $st = $g.Save(); $g.TranslateTransform([float]($cx + $p.dx*$s), [float]($cy + $p.dy*$s)); $g.RotateTransform($p.ang)
    $rw = $p.rw * $s; $rh = $p.rh * $s
    $rect = New-Object System.Drawing.RectangleF([float](-$rw/2), [float](-$rh/2), [float]$rw, [float]$rh)
    if ($isDark) {
      $c1 = [System.Drawing.Color]::FromArgb(228, [int](14 + $idx*8), [int](42 + $idx*14), [int](138 + $idx*14))
      $c2 = [System.Drawing.Color]::FromArgb(245, [int](58 + $idx*20), [int](136 + $idx*12), 255)
    } else {
      $c1 = [System.Drawing.Color]::FromArgb(220, [int](64 + $idx*14), [int](142 + $idx*10), [int](236 + $idx*2))
      $c2 = [System.Drawing.Color]::FromArgb(240, [int](168 + $idx*10), [int](212 + $idx*4), 255)
    }
    $br = New-Object System.Drawing.Drawing2D.LinearGradientBrush([System.Drawing.PointF]::new([float](-$rw/2),[float]($rh/2)), [System.Drawing.PointF]::new([float]($rw/2),[float](-$rh/2)), $c1, $c2)
    $g.FillEllipse($br, $rect)
    $br.Dispose(); $g.Restore($st)
  }
  Save-Jpg $bmp $outPath
  $bg.Dispose(); $g.Dispose(); $bmp.Dispose()
}

$resList = @(@(3840, 2160, '3840x2160'), @(3440, 1440, '3440x1440'))

# 1. Pure native vector/studio renders (Win98, Win2000, Win8, Win11)
foreach ($r in $resList) {
  $w = $r[0]; $h = $r[1]; $tag = $r[2]
  Render-Win98   (Join-Path $themeRoot "windows-98\light\kosmio-windows-98-light-$tag.jpg")   $w $h $false
  Render-Win98   (Join-Path $themeRoot "windows-98\dark\kosmio-windows-98-dark-$tag.jpg")     $w $h $true
  Render-Win2000 (Join-Path $themeRoot "windows-2000\light\kosmio-windows-2000-light-$tag.jpg") $w $h $false
  Render-Win2000 (Join-Path $themeRoot "windows-2000\dark\kosmio-windows-2000-dark-$tag.jpg")   $w $h $true
  Render-Win8    (Join-Path $themeRoot "windows-8\light\kosmio-windows-8-light-$tag.jpg")     $w $h $false
  Render-Win8    (Join-Path $themeRoot "windows-8\dark\kosmio-windows-8-dark-$tag.jpg")       $w $h $true
  Render-Win11   (Join-Path $themeRoot "windows-11\light\kosmio-windows-11-light-$tag.jpg")   $w $h $false
  Render-Win11   (Join-Path $themeRoot "windows-11\dark\kosmio-windows-11-dark-$tag.jpg")     $w $h $true
}
Write-Output "Built Light & Dark 4K + 21:9 for windows-98, windows-2000, windows-8, windows-11"

# 2. Studio-graded Light & Dark pairs from the 6 high-res illustrated/photo masters
$gradedStyles = @(
  @{ id = 'macos-x';       src = 'kosmio-macos-x.png';       lb = 0.24; lc = 1.05; lt = [System.Drawing.Color]::FromArgb(255,155,220,255); la = 65;  db = -0.04; dc = 1.08; dt = [System.Drawing.Color]::FromArgb(255,6,14,42);  da = 42;  ds = $true  },
  @{ id = 'ubuntu';        src = 'kosmio-ubuntu.png';        lb = 0.26; lc = 1.02; lt = [System.Drawing.Color]::FromArgb(255,255,205,175); la = 72;  db = -0.08; dc = 1.12; dt = [System.Drawing.Color]::FromArgb(255,26,6,34);  da = 68;  ds = $false },
  @{ id = 'windows-xp';    src = 'kosmio-windows-xp.png';    lb = 0.03; lc = 1.04; lt = [System.Drawing.Color]::FromArgb(255,255,255,240); la = 12;  db = -0.34; dc = 1.15; dt = [System.Drawing.Color]::FromArgb(255,8,20,58);  da = 128; ds = $true  },
  @{ id = 'windows-vista'; src = 'kosmio-windows-vista.png'; lb = 0.28; lc = 1.00; lt = [System.Drawing.Color]::FromArgb(255,180,255,242); la = 78;  db = -0.05; dc = 1.10; dt = [System.Drawing.Color]::FromArgb(255,4,22,28);  da = 48;  ds = $false },
  @{ id = 'windows-7';     src = 'kosmio-windows-7.png';     lb = 0.04; lc = 1.04; lt = [System.Drawing.Color]::FromArgb(255,220,245,255); la = 18;  db = -0.32; dc = 1.18; dt = [System.Drawing.Color]::FromArgb(255,6,22,64);  da = 125; ds = $true  },
  @{ id = 'windows-10';    src = 'kosmio-windows-10.png';    lb = 0.34; lc = 0.96; lt = [System.Drawing.Color]::FromArgb(255,185,232,255); la = 92;  db = -0.05; dc = 1.10; dt = [System.Drawing.Color]::FromArgb(255,4,12,32);  da = 45;  ds = $false }
)
foreach ($st in $gradedStyles) {
  $srcFile = Join-Path $wpRoot $st.src
  foreach ($r in $resList) {
    $w = $r[0]; $h = $r[1]; $tag = $r[2]
    Draw-GradedCover $srcFile (Join-Path $themeRoot "$($st.id)\light\kosmio-$($st.id)-light-$tag.jpg") $w $h $st.lb $st.lc $st.lt $st.la $false
    Draw-GradedCover $srcFile (Join-Path $themeRoot "$($st.id)\dark\kosmio-$($st.id)-dark-$tag.jpg")   $w $h $st.db $st.dc $st.dt $st.da $st.ds
  }
  Write-Output "Built Light & Dark 4K + 21:9 for $($st.id)"
}
