$ErrorActionPreference = 'Stop'
$framework = "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319"
Push-Location -LiteralPath $PSScriptRoot
try {
    New-Item -ItemType Directory -Force -Path build | Out-Null
    Add-Type -AssemblyName System.Drawing
    $bitmap = [Drawing.Bitmap]::new(64,64)
    $graphics = [Drawing.Graphics]::FromImage($bitmap)
    $graphics.Clear([Drawing.Color]::FromArgb(36,101,216))
    $colors = @([Drawing.Brushes]::White,[Drawing.Brushes]::SkyBlue,[Drawing.Brushes]::LightCyan)
    $tiles = @(0,1,0,1,2,1,2,0,2)
    for ($i=0; $i -lt 9; $i++) {
        $graphics.FillRectangle($colors[$tiles[$i]], 9+($i%3)*16, 9+[Math]::Floor($i/3)*16, 14, 14)
    }
    $graphics.Dispose()
    $iconFile = [IO.File]::Create((Join-Path $PSScriptRoot 'build\Mosaic.ico'))
    try { [Drawing.Icon]::FromHandle($bitmap.GetHicon()).Save($iconFile) }
    finally { $iconFile.Dispose(); $bitmap.Dispose() }
    $references = @('WindowsBase','PresentationCore','PresentationFramework') | ForEach-Object {
        "/reference:$framework\WPF\$_.dll"
    }
    & "$framework\csc.exe" /nologo /target:winexe /codepage:65001 /optimize+ /out:build\Mosaic.exe /win32icon:build\Mosaic.ico /resource:Window.xaml,Window.xaml /reference:System.Xaml.dll,System.Web.Extensions.dll,System.Windows.Forms.dll @references Studio.cs
    if ($LASTEXITCODE -ne 0) { throw "Build failed" }
    Copy-Item -LiteralPath 'build\Mosaic.exe' -Destination 'Mosaic.exe' -Force
} finally { Pop-Location }
