"""R9 font-level regressions, using synthetic PDFs rather than instructor material."""

import hashlib
from io import BytesIO

import pytest
from pypdf import PdfReader, PdfWriter
from pypdf.generic import DictionaryObject, NameObject, DecodedStreamObject

from studywise import pdf_font_cleanup


def reader_with_map(font_name, mappings, codes):
    writer = PdfWriter()
    page = writer.add_blank_page(width=400, height=400)
    cmap = DecodedStreamObject()
    # Use bfrange, the format of the supplied deck's original maps.
    entries = [f"<{code:02x}><{code:02x}><{text.encode('utf-16-be').hex()}>"
               for code, text in mappings.items()]
    data = ("begincmap\n1 begincodespacerange\n<00><ff>\nendcodespacerange\n"
            + f"{len(entries)} beginbfrange\n" + "\n".join(entries)
            + "\nendbfrange\nendcmap").encode("ascii")
    cmap.set_data(data)
    font = DictionaryObject({NameObject('/Type'): NameObject('/Font'),
                             NameObject('/Subtype'): NameObject('/Type1'),
                             NameObject('/BaseFont'): NameObject('/TESTAA+' + font_name),
                             NameObject('/ToUnicode'): cmap})
    page[NameObject('/Resources')] = DictionaryObject({NameObject('/Font'): DictionaryObject({
        NameObject('/F1'): font})})
    contents = DecodedStreamObject()
    contents.set_data(b'BT /F1 12 Tf 30 300 Td <' + bytes(codes).hex().encode('ascii') + b'> Tj ET')
    page[NameObject('/Contents')] = contents
    out = BytesIO()
    writer.write(out)
    return PdfReader(out), data


@pytest.mark.parametrize(('name', 'code', 'broken', 'expected'), [
    # Real source: High-Level Design deck, body/bold/italic/bold-italic font variants.
    ('Carlito-Regular', 0x40, ' ', 'ti'),  # Prepara on, p. 1
    ('Carlito-Regular', 0x64, 'D', 'fi'),  # Dlter, p. 17
    ('Carlito-Regular', 0x66, 'F', 'tt'),  # wriFen, p. 4
    ('Carlito-Regular', 0x69, 'I', 'ff'),  # diIerent, p. 12
    ('Carlito-Regular', 0x6A, 'J', 'ft'),  # soJware, p. 4
    ('Carlito-Regular', 0x73, 'S', 'fl'),  # Sow, p. 17
    ('Carlito-Regular', 0x80, chr(96), 'tf'),  # platform, p. 21
    ('Carlito-Bold', 0x46, '&', 'ti'),  # informa&on, p. 1
    ('Carlito-Bold', 0x4B, '+', 'tt'),  # a+ributes, p. 1
    ('Carlito-Bold', 0x4D, '-', 'fl'),  # con-icts, p. 1
    ('Carlito-Bold', 0x62, 'B', 'ff'),  # aBected, p. 6
    ('Carlito-Bold', 0x63, 'C', 'ft'),  # oCen, p. 6
    ('Carlito-Bold', 0x65, 'E', 'fi'),  # defect-Exing, p. 10
    ('Carlito-Italic', 0x2B, '\x0b', 'ti'),  # Wri\x0bng, p. 8
    ('Carlito-Italic', 0x48, '(', 'fi'),  # con(gura\x0bon, p. 8
    ('Carlito-Italic', 0x5C, '<', 'ft'),  # So<ware, p. 10
    ('Carlito-Italic', 0x67, 'G', 'tt'),  # CommiGee, p. 20
    ('Carlito-Italic', 0x68, 'H', 'ffi'),  # OHcer, p. 20
    ('Carlito-BoldItalic', 0x29, '\t', 'fi'),  # \tve, p. 8
    ('Carlito-BoldItalic', 0x3A, '\x1a', 'ti'),  # U\x1als, p. 9
    ('Caladea-Italic', 0x40, ' ', 'fl'),  #  ights, p. 20
])
def test_verified_ligature_code_repairs_before_extraction(monkeypatch, name, code, broken, expected):
    reader, data = reader_with_map(name, {code: broken}, [code])
    assert reader.pages[0].extract_text() == broken
    # Synthetic map has its own digest, with the production correction table for this font.
    corrections = next(value for (font, digest), value in pdf_font_cleanup.KNOWN_MAPS.items() if font == name)
    monkeypatch.setattr(pdf_font_cleanup, 'KNOWN_MAPS', {(name, hashlib.sha256(data).hexdigest()): corrections})
    pdf_font_cleanup.repair_pdf_font_maps(reader)
    assert reader.pages[0].extract_text() == expected
    pdf_font_cleanup.repair_pdf_font_maps(reader)
    assert reader.pages[0].extract_text() == expected  # shared maps/repeated calls remain stable


def test_same_font_with_unknown_map_is_unchanged():
    reader, data = reader_with_map('Carlito-Regular', {0x40: ' ', 0x64: 'D'}, [0x64, 0x40, 0x64])
    pdf_font_cleanup.repair_pdf_font_maps(reader)
    assert reader.pages[0].extract_text() == 'D D'
    assert reader.pages[0]['/Resources']['/Font']['/F1']['/ToUnicode'].get_data() == data


def test_digest_match_with_different_font_is_unchanged(monkeypatch):
    reader, data = reader_with_map('OtherFont', {0x64: 'D'}, [0x64])
    monkeypatch.setattr(pdf_font_cleanup, 'KNOWN_MAPS', {
        ('Carlito-Regular', hashlib.sha256(data).hexdigest()): {0x64: 'fi'}})
    pdf_font_cleanup.repair_pdf_font_maps(reader)
    assert reader.pages[0].extract_text() == 'D'


def test_real_letters_and_punctuation_survive_a_matched_repair(monkeypatch):
    # From the supplied map: 0x24 is a real space, 0x5a a real D, 0x81 a real J.
    reader, data = reader_with_map('Carlito-Regular',
                                   {0x24: ' ', 0x5A: 'D', 0x81: 'J', 0x64: 'D'},
                                   [0x5A, 0x24, 0x81, 0x24, 0x64])
    monkeypatch.setattr(pdf_font_cleanup, 'KNOWN_MAPS', {
        ('Carlito-Regular', hashlib.sha256(data).hexdigest()): {0x64: 'fi'}})
    pdf_font_cleanup.repair_pdf_font_maps(reader)
    assert reader.pages[0].extract_text() == 'D J fi'


def test_blank_page_without_font_resources_is_unchanged():
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    data = BytesIO()
    writer.write(data)
    reader = PdfReader(data)
    pdf_font_cleanup.repair_pdf_font_maps(reader)
    assert reader.pages[0].extract_text() == ''


def test_indirect_font_resources_are_supported():
    writer = PdfWriter()
    page = writer.add_blank_page(width=100, height=100)
    fonts = writer._add_object(DictionaryObject())
    resources = writer._add_object(DictionaryObject({NameObject('/Font'): fonts}))
    page[NameObject('/Resources')] = resources
    data = BytesIO()
    writer.write(data)
    reader = PdfReader(data)
    pdf_font_cleanup.repair_pdf_font_maps(reader)
    assert reader.pages[0].extract_text() == ''
