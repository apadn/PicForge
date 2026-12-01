$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

Write-Host "==> 检查依赖" -ForegroundColor Cyan
python -c "import PySide6, PIL, pillow_heif, rawpy, pillow_jxl, PyInstaller; print('deps ok')"

Write-Host "==> 生成图标资源" -ForegroundColor Cyan
python make_icon.py

Write-Host "==> 开始打包（首次约 2-5 分钟）" -ForegroundColor Cyan
python -m PyInstaller --noconfirm --clean PicForge.spec

Write-Host ""
Write-Host "==> 完成：dist\PicForge.exe" -ForegroundColor Green
Get-Item dist\PicForge.exe | Select-Object FullName, @{N='SizeMB';E={[math]::Round($_.Length/1MB,1)}}
