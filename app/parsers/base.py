"""Contrato e seleção dos extratores."""

from abc import ABC, abstractmethod
from pathlib import Path

from app.schemas.documents import ExtractedDocument


class ParserError(ValueError):
    """Falha de extração com mensagem apropriada para o cliente."""


class DocumentParser(ABC):
    extension: str

    @abstractmethod
    def parse(self, path: Path, filename: str) -> ExtractedDocument:
        """Extrai dados normalizados do arquivo."""


class ParserRegistry:
    def __init__(self, *parsers: DocumentParser) -> None:
        self._parsers = {parser.extension: parser for parser in parsers}

    def resolve(self, filename: str) -> DocumentParser:
        parser = self._parsers.get(Path(filename).suffix.lower())
        if parser is None:
            raise ParserError("Formato não suportado. Envie XML ou PDF.")
        return parser
