from collections.abc import Iterator
from pathlib import Path
from zipfile import ZipFile

from docx import Document as WordDocument
from docx.table import Table
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader

from app.core.config import Settings
from app.core.errors import AppError


def parse_error(message: str) -> AppError:
    return AppError(422, "parse_error", message)


def pdf_parts(path: Path, settings: Settings):
    with path.open("rb") as source:
        if b"%PDF-" not in source.read(1024):
            raise parse_error("文件内容与 PDF 格式不符")
        source.seek(0)
        pdf = PdfReader(source)
        if pdf.is_encrypted:
            raise parse_error("PDF 已加密，请解密后重新上传")
        if len(pdf.pages) > settings.max_pdf_pages:
            raise parse_error(f"PDF 页数超过 {settings.max_pdf_pages} 页")
        for number, page in enumerate(pdf.pages, 1):
            yield number, page.extract_text() or ""


def docx_parts(path: Path):
    with ZipFile(path) as archive:
        entries = archive.infolist()
        names = {entry.filename for entry in entries}
        if (
            len(entries) > 2000
            or len(entries) != len(names)
            or sum(entry.file_size for entry in entries) > 48 * 1024 * 1024
            or any(entry.flag_bits & 1 for entry in entries)
            or not {"[Content_Types].xml", "word/document.xml"} <= names
            or "word/vbaProject.bin" in names
        ):
            raise parse_error("DOCX 文件无效、解压后过大或包含宏")
    document = WordDocument(path)
    for element in document.iter_inner_content():
        if isinstance(element, Table):
            for row in element.rows:
                yield None, " | ".join(cell.text for cell in row.cells)
        else:
            yield None, element.text


def text_parts(path: Path):
    raw = path.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = raw.decode("utf-16")
    else:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("gb18030")
    if any(ord(char) < 32 and char not in "\t\n\r\f" for char in text):
        raise parse_error("TXT / Markdown 文件包含二进制数据")
    yield None, text


def extract(path: Path, extension: str, settings: Settings) -> list[tuple[int | None, str]]:
    parts: Iterator[tuple[int | None, str]]
    if extension == "pdf":
        parts = pdf_parts(path, settings)
    elif extension == "docx":
        parts = docx_parts(path)
    else:
        parts = text_parts(path)
    grouped = []
    total = 0
    try:
        for page, text in parts:
            text = text.replace("\x00", "").replace("\r\n", "\n").strip()
            if not text:
                continue
            total += len(text) + 2
            if total > settings.max_extracted_chars:
                raise parse_error("可提取文本过长，请拆分文件后上传")
            grouped.append((page, text))
    except AppError:
        raise
    except Exception as exc:
        raise parse_error("无法读取文件，请检查文件格式和编码，或重新导出") from exc
    if not grouped:
        if extension == "pdf":
            raise parse_error("PDF 无法提取文本，可能是扫描版。请先使用 OCR 生成可搜索文本")
        raise parse_error("文件中没有可提取的文本")
    if extension == "docx":
        return [(None, "\n\n".join(text for _, text in grouped))]
    return grouped


def split(parts: list[tuple[int | None, str]], settings: Settings) -> list[tuple[int | None, str]]:
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=settings.rag_chunk_size, chunk_overlap=settings.rag_chunk_overlap,
        separators=["\n\n", "\n", "。", "！", "？", ". ", "；", "，", " ", ""],
    )
    chunks = [
        (page, chunk) for page, text in parts for chunk in splitter.split_text(text)
    ]
    if len(chunks) > settings.max_document_chunks:
        raise parse_error("文件切片数量超过上限，请拆分文件后上传")
    return chunks
