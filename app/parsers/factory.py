from app.parsers.base import ParserRegistry
from app.parsers.pdf_parser import PDFDocumentParser
from app.parsers.xml_parser import XMLDocumentParser


def build_default_registry() -> ParserRegistry:
    return ParserRegistry(XMLDocumentParser(), PDFDocumentParser())
