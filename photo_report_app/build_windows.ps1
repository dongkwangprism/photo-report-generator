$ErrorActionPreference = "Stop"

Set-Location $PSScriptRoot

if (-not (Test-Path ".venv")) {
    py -3 -m venv .venv
}

.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip install pyinstaller
.\.venv\Scripts\pyinstaller.exe --clean .\사진대지생성기.spec

Write-Host ""
Write-Host "빌드 완료: dist\사진대지생성기.exe"
Write-Host "vendor\tesseract, vendor\poppler 폴더가 있으면 exe에 같이 포함됩니다."
