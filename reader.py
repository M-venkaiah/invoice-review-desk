"""Gets text out of an uploaded PDF or image.

PDFs that have a real text layer are read directly (fast, exact).
Scans and photos go through Tesseract OCR (slower, can misread digits).
"""
import io

MAX_BYTES = 10 * 1024 * 1024   # 10 MB
MAX_PAGES = 10


class ReaderError(Exception):
    """Raised with a message that is safe to show to the clerk."""


def _page_lines(page, row_tolerance=3.0, wide_gap=15.0):
    """Rebuild visual rows from word positions.

    PDF tables often store every cell separately, so plain get_text() puts a
    table row on 4 different lines. Grouping words by their vertical position
    puts the row back together. A big horizontal gap becomes 3 spaces so the
    extractor can tell columns apart.
    """
    words = page.get_text("words")
    if not words:
        return []
    words.sort(key=lambda w: ((w[1] + w[3]) / 2, w[0]))
    rows, current, current_y = [], [], None
    for w in words:
        y = (w[1] + w[3]) / 2
        if current_y is None or abs(y - current_y) <= row_tolerance:
            current.append(w)
            current_y = y if current_y is None else sum((c[1] + c[3]) / 2 for c in current) / len(current)
        else:
            rows.append(current)
            current, current_y = [w], y
    if current:
        rows.append(current)
    lines = []
    for row in rows:
        row.sort(key=lambda w: w[0])
        text = row[0][4]
        for prev, w in zip(row, row[1:]):
            text += ("   " if w[0] - prev[2] > wide_gap else " ") + w[4]
        lines.append(text)
    return lines


def _ocr(pil_image):
    try:
        import pytesseract
        from PIL import ImageOps
        img = ImageOps.grayscale(pil_image)
        if min(img.size) < 1200:              # small images OCR badly
            img = img.resize((img.width * 2, img.height * 2))
        img = ImageOps.autocontrast(img)
        return pytesseract.image_to_string(img, config="--psm 6")
    except Exception as exc:
        name = type(exc).__name__
        if name == "TesseractNotFoundError":
            raise ReaderError("Tesseract OCR is not installed on this server, so scans and photos cannot be read.")
        raise ReaderError(f"OCR failed: {exc}")


def read_document(file_bytes, filename):
    """Return (text, source_description)."""
    if len(file_bytes) > MAX_BYTES:
        raise ReaderError("File is larger than 10 MB.")
    ext = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""

    if ext == "pdf":
        try:
            import pymupdf as fitz
        except ImportError:
            import fitz
        try:
            doc = fitz.open(stream=file_bytes, filetype="pdf")
        except Exception:
            raise ReaderError("This PDF could not be opened. It may be damaged or password protected.")
        if doc.needs_pass:
            raise ReaderError("This PDF is password protected.")
        parts, used_ocr = [], False
        for i, page in enumerate(doc):
            if i >= MAX_PAGES:
                parts.append("[Only the first 10 pages were read]")
                break
            lines = _page_lines(page)
            if len("".join(lines).strip()) >= 20:
                parts.append("\n".join(lines))
            else:  # no text layer on this page: it is a scan
                from PIL import Image
                pix = page.get_pixmap(matrix=fitz.Matrix(2.5, 2.5))
                parts.append(_ocr(Image.open(io.BytesIO(pix.tobytes("png")))))
                used_ocr = True
        return "\n".join(parts), ("PDF scan read with OCR" if used_ocr else "PDF text layer")

    if ext in ("png", "jpg", "jpeg"):
        try:
            from PIL import Image
            img = Image.open(io.BytesIO(file_bytes))
            img.load()
        except Exception:
            raise ReaderError("This image could not be opened.")
        return _ocr(img), "Image read with OCR"

    raise ReaderError("Only PDF, PNG and JPG files are supported.")


def render_preview(file_bytes, filename):
    """PNG bytes of the first page, so the clerk can compare against the fields."""
    try:
        ext = filename.lower().rsplit(".", 1)[-1]
        if ext == "pdf":
            try:
                import pymupdf as fitz
            except ImportError:
                import fitz
            doc = fitz.open(stream=file_bytes, filetype="pdf")
            return doc[0].get_pixmap(matrix=fitz.Matrix(1.6, 1.6)).tobytes("png")
        return file_bytes
    except Exception:
        return None
