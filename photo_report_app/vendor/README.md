# bundled Windows tools

Put portable Windows builds of Tesseract OCR and Poppler here before building the Windows executable.

Expected layout:

```text
vendor/
├─ tesseract/
│  ├─ tesseract.exe
│  └─ tessdata/
│     ├─ kor.traineddata
│     └─ eng.traineddata
└─ poppler/
   └─ .../bin/pdftoppm.exe
```

The app checks these bundled folders first. If they are missing, it falls back to Tesseract/Poppler installed on the user's PC.
