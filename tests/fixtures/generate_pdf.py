"""Gera um documento demonstrativo com dados sintéticos."""

from pathlib import Path

from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table


def build_pdf(destination: Path) -> None:
    document = SimpleDocTemplate(str(destination), invariant=True)
    document.build(
        [
            Paragraph("Fatura: FAT-2026-0042"),
            Paragraph("Data de emissão: 12/06/2026"),
            Paragraph("Emitente: Empresa Exemplo"),
            Paragraph("Destinatário: Cliente Exemplo"),
            Spacer(1, 16),
            Table(
                [
                    ["Descrição", "Quantidade", "Valor unitário", "Total"],
                    ["Consultoria", "2", "R$ 150,00", "R$ 300,00"],
                ],
                style=[("GRID", (0, 0), (-1, -1), 0.5, "black")],
            ),
            Spacer(1, 16),
            Paragraph("Total: R$ 300,00"),
        ]
    )


if __name__ == "__main__":
    build_pdf(Path(__file__).with_name("sample_invoice.pdf"))
