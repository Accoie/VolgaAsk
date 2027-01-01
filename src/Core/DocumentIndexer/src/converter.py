from math import isfinite
from pathlib import Path

from docling.backend.pypdfium2_backend import PyPdfiumDocumentBackend
from docling.datamodel.accelerator_options import AcceleratorDevice, AcceleratorOptions
from docling.datamodel.base_models import FailureCategory, InputFormat
from docling.datamodel.pipeline_options import PdfPipelineOptions, TesseractOcrOptions
from docling.document_converter import DocumentConverter, PdfFormatOption
from docling.exceptions import ConversionError
from docling_core.types.doc.document import DoclingDocument
from volgaask_logging import get_logger

PDF_CONVERSION_TIMEOUT_SECONDS = 1_800

logger = get_logger(__name__)


class PdfConverter:
    """Конвертирует PDF документы в DoclingDocument."""

    SUPPORTED_EXTENSIONS = frozenset([".pdf"])


    def __init__(self) -> None:
        """Инициализирует конвертер с настройками конвейера для PDF."""
        pipeline_options = PdfPipelineOptions(accelerator_options=AcceleratorOptions(device=AcceleratorDevice.CPU))
        pipeline_options.do_ocr = True
        pipeline_options.ocr_options = TesseractOcrOptions(lang=["rus", "eng"])
        pipeline_options.document_timeout = PDF_CONVERSION_TIMEOUT_SECONDS
        pipeline_options.do_table_structure = False
        pipeline_options.generate_page_images = False
        pipeline_options.generate_picture_images = False
        pipeline_options.force_backend_text = False
        self.ocr_applied = False

        self.converter = DocumentConverter(
            format_options={
                InputFormat.PDF: PdfFormatOption(
                    pipeline_options=pipeline_options,
                    backend=PyPdfiumDocumentBackend,
                )
            }
        )


    def convert(self, file_path: Path) -> DoclingDocument:
        """Конвертирует PDF-файл в формат DoclingDocument."""
        if file_path.suffix.casefold() not in self.SUPPORTED_EXTENSIONS:
            raise ValueError(
                f"Unsupported file format: '{file_path.name}'. Allowed extensions: {list(self.SUPPORTED_EXTENSIONS)}"
            )

        logger.info("Converting %s", file_path.name)
        self.ocr_applied = False
        result = self.converter.convert(file_path)
        for error in result.errors:
            if error.category == FailureCategory.TIMEOUT:
                raise ConversionError(error.error_message)
        # Docling оставляет оценку OCR неопределённой, если распознанный текст не использован.
        self.ocr_applied = any(isfinite(page.ocr_score) for page in result.confidence.pages.values())
        return result.document
