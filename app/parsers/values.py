"""Normalização de datas e valores usados pelos extratores."""

import re
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation

from app.parsers.base import ParserError


def parse_date(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        date = datetime.fromisoformat(value)
    except ValueError:
        try:
            date = datetime.strptime(value, "%d/%m/%Y")
        except ValueError:
            return None
    return date.replace(tzinfo=UTC) if date.tzinfo is None else date.astimezone(UTC)


def parse_decimal(value: str | None) -> Decimal | None:
    if not value:
        return None
    normalized = re.sub(r"^(?:R\$|US\$|BRL|USD|EUR|[$€])\s*", "", value.strip())
    if "," in normalized and "." in normalized:
        if normalized.rfind(",") > normalized.rfind("."):
            normalized = normalized.replace(".", "")
        else:
            normalized = normalized.replace(",", "")
    try:
        result = Decimal(normalized.replace(",", "."))
    except InvalidOperation as exc:
        raise ParserError("O documento contém um valor numérico inválido.") from exc
    if not result.is_finite():
        raise ParserError("O documento contém um valor numérico inválido.")
    return result


def money(value: Decimal) -> Decimal:
    """Arredonda totais calculados para duas casas decimais."""
    try:
        return value.quantize(Decimal("0.01"))
    except InvalidOperation as exc:
        raise ParserError("O valor do documento está fora do intervalo permitido.") from exc
