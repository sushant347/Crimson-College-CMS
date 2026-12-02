"""
PDF report generation with ReportLab.

Styling is deliberately flat — solid crimson header bars on white, hairline
grey rules, no gradients or drop shadows — to match the web interface.
"""

import io
from datetime import datetime
from typing import List, Sequence

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

CRIMSON = colors.HexColor("#C8102E")
INK = colors.HexColor("#1A1A1A")
BORDER = colors.HexColor("#E2E2E2")
TINT = colors.HexColor("#FDECEF")


def _styles():
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "CSHTitle", parent=base["Title"], fontSize=18, textColor=CRIMSON,
            spaceAfter=2, alignment=0,
        ),
        "sub": ParagraphStyle(
            "CSHSub", parent=base["Normal"], fontSize=9,
            textColor=colors.HexColor("#6B6B6B"), spaceAfter=10,
        ),
        "h2": ParagraphStyle(
            "CSHH2", parent=base["Heading2"], fontSize=12, textColor=CRIMSON,
            spaceBefore=10, spaceAfter=6,
        ),
        "body": ParagraphStyle("CSHBody", parent=base["Normal"], fontSize=9.5, textColor=INK),
    }


def build_report(
    title: str,
    subtitle: str,
    headers: Sequence[str],
    rows: Sequence[Sequence[object]],
    summary_lines: List[str] | None = None,
) -> bytes:
    """Render a single-table report and return the PDF as raw bytes."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4,
        leftMargin=18 * mm, rightMargin=18 * mm,
        topMargin=16 * mm, bottomMargin=16 * mm,
        title=title, author="Campus Service Hub",
    )
    st = _styles()
    story: list = [
        Paragraph("CAMPUS SERVICE HUB", st["sub"]),
        Paragraph(title, st["title"]),
        Paragraph(
            f"{subtitle} &nbsp;|&nbsp; Generated "
            f"{datetime.now().strftime('%d %b %Y, %H:%M')}",
            st["sub"],
        ),
        Spacer(1, 4 * mm),
    ]

    if summary_lines:
        story.append(Paragraph("Summary", st["h2"]))
        for line in summary_lines:
            story.append(Paragraph(f"• {line}", st["body"]))
        story.append(Spacer(1, 5 * mm))

    data = [list(headers)] + [[str(cell) for cell in row] for row in rows]
    table = Table(data, repeatRows=1, hAlign="LEFT")
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), CRIMSON),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("TEXTCOLOR", (0, 1), (-1, -1), INK),
                ("GRID", (0, 0), (-1, -1), 0.4, BORDER),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, TINT]),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ]
        )
    )
    story.append(table)
    doc.build(story)
    return buffer.getvalue()


def build_system_summary_pdf(summary, sections) -> bytes:
    """
    Render the system summary as a deliberately plain PDF.

    Styling is minimal on purpose: a solid crimson rule under the title, hairline
    grey table borders, no gradients or drop shadows, and Helvetica throughout.
    The document is meant to be printed, filed and read — not admired.

    Args:
        summary: the ``SystemSummary`` payload.
        sections: an ordered sequence of ``(section_title, [(label, value), …])``.
    """
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4,
        leftMargin=20 * mm, rightMargin=20 * mm,
        topMargin=18 * mm, bottomMargin=18 * mm,
        title="Campus Service Hub — System Summary",
        author="Campus Service Hub",
        subject="Administrative system summary report",
    )
    st = _styles()
    story: list = [
        Paragraph("CRIMSON COLLEGE OF TECHNOLOGY", st["sub"]),
        Paragraph("System Summary Report", st["title"]),
        Paragraph(
            f"Campus Service Hub &nbsp;|&nbsp; Generated "
            f"{summary.generated_at.strftime('%d %b %Y at %H:%M')}",
            st["sub"],
        ),
    ]

    # Solid crimson rule under the header — flat, 1.2pt, no shading.
    rule = Table([[""]], colWidths=[doc.width], rowHeights=[1.2])
    rule.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), CRIMSON)]))
    story += [rule, Spacer(1, 6 * mm)]

    for section_title, rows in sections:
        story.append(Paragraph(section_title, st["h2"]))
        table = Table(
            [[str(label), str(value)] for label, value in rows],
            colWidths=[doc.width * 0.62, doc.width * 0.38],
            hAlign="LEFT",
        )
        table.setStyle(
            TableStyle(
                [
                    ("FONTNAME", (0, 0), (0, -1), "Helvetica"),
                    ("FONTNAME", (1, 0), (1, -1), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 9.5),
                    ("TEXTCOLOR", (0, 0), (0, -1), INK),
                    ("TEXTCOLOR", (1, 0), (1, -1), CRIMSON),
                    ("ALIGN", (1, 0), (1, -1), "RIGHT"),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                    ("LINEBELOW", (0, 0), (-1, -2), 0.4, BORDER),
                    ("BOX", (0, 0), (-1, -1), 0.5, BORDER),
                    ("LEFTPADDING", (0, 0), (-1, -1), 7),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                ]
            )
        )
        story += [table, Spacer(1, 5 * mm)]

    story += [
        Spacer(1, 4 * mm),
        Paragraph(
            "This report is generated directly from the live database. Figures are "
            "accurate as of the timestamp above.",
            st["sub"],
        ),
    ]
    doc.build(story)
    return buffer.getvalue()
