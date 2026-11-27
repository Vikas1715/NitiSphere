"""Text extraction for PDF, DOCX, TXT, CSV and XLSX with page/section preservation.

Never fabricates page numbers: `page` is None whenever the format has no reliable page concept.
"""
import csv
import io
from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class Segment:
    text: str
    page: Optional[int] = None
    section: str = ""


@dataclass
class ExtractionResult:
    segments: List[Segment] = field(default_factory=list)
    metadata: dict = field(default_factory=dict)
    page_count: Optional[int] = None
    used_ocr: bool = False
    status: str = "extracted"  # extracted | partial | failed
    message: str = ""
    method: str = ""

    @property
    def char_count(self) -> int:
        return sum(len(s.text) for s in self.segments)


MIN_PAGE_CHARS = 40


def ocr_available() -> bool:
    try:
        import pytesseract
        pytesseract.get_tesseract_version()
        return True
    except Exception:
        return False


def _ocr_page(page) -> str:
    import pytesseract
    from PIL import Image
    pix = page.get_pixmap(dpi=200)
    img = Image.open(io.BytesIO(pix.tobytes("png")))
    return pytesseract.image_to_string(img)


def extract_pdf(data: bytes) -> ExtractionResult:
    try:
        import pymupdf as fitz
    except ImportError:  # older PyMuPDF
        import fitz
    res = ExtractionResult(method="pymupdf")
    try:
        doc = fitz.open(stream=data, filetype="pdf")
    except Exception as e:
        return ExtractionResult(status="failed", message=f"Could not open PDF ({type(e).__name__}). It may be corrupt or password-protected.")
    if doc.needs_pass:
        return ExtractionResult(status="failed", message="The PDF is password-protected and cannot be read.")
    res.page_count = doc.page_count
    md = doc.metadata or {}
    res.metadata = {k: v for k, v in {"title": md.get("title"), "author": md.get("author"),
                                      "created": md.get("creationDate")}.items() if v}
    ocr_ok = ocr_available()
    empty_pages, ocr_pages = [], 0
    for i, page in enumerate(doc, start=1):
        text = (page.get_text("text") or "").strip()
        if len(text) < MIN_PAGE_CHARS:
            if ocr_ok:
                try:
                    text = _ocr_page(page).strip()
                    if text:
                        ocr_pages += 1
                except Exception:
                    text = ""
            if len(text) < MIN_PAGE_CHARS and not text:
                empty_pages.append(i)
                continue
        res.segments.append(Segment(text=text, page=i))
    res.used_ocr = ocr_pages > 0
    if ocr_pages:
        res.method = "pymupdf+tesseract-ocr"
    if not res.segments:
        res.status = "failed"
        res.message = ("No text could be extracted. This looks like a scanned/image-based PDF and OCR "
                       + ("found no readable text." if ocr_ok else "is not available on this server (install Tesseract to enable it)."))
    elif empty_pages:
        res.status = "partial"
        shown = ", ".join(map(str, empty_pages[:15])) + ("..." if len(empty_pages) > 15 else "")
        res.message = (f"Text was extracted, but {len(empty_pages)} page(s) had no readable text (pages {shown})"
                       + ("" if ocr_ok else "; OCR is not available for scanned pages."))
    elif ocr_pages:
        res.message = f"OCR was used for {ocr_pages} page(s); OCR text may contain recognition errors."
    return res


def extract_docx(data: bytes) -> ExtractionResult:
    import docx
    res = ExtractionResult(method="python-docx")
    try:
        d = docx.Document(io.BytesIO(data))
    except Exception as e:
        return ExtractionResult(status="failed", message=f"Could not open DOCX ({type(e).__name__}).")
    cp = d.core_properties
    res.metadata = {k: v for k, v in {"title": cp.title, "author": cp.author,
                                      "created": cp.created.isoformat() if cp.created else None}.items() if v}
    section, buf = "", []

    def flush():
        nonlocal buf
        if buf:
            res.segments.append(Segment(text="\n".join(buf), page=None, section=section))
            buf = []

    from docx.table import Table
    from docx.text.paragraph import Paragraph
    for el in d.element.body.iterchildren():
        tag = el.tag.rsplit("}", 1)[-1]
        if tag == "p":
            p = Paragraph(el, d)
            t = p.text.strip()
            if not t:
                continue
            if p.style is not None and p.style.name.lower().startswith(("heading", "title")):
                flush()
                section = t[:300]
            buf.append(t)
        elif tag == "tbl":
            tbl = Table(el, d)
            for row in tbl.rows:
                cells = [c.text.strip().replace("\n", " ") for c in row.cells]
                if any(cells):
                    buf.append(" | ".join(cells))
    flush()
    if not res.segments:
        res.status, res.message = "failed", "The DOCX file contains no extractable text."
    else:
        res.message = "Page numbers are not available for DOCX files; section headings are used as references."
    return res


