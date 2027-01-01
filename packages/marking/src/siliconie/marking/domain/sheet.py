"""An Excel workbook of one sheet, written with nothing but the standard library. Every text is written as text, so a
name that looks like a formula stays a name."""
from __future__ import annotations

import io
import re
import zipfile
from decimal import Decimal
from typing import Any
from xml.sax.saxutils import escape

MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG = "http://schemas.openxmlformats.org/package/2006"
HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml"
NOT_XML = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")


def _column(i: int) -> str:
    out = ""
    while i >= 0:
        out, i = chr(65 + i % 26) + out, i // 26 - 1
    return out


def _cell(ref: str, value: Any, style: int) -> str:
    if value is None or value == "":
        return ""
    if isinstance(value, (int, Decimal)) and not isinstance(value, bool):
        return f'<c r="{ref}" s="{style}"><v>{value}</v></c>'
    text = escape(NOT_XML.sub("", str(value)))
    return f'<c r="{ref}" s="{style}" t="inlineStr"><is><t xml:space="preserve">{text}</t></is></c>'


def workbook(title: str, rows: list[list[Any]]) -> bytes:
    """The workbook's bytes. The first row is the headings, in bold."""
    name = escape(re.sub(r"[\[\]:*?/\\']", " ", NOT_XML.sub("", title)).strip()[:31] or "Results", {'"': "&quot;"})
    lines = "".join(f'<row r="{n}">' + "".join(_cell(f"{_column(i)}{n}", v, 1 if n == 1 else 0)
                                               for i, v in enumerate(row)) + "</row>"
                    for n, row in enumerate(rows, 1))
    parts = {
        "[Content_Types].xml": f'<Types xmlns="{PKG}/content-types"><Default Extension="rels" ContentType='
        '"application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType='
        f'"application/xml"/><Override PartName="/xl/workbook.xml" ContentType="{TYPE}.sheet.main+xml"/><Override '
        f'PartName="/xl/worksheets/sheet1.xml" ContentType="{TYPE}.worksheet+xml"/><Override PartName="/xl/styles.xml" '
        f'ContentType="{TYPE}.styles+xml"/></Types>',
        "_rels/.rels": f'<Relationships xmlns="{PKG}/relationships"><Relationship Id="rId1" '
        f'Type="{REL}/officeDocument" Target="xl/workbook.xml"/></Relationships>',
        "xl/workbook.xml": f'<workbook xmlns="{MAIN}" xmlns:r="{REL}"><sheets><sheet name="{name}" sheetId="1" '
        'r:id="rId1"/></sheets></workbook>',
        "xl/_rels/workbook.xml.rels": f'<Relationships xmlns="{PKG}/relationships"><Relationship Id="rId1" '
        f'Type="{REL}/worksheet" Target="worksheets/sheet1.xml"/><Relationship Id="rId2" Type="{REL}/styles" '
        'Target="styles.xml"/></Relationships>',
        "xl/styles.xml": f'<styleSheet xmlns="{MAIN}"><fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>'
        '<font><b/><sz val="11"/><name val="Calibri"/></font></fonts><fills count="2"><fill><patternFill '
        'patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills><borders count="1">'
        '<border><left/><right/><top/><bottom/><diagonal/></border></borders><cellStyleXfs count="1"><xf numFmtId="0" '
        'fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" '
        'borderId="0" xfId="0"/><xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/></cellXfs>'
        '</styleSheet>',
        "xl/worksheets/sheet1.xml": f'<worksheet xmlns="{MAIN}"><sheetViews><sheetView workbookViewId="0"><pane '
        'ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><sheetFormatPr '
        f'defaultRowHeight="15"/><cols><col min="1" max="3" width="22" customWidth="1"/></cols><sheetData>{lines}'
        '</sheetData></worksheet>',
    }
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for path, body in parts.items():
            z.writestr(path, HEAD + body)
    return out.getvalue()


