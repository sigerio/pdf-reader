"""Regenerate the small PDF fixtures with pypdf (test tooling only)."""
from pathlib import Path
from pypdf import PdfWriter
from pypdf.generic import DictionaryObject, NameObject, DecodedStreamObject

root = Path(__file__).parent / "fixtures"
root.mkdir(exist_ok=True)
writer = PdfWriter()
font = writer._add_object(DictionaryObject({
    NameObject("/Type"): NameObject("/Font"),
    NameObject("/Subtype"): NameObject("/Type1"),
    NameObject("/BaseFont"): NameObject("/Helvetica"),
}))
for title, text in [
    ("Getting started", "PDF Reader - search needle here."),
    ("Reading tools", "Another needle on page two."),
    ("Appendix", "Last needle on page three."),
]:
    page = writer.add_blank_page(width=595, height=842)
    page[NameObject("/Resources")] = DictionaryObject({
        NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})})
    content = DecodedStreamObject()
    content.set_data((
        f"BT /F1 28 Tf 55 760 Td ({title}) Tj ET\n"
        f"BT /F1 16 Tf 55 700 Td ({text}) Tj ET\n"
        "0.85 0.90 0.97 rg 55 530 480 120 re f\n"
        "0.1 0.2 0.4 rg BT /F1 18 Tf 75 590 Td (Zoom. Pan. Search. Outline.) Tj ET\n"
        "BT /F1 12 Tf 420 70 Td (cornerword) Tj ET\n"
    ).encode("ascii"))
    page[NameObject("/Contents")] = writer._add_object(content)
writer.add_outline_item("Getting started", 0)
parent = writer.add_outline_item("Reading tools", 1)
writer.add_outline_item("Appendix", 2, parent=parent)
writer.write(root / "sample.pdf")
writer.encrypt("reader-test", algorithm="RC4-128")
writer.write(root / "password.pdf")
blank = PdfWriter()
blank.add_blank_page(width=595, height=842)
blank.write(root / "blank.pdf")