def _decode(data: bytes) -> str:
    for enc in ("utf-8-sig", "utf-16", "cp1252", "latin-1"):
        try:
            return data.decode(enc)
        except Exception:
            continue
    return data.decode("utf-8", errors="replace")


def extract_txt(data: bytes) -> ExtractionResult:
    text = _decode(data).strip()
    if not text:
        return ExtractionResult(status="failed", message="The text file is empty.")
    return ExtractionResult(segments=[Segment(text=text)], method="text",
                            message="Page numbers are not available for plain-text files.")


ROWS_PER_SEGMENT = 40
MAX_ROWS = 5000


def _rows_to_segments(rows, section_prefix: str) -> List[Segment]:
    segs, header, block, start = [], None, [], 1
    for idx, row in enumerate(rows, start=1):
        if idx > MAX_ROWS:
            break
        cells = [("" if c is None else str(c)).strip() for c in row]
        if not any(cells):
            continue
        if header is None:
            header = cells
            continue
        block.append(" | ".join(f"{h}: {c}" if h else c for h, c in zip(header, cells) if c))
        if len(block) >= ROWS_PER_SEGMENT:
            segs.append(Segment(text="\n".join(block), section=f"{section_prefix} rows {start}-{idx - 1}"))
            block, start = [], idx
    if block:
        segs.append(Segment(text="\n".join(block), section=f"{section_prefix} rows {start}-{start + len(block)}"))
    if header:
        segs.insert(0, Segment(text="Columns: " + ", ".join(h for h in header if h), section=f"{section_prefix} header"))
    return segs


def extract_csv(data: bytes) -> ExtractionResult:
    text = _decode(data)
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|")
        reader = csv.reader(io.StringIO(text), dialect)
    except Exception:
        reader = csv.reader(io.StringIO(text))
    segs = _rows_to_segments(reader, "CSV")
    if not segs:
        return ExtractionResult(status="failed", message="The CSV file has no readable rows.")
    return ExtractionResult(segments=segs, method="csv",
                            message=f"Row ranges are used as references (first {MAX_ROWS} rows read).")


def extract_xlsx(data: bytes) -> ExtractionResult:
    import openpyxl
    try:
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as e:
        return ExtractionResult(status="failed", message=f"Could not open XLSX ({type(e).__name__}).")
    segs: List[Segment] = []
    for ws in wb.worksheets:
        segs.extend(_rows_to_segments(ws.iter_rows(values_only=True), f"Sheet '{ws.title}'"))
    if not segs:
        return ExtractionResult(status="failed", message="The workbook has no readable cell data.")
    return ExtractionResult(segments=segs, method="openpyxl", metadata={"sheets": wb.sheetnames},
                            message="Sheet names and row ranges are used as references.")


EXTRACTORS = {".pdf": extract_pdf, ".docx": extract_docx, ".txt": extract_txt, ".csv": extract_csv, ".xlsx": extract_xlsx}


def extract(filename: str, data: bytes) -> ExtractionResult:
    import os
    ext = os.path.splitext(filename.lower())[1]
    fn = EXTRACTORS.get(ext)
    if not fn:
        return ExtractionResult(status="failed", message=f"Unsupported file type '{ext}'.")
    try:
        return fn(data)
    except Exception as e:  # never silently ignore a document
        return ExtractionResult(status="failed", message=f"Extraction failed unexpectedly ({type(e).__name__}).")
