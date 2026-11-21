from fractions import Fraction
from xml.sax.saxutils import escape

from music21 import note
from reportlab.lib.colors import Color, black, white
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph


QUARTERS_PER_ROW = 12
SIDE_MARGIN = 15 * mm
TOP_MARGIN = 18 * mm
TITLE_GAP = 7 * mm
BAR_HEIGHT = 10 * mm
ROW_HEIGHT = 21 * mm


def note_segments(melody):
    segments = []
    previous = None
    for event in melody.flatten().notesAndRests:
        pitch = event.pitch.ps if isinstance(event, note.Note) else None
        duration = Fraction(event.quarterLength)
        if duration <= 0:
            continue
        if (
            pitch is not None and segments and segments[-1][0] == pitch
            and previous.tie and previous.tie.type in {"start", "continue"}
            and event.tie and event.tie.type in {"continue", "stop"}
        ):
            segments[-1] = (pitch, segments[-1][1] + duration)
        else:
            segments.append((pitch, duration))
        previous = event
    return segments


def bar_rows(segments):
    row = []
    used = 0
    for pitch, remaining in segments:
        if pitch is not None and used and used + remaining > QUARTERS_PER_ROW:
            # Keep an entire note on the same row whenever it fits on one.
            yield row
            row, used = [], 0
        while remaining:
            if used == QUARTERS_PER_ROW:
                yield row
                row, used = [], 0
            length = min(remaining, QUARTERS_PER_ROW - used)
            if pitch is not None:
                row.append((pitch, used, length))
            used += length
            remaining -= length
    if used:
        yield row


def draw_color_bars(melody, destination, title, palette):
    page_width, page_height = A4
    quarter_width = (page_width - 2 * SIDE_MARGIN) / QUARTERS_PER_ROW
    colors = {pitch: Color(*(value / 255 for value in rgb)) for pitch, rgb in palette.items()}
    canvas = Canvas(str(destination), pagesize=A4)
    canvas.setTitle(" ".join(title.split()))
    heading = Paragraph(escape(title), ParagraphStyle(
        "SongTitle", fontName="Helvetica-Bold", fontSize=24, leading=29, alignment=TA_CENTER,
    ))
    _, title_height = heading.wrap(page_width - 2 * SIDE_MARGIN, page_height)
    title_y = page_height - TOP_MARGIN - title_height
    first_row_y = title_y - TITLE_GAP - BAR_HEIGHT
    heading.drawOn(canvas, SIDE_MARGIN, title_y)
    y = first_row_y
    for row in bar_rows(note_segments(melody)):
        if y < TOP_MARGIN:
            canvas.showPage()
            heading.drawOn(canvas, SIDE_MARGIN, title_y)
            y = first_row_y
        for pitch, onset, length in row:
            width = float(length) * quarter_width
            x = SIDE_MARGIN + float(onset) * quarter_width + width * 0.025
            # Leave a visible gap between attacks without changing the length ratios.
            width *= 0.95
            canvas.setFillColor(colors.get(pitch % 12, black))
            canvas.roundRect(x, y, width, BAR_HEIGHT, min(width / 4, 2 * mm), fill=1, stroke=0)
            if pitch == 60:
                radius = min(3.1 * mm, width * 0.38)
                center_x, center_y = x + radius * 1.3, y + BAR_HEIGHT / 2
                canvas.setStrokeColor(white)
                canvas.setLineWidth(radius * 0.08)
                canvas.circle(center_x, center_y, radius, fill=1, stroke=1)
                font_size = radius * 1.7
                canvas.setFillColor(white)
                canvas.setFont("Helvetica-Bold", font_size)
                canvas.drawCentredString(center_x, center_y - font_size * 0.35, "C")
        y -= ROW_HEIGHT
    canvas.save()