def word_text(data: bytes, most: int = 20 * 1024 * 1024) -> str:
    """The text of a Word document (.docx), a paragraph on each line; empty when it is none."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            part = z.getinfo("word/document.xml")
            if part.file_size > most:
                return ""
            xml = z.read(part).decode("utf-8", "replace")
    except (KeyError, ValueError, zipfile.BadZipFile, NotImplementedError, RuntimeError, OSError):
        return ""
    # read by its marks alone: no XML parser sees the file, so nothing in it can name another file or swell up
    from html import unescape

    lines = []
    for p in re.split(r"</w:p>", xml):
        text = "".join("\t" if m.startswith("<") else m for m in re.findall(
            r"<w:tab/>|(?<=>)[^<>]+(?=</w:t>)", p))
        if text.strip():
            lines.append(unescape(text).strip())
    return "\n".join(lines)


# Reading: by their marks alone, as word_text does. Only the cells' last values count, as text.

def _parts(data: bytes, wanted: str, most: int) -> dict[str, str]:
    """The named parts of a zipped document; empty when it is none or unpacks to too much."""
    out = {}
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for part in z.infolist():
                if re.fullmatch(wanted, part.filename):
                    most -= part.file_size
                    if most < 0 or len(out) > 40:
                        return {}
                    out[part.filename] = z.read(part).decode("utf-8", "replace")
    except (KeyError, ValueError, zipfile.BadZipFile, NotImplementedError, RuntimeError, OSError):
        return {}
    return out


def _inside(xml: str, tag: str) -> str:
    """The texts of every <tag>, joined."""
    from html import unescape

    out = []
    for piece in xml.split(f"</{tag}>")[:-1]:
        at = piece.rfind(f"<{tag}")
        if at >= 0 and piece[at + len(tag) + 1:at + len(tag) + 2] in (">", " "):
            out.append(unescape(piece[piece.find(">", at) + 1:]))
    return "".join(out)


def _index(ref: str) -> int:
    n = 0
    for c in ref:
        if not "A" <= c <= "Z":
            break
        n = n * 26 + ord(c) - 64
    return n - 1


def _plain(value: str) -> str:
    """A number as it was typed: 3, not 3.0; a long one in full."""
    try:
        d = Decimal(value)
    except ArithmeticError:
        return value
    return format(d.normalize(), "f") if d.is_finite() and abs(d.adjusted()) < 30 else value


def tables(data: bytes, most: int = 20 * 1024 * 1024) -> list[list[list[str]]]:
    """An Excel workbook's sheets, each as rows of cells; empty when it is none."""
    parts = _parts(data, r"xl/(sharedStrings|worksheets/sheet\d+)\.xml", most)
    shared = [_inside(x[x.rfind("<si"):], "t") for x in parts.pop("xl/sharedStrings.xml", "").split("</si>")[:-1]]
    out = []
    for name in sorted(parts, key=lambda n: (len(n), n)):
        rows = []
        for piece in parts[name].split("</row>")[:-1][:5000]:
            cells: list[str] = []
            for c in piece[piece.rfind("<row"):].split("</c>")[:-1]:
                c = c[c.rfind("<c "):]
                head = c[:c.find(">")]
                ref, kind = re.search(r'\br="([A-Z]{1,3})\d', head), re.search(r'\bt="(\w+)"', head)
                at = _index(ref.group(1)) if ref else len(cells)
                if at > 200:
                    continue
                value = _inside(c + "</c>", "v")
                how = kind.group(1) if kind else "n"
                if how == "s":
                    value = shared[int(value)] if value.isdigit() and int(value) < len(shared) else ""
                elif how == "inlineStr":
                    value = _inside(c, "t")
                elif how == "n":
                    value = _plain(value)
                cells += [""] * (at + 1 - len(cells))
                cells[at] = value
            rows.append(cells)
        out.append(rows)
    return out


def word_tables(data: bytes, most: int = 20 * 1024 * 1024) -> list[list[list[str]]]:
    """A Word document's tables, a paragraph of a cell on each line."""
    xml = _parts(data, r"word/document\.xml", most).get("word/document.xml", "")
    out = []
    for piece in xml.split("</w:tbl>")[:-1]:
        rows = []
        for row in piece[piece.rfind("<w:tbl>"):].split("</w:tr>")[:-1]:
            rows.append(["\n".join(t for p in cell[max(cell.rfind("<w:tc>"), cell.rfind("<w:tc ")):].split("</w:p>")
                                   if (t := _inside(p, "w:t").strip())) for cell in row.split("</w:tc>")[:-1]])
        out.append(rows)
    return out
