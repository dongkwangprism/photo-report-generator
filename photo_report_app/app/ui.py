from __future__ import annotations

from pathlib import Path

import pandas as pd
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from .extractor import (
    ExtractionError,
    OcrUnavailableError,
    append_cleaned_debug,
    extract_pdf_to_dataframe,
    find_pdf,
    find_photo_files,
)
from .excel_generator import ExcelReportError, generate_report_xlsx
from .mapper import auto_map_columns, dataframe_to_rows
from .models import MappingResult, PhotoRow
from .report_generator import FontError, generate_report_pdf
from .validator import attach_photo_paths, validate_rows


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("사진대지 PDF 생성기")
        self.resize(1100, 760)

        self.folder_path: Path | None = None
        self.pdf_path: Path | None = None
        self.photo_files: dict[str, Path] = {}
        self.extracted_df: pd.DataFrame | None = None
        self.mapping: MappingResult | None = None
        self.rows: list[PhotoRow] = []

        self.folder_edit = QLineEdit()
        self.folder_edit.setReadOnly(True)
        self.pdf_edit = QLineEdit()
        self.pdf_edit.setReadOnly(True)
        self.client_edit = QLineEdit()
        self.item_edit = QLineEdit()

        self.extract_button = QPushButton("추출 실행")
        self.generate_button = QPushButton("사진대지 PDF 생성")
        self.generate_button.setEnabled(False)
        self.generate_excel_button = QPushButton("사진대지 엑셀 생성")
        self.generate_excel_button.setEnabled(False)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["순번", "수량", "주소", "사진 파일"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.itemChanged.connect(self.on_table_changed)

        self.messages = QTextEdit()
        self.messages.setReadOnly(True)
        self.messages.setMinimumHeight(120)

        self.setup_ui()
        self.connect_signals()

    def setup_ui(self) -> None:
        central = QWidget()
        root = QVBoxLayout(central)

        folder_row = QHBoxLayout()
        folder_button = QPushButton("작업 폴더 선택")
        folder_button.clicked.connect(self.select_folder)
        folder_row.addWidget(folder_button)
        folder_row.addWidget(self.folder_edit, 1)

        pdf_row = QHBoxLayout()
        pdf_button = QPushButton("PDF 선택")
        pdf_button.clicked.connect(self.select_pdf)
        pdf_row.addWidget(pdf_button)
        pdf_row.addWidget(self.pdf_edit, 1)

        form = QFormLayout()
        form.addRow("발주처", self.client_edit)
        form.addRow("물품명", self.item_edit)

        action_row = QHBoxLayout()
        action_row.addWidget(self.extract_button)
        action_row.addStretch(1)
        action_row.addWidget(self.generate_excel_button)
        action_row.addWidget(self.generate_button)

        root.addLayout(folder_row)
        root.addLayout(pdf_row)
        root.addLayout(form)
        root.addLayout(action_row)
        root.addWidget(self.table, 1)
        root.addWidget(QLabel("검증 메시지"))
        root.addWidget(self.messages)

        self.setCentralWidget(central)

    def connect_signals(self) -> None:
        self.extract_button.clicked.connect(self.extract)
        self.generate_button.clicked.connect(self.generate_pdf)
        self.generate_excel_button.clicked.connect(self.generate_excel)

    def select_folder(self) -> None:
        selected = QFileDialog.getExistingDirectory(self, "작업 폴더 선택")
        if not selected:
            return
        self.folder_path = Path(selected)
        self.folder_edit.setText(str(self.folder_path))
        self.photo_files = find_photo_files(self.folder_path)
        found_pdf = find_pdf(self.folder_path)
        if found_pdf:
            self.pdf_path = found_pdf
            self.pdf_edit.setText(str(found_pdf))
        self.show_message("info", f"사진 파일 {len(self.photo_files)}개를 찾았습니다.")

    def select_pdf(self) -> None:
        start_dir = str(self.folder_path) if self.folder_path else ""
        selected, _ = QFileDialog.getOpenFileName(self, "인수확인증 PDF 선택", start_dir, "PDF Files (*.pdf)")
        if not selected:
            return
        self.pdf_path = Path(selected)
        self.pdf_edit.setText(str(self.pdf_path))

    def extract(self) -> None:
        if not self.pdf_path:
            QMessageBox.warning(self, "PDF 필요", "인수확인증 PDF를 선택해 주세요.")
            return
        if not self.folder_path:
            self.folder_path = self.pdf_path.parent
            self.folder_edit.setText(str(self.folder_path))
        self.photo_files = find_photo_files(self.folder_path)

        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.extracted_df = extract_pdf_to_dataframe(self.pdf_path, self.folder_path)
            self.mapping = auto_map_columns(self.extracted_df)
            self.rows = dataframe_to_rows(self.extracted_df, self.mapping)
            attach_photo_paths(self.rows, self.photo_files)
            append_cleaned_debug(self.folder_path, self.rows)
            self.populate_table(self.rows)
            self.run_validation()
        except OcrUnavailableError as exc:
            QMessageBox.critical(self, "OCR 필요", str(exc))
        except (ExtractionError, ValueError) as exc:
            QMessageBox.critical(self, "추출 실패", str(exc))
        except Exception as exc:
            QMessageBox.critical(self, "오류", f"처리 중 오류가 발생했습니다: {exc}")
        finally:
            QApplication.restoreOverrideCursor()

    def populate_table(self, rows: list[PhotoRow]) -> None:
        self.table.blockSignals(True)
        self.table.setRowCount(len(rows))
        for row_idx, row in enumerate(rows):
            values = [row.serial, row.quantity or "1", row.address, "있음" if row.photo_path else "없음"]
            for col_idx, value in enumerate(values):
                item = QTableWidgetItem(value)
                if col_idx == 3:
                    item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                    if not row.photo_path:
                        item.setBackground(QColor("#ffd8d8"))
                self.table.setItem(row_idx, col_idx, item)
        self.table.blockSignals(False)

    def on_table_changed(self, item: QTableWidgetItem) -> None:
        row_idx = item.row()
        if row_idx < 0 or row_idx >= len(self.rows):
            return
        self.rows[row_idx].serial = self.table.item(row_idx, 0).text().strip() if self.table.item(row_idx, 0) else ""
        self.rows[row_idx].quantity = self.table.item(row_idx, 1).text().strip() if self.table.item(row_idx, 1) else "1"
        self.rows[row_idx].address = self.table.item(row_idx, 2).text().strip() if self.table.item(row_idx, 2) else ""
        attach_photo_paths(self.rows, self.photo_files)
        self.populate_table(self.rows)
        self.run_validation()

    def run_validation(self) -> None:
        result = validate_rows(self.rows, self.photo_files)
        lines: list[str] = []
        for message in result.messages:
            prefix = "오류" if message.level == "error" else "경고"
            lines.append(f"[{prefix}] {message.message}")
        if not lines:
            lines.append("검증 완료: 오류와 경고가 없습니다.")
        self.messages.setPlainText("\n".join(lines))
        self.generate_button.setEnabled(bool(self.rows) and not result.has_errors)
        self.generate_excel_button.setEnabled(bool(self.rows) and not result.has_errors)

    def generate_pdf(self) -> None:
        if not self.folder_path:
            QMessageBox.warning(self, "폴더 필요", "작업 폴더를 선택해 주세요.")
            return
        self.run_validation()
        output_path = self.folder_path / "사진대지.pdf"
        try:
            generate_report_pdf(self.rows, output_path, self.client_edit.text().strip(), self.item_edit.text().strip())
            QMessageBox.information(self, "완료", f"사진대지 PDF를 생성했습니다.\n{output_path}")
        except FontError as exc:
            QMessageBox.critical(self, "폰트 오류", str(exc))
        except Exception as exc:
            QMessageBox.critical(self, "생성 실패", f"PDF 생성 중 오류가 발생했습니다: {exc}")

    def generate_excel(self) -> None:
        if not self.folder_path:
            QMessageBox.warning(self, "폴더 필요", "작업 폴더를 선택해 주세요.")
            return
        self.run_validation()
        output_path = self.folder_path / "사진대지.xlsx"
        try:
            generate_report_xlsx(
                self.rows,
                output_path,
                self.client_edit.text().strip(),
                self.item_edit.text().strip(),
            )
            QMessageBox.information(self, "완료", f"사진대지 엑셀 파일을 생성했습니다.\n{output_path}")
        except ExcelReportError as exc:
            QMessageBox.critical(self, "엑셀 생성 실패", str(exc))
        except Exception as exc:
            QMessageBox.critical(self, "생성 실패", f"엑셀 생성 중 오류가 발생했습니다: {exc}")

    def show_message(self, level: str, message: str) -> None:
        prefix = {"info": "정보", "warning": "경고", "error": "오류"}.get(level, "정보")
        self.messages.setPlainText(f"[{prefix}] {message}")
