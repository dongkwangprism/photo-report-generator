# 사진대지 PDF 생성기

PySide6 기반 데스크톱 MVP입니다. 인수확인증 PDF에서 순번, 수량, 주소를 추출하고 `1.jpg`, `2.jpg` 같은 사진 파일과 순번으로 매칭해 `사진대지.pdf`를 생성합니다.

## 설치

Windows PowerShell 기준:

```powershell
cd photo_report_app
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
```

스캔 PDF를 처리하려면 Tesseract OCR과 Poppler가 필요합니다. 배포 파일에 포함하면 사용자가 따로 설치하지 않아도 되고, 포함하지 않으면 PC에 설치된 프로그램을 사용합니다.

## 실행

```powershell
python main.py
```

## Windows 배포 파일 만들기

Windows 실행 파일은 Windows 환경에서 빌드해야 합니다. Mac에서는 GitHub Actions, Windows 가상머신,
또는 Windows PC를 사용해 빌드합니다.

```powershell
.\build_windows.ps1
```

결과 파일은 `dist\사진대지생성기.exe`입니다.

GitHub에 올린 뒤 Actions 탭에서 `Windows build`를 실행하면 Mac에서도 Windows용 실행 파일을 받을 수 있습니다.

## OCR/Poppler 포함 배포

사용자가 Tesseract OCR과 Poppler를 따로 설치하지 않게 하려면 아래 폴더를 프로젝트에 추가한 뒤
Windows에서 빌드합니다.

```text
photo_report_app/
├─ vendor/
│  ├─ tesseract/
│  │  ├─ tesseract.exe
│  │  └─ tessdata/
│  │     ├─ kor.traineddata
│  │     └─ eng.traineddata
│  └─ poppler/
│     └─ .../bin/pdftoppm.exe
```

앱은 실행 파일에 포함된 `vendor/tesseract`와 `vendor/poppler`를 먼저 찾고, 없으면 PC에 설치된
Tesseract/Poppler를 사용합니다.

Tesseract/Poppler를 포함해 배포할 때는 각 프로그램의 라이선스 파일도 함께 포함해야 합니다.

## 폴더 규칙

작업 폴더에는 인수확인증 PDF 1개와 `1.jpg`, `2.jpg`, `3.jpg` 형식의 사진 파일을 넣습니다. 출력 파일은 같은 폴더의 `사진대지.pdf`입니다.

PDF 생성에는 Windows 기본 폰트 `C:\Windows\Fonts\malgun.ttf`를 사용합니다. 파일이 없으면 폰트 오류를 표시합니다.
