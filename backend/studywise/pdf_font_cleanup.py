"""Repairs for verified broken ToUnicode maps in the supplied design deck (R9).

Match both the font name and SHA-256 of its complete original map. A real space,
parenthesis or capital letter must never be guessed from already extracted text.
Only the in-memory reader changes; the student's PDF is never rewritten.
"""

import hashlib
import re

from pypdf.generic import DecodedStreamObject, NameObject

# Code points are PDF character codes, not Unicode characters. Sources and manual
# verification: docs/p3/notes-text-cleanup-verification.md. No deck is required by tests.
KNOWN_MAPS = {
    ("Carlito-Regular", "c21ca1460200735b2b2d16117f30305efd43f77193056dae460b80d8558e5618"):
        {0x40: "ti", 0x64: "fi", 0x66: "tt", 0x69: "ff", 0x6A: "ft", 0x73: "fl", 0x80: "tf"},
    ("Carlito-Bold", "734ff7a608e13361dc450892c0dc20aa89b863ac5d251443d5fa347234e62098"):
        {0x46: "ti", 0x4B: "tt", 0x4D: "fl", 0x62: "ff", 0x63: "ft", 0x65: "fi"},
    ("Carlito-Italic", "eabbf4ccb746660cfaca57c4ddd249e1d640aee580d0709616120042aa630391"):
        {0x2B: "ti", 0x48: "fi", 0x5C: "ft", 0x67: "tt", 0x68: "ffi"},
    ("Carlito-BoldItalic", "4df6146488ca9fd792a3f76741e0732603e602a6422cb6aa052f7f1941b63065"):
        {0x29: "fi", 0x3A: "ti"},
    ("Caladea-Italic", "9b7f2ebbfb79c4a2a0cabcb9bc1dfefebbd03ae07a4c96f2c084a3ef846a5793"):
        {0x40: "fl"},
}
_RANGE = re.compile(rb"<([0-9a-fA-F]+)>\s*<([0-9a-fA-F]+)>\s*<([0-9a-fA-F]+)>")


def _repair_cmap(data: bytes, corrections: dict) -> bytes:
    """Expand the verified single-byte bfrange format and repair its ligature entries."""
    mappings = {}
    for block in re.findall(rb"\d+ beginbfrange(.*?)endbfrange", data, re.S):
        for lo, hi, value in _RANGE.findall(block):
            start, end, first = int(lo, 16), int(hi, 16), int(value, 16)
            for code in range(start, end + 1):
                mappings[code] = f"{first + code - start:04x}".encode("ascii")
    for code, text in corrections.items():
        mappings[code] = text.encode("utf-16-be").hex().encode("ascii")
    lines = [b"/CIDInit /ProcSet findresource begin", b"12 dict begin", b"begincmap",
             b"/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def",
             b"/CMapName /StudyWise-Repaired def", b"/CMapType 2 def",
             b"1 begincodespacerange", b"<00><ff>", b"endcodespacerange"]
    entries = [f"<{code:02x}>".encode("ascii") + b"<" + value + b">"
               for code, value in sorted(mappings.items())]
    for offset in range(0, len(entries), 100):
        chunk = entries[offset:offset + 100]
        lines.extend([f"{len(chunk)} beginbfchar".encode("ascii"), *chunk, b"endbfchar"])
    lines.extend([b"endcmap", b"CMapName currentdict /CMap defineresource pop", b"end", b"end"])
    return b"\n".join(lines)


def repair_pdf_font_maps(reader) -> None:
    """Repair only exact known font maps before pypdf extracts and interprets whitespace."""
    for page in reader.pages:
        resources = page.get("/Resources")
        if resources is None:
            continue
        fonts = resources.get_object().get("/Font", {})
        if hasattr(fonts, "get_object"):
            fonts = fonts.get_object()
        for reference in fonts.values():
            font = reference.get_object()
            if "/ToUnicode" not in font:
                continue
            data = font["/ToUnicode"].get_data()
            name = str(font.get("/BaseFont", "")).lstrip("/").split("+")[-1]
            corrections = KNOWN_MAPS.get((name, hashlib.sha256(data).hexdigest()))
            if corrections is None:
                continue
            repaired = DecodedStreamObject()
            repaired.set_data(_repair_cmap(data, corrections))
            font[NameObject("/ToUnicode")] = repaired
