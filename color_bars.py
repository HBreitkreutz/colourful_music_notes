from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from fractions import Fraction
from xml.sax.saxutils import escape

from music21 import note, stream
from reportlab.lib.colors import Color, HexColor, black, white
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph


PREFERRED_QUARTER_WIDTH = 14 * mm
SIDE_MARGIN = 15 * mm
TOP_MARGIN = 18 * mm
TITLE_GAP = 15 * mm
BAR_HEIGHT = 10 * mm
ROW_HEIGHT = 21 * mm
MEASURE_LINE_COLOR = HexColor("#77838D")
MEASURE_LINE_EXTENSION = 2 * mm
MEASURE_GAP = 4 * mm
MEASURE_NUMBER_COLOR = HexColor("#303B44")
MEASURE_NUMBER_GAP = 3 * mm
LYRIC_FONT_SIZE = 12
MIN_LYRIC_FONT_SIZE = 9.5
LYRIC_LINE_HEIGHT = 15
LYRIC_WORD_GAP = 2
AFTER_LYRICS_GAP = 5 * mm


@dataclass(frozen=True)
class PlacedMeasure:
    start: Fraction
    end: Fraction
    left: float
    separator: float


def note_spans(melody):
    spans = []
    previous = None
    flat = melody.flatten()
    for event in flat.getElementsByClass(note.Note):
        duration = Fraction(event.quarterLength)
        if duration <= 0:
            continue
        pitch = event.pitch.ps
        start = Fraction(flat.elementOffset(event))
        end = start + duration
        if (
            spans and spans[-1][0] == pitch and spans[-1][2] == start
            and previous.tie and previous.tie.type in {"start", "continue"}
            and event.tie and event.tie.type in {"continue", "stop"}
        ):
            spans[-1] = (pitch, spans[-1][1], end)
        else:
            spans.append((pitch, start, end))
        previous = event
    return spans


def measure_end_times(melody):
    measures = list(melody.getElementsByClass(stream.Measure))
    ends = {Fraction(melody.elementOffset(measure)) for measure in measures[1:]}
    ends.add(Fraction(melody.highestTime))
    return sorted(end for end in ends if end > 0)


def place_measures(ends, spans, quarter_width):
    held_boundaries = {
        boundary
        for _, start, end in spans
        for boundary in ends[bisect_right(ends, start):bisect_left(ends, end)]
    }
    measures = []
    extra_width = 0
    start = Fraction(0)
    for end in ends:
        # A held note keeps its continuous, duration-proportional width.
        gap = 0 if end in held_boundaries else MEASURE_GAP
        measures.append(PlacedMeasure(
            start, end,
            float(start) * quarter_width + extra_width,
            float(end) * quarter_width + extra_width + gap / 2,
        ))
        extra_width += gap
        start = end
    return measures


def measure_rows(measures, available_width):
    first = 0
    for index, measure in enumerate(measures):
        if index > first and measure.separator - measures[first].left > available_width + 1e-6:
            yield measures[first:index]
            first = index
    if measures:
        yield measures[first:]


def draw_bar(canvas, pitch, x, y, width, color, continues_left, continues_right):
    # Keep adjacent attacks visible and use flat ends where a hold continues across rows.
    padding = width * 0.025
    if not continues_left:
        x += padding
        width -= padding
    if not continues_right:
        width -= padding
    corner = min(width / 4, 2 * mm)
    canvas.setFillColor(color)
    canvas.roundRect(x, y, width, BAR_HEIGHT, corner, fill=1, stroke=0)
    if continues_left:
        canvas.rect(x, y, corner, BAR_HEIGHT, fill=1, stroke=0)
    if continues_right:
        canvas.rect(x + width - corner, y, corner, BAR_HEIGHT, fill=1, stroke=0)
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


def lyric_lines(anchors, page_width):
    """Keep longer syllables and multiple verses clear of one another."""
    verses = {}
    right_margin = page_width - SIDE_MARGIN
    for center, lyrics in anchors:
        for lyric in lyrics:
            value = lyric.text.strip() if lyric.text else ""
            if not value:
                continue
            if lyric.syllabic in {"begin", "middle"} and not value.endswith("-"):
                value += "-"
            width = stringWidth(value, "Helvetica", LYRIC_FONT_SIZE)
            if not width:
                continue
            verses.setdefault(lyric.number, []).append((center, width, value))

    result = []
    for verse in sorted(verses):
        syllables = verses[verse]
        # Try to keep a verse on one line even when capitals take more space.
        scale = min(
            ((following - center - LYRIC_WORD_GAP) / ((width + next_width) / 2)
             for (center, width, _), (following, next_width, _) in zip(syllables, syllables[1:])),
            default=1,
        )
        scale = min(1, max(MIN_LYRIC_FONT_SIZE / LYRIC_FONT_SIZE, scale))
        lines = []
        for center, width, value in syllables:
            factor = min(scale, (right_margin - SIDE_MARGIN) / width)
            size = LYRIC_FONT_SIZE * factor
            width *= factor
            left = max(SIDE_MARGIN, min(center - width / 2, right_margin - width))
            line = next(
                (line for line in lines if line[-1][0] + line[-1][1] + LYRIC_WORD_GAP <= left + 1e-6),
                None,
            )
            if line is None:
                line = []
                lines.append(line)
            line.append((left, width, size, value))
        result.extend(lines)
    return result


def draw_color_bars(melody, destination, title, palette):
    page_width, page_height = A4
    available_width = page_width - 2 * SIDE_MARGIN
    ends = measure_end_times(melody)
    measure_numbers = {
        Fraction(melody.elementOffset(measure)): measure.measureNumberWithSuffix()
        for measure in melody.getElementsByClass(stream.Measure)
    }
    longest_measure = max((end - start for start, end in zip([0, *ends], ends)), default=1)
    # Even an unusually long measure fits on one row at the same scale as the rest.
    quarter_width = min(PREFERRED_QUARTER_WIDTH, (available_width - MEASURE_GAP / 2) / float(longest_measure))
    spans = note_spans(melody)
    starts = [start for _, start, _ in spans]
    stops = [stop for _, _, stop in spans]
    flat = melody.flatten()
    lyrics_by_onset = {
        Fraction(flat.elementOffset(event)): event.lyrics
        for event in flat.getElementsByClass(note.Note) if event.lyrics
    }
    measures = place_measures(ends, spans, quarter_width)
    colors = {pitch: Color(*(value / 255 for value in rgb)) for pitch, rgb in palette.items()}
    canvas = Canvas(str(destination), pagesize=A4)
    canvas.setTitle(" ".join(title.split()))
    heading = Paragraph(escape(title), ParagraphStyle(
        "SongTitle", fontName="Helvetica-Bold", fontSize=24, leading=29, alignment=TA_CENTER,
    ))
    _, title_height = heading.wrap(available_width, page_height)
    title_y = page_height - TOP_MARGIN - title_height
    first_row_y = title_y - TITLE_GAP - BAR_HEIGHT
    heading.drawOn(canvas, SIDE_MARGIN, title_y)
    y = first_row_y
    for row in measure_rows(measures, available_width):
        row_start, row_end = row[0].start, row[-1].end
        origin = SIDE_MARGIN - row[0].left
        bars = []
        anchors = []
        for pitch, start, end in spans[bisect_right(stops, row_start):bisect_left(starts, row_end)]:
            visible_start, visible_end = max(start, row_start), min(end, row_end)
            measure = measures[bisect_right(ends, visible_start)]
            x = origin + measure.left + float(visible_start - measure.start) * quarter_width
            width = float(visible_end - visible_start) * quarter_width
            bars.append((pitch, x, width, start < row_start, end > row_end))
            if start == visible_start and start in lyrics_by_onset:
                anchors.append((x + width / 2, lyrics_by_onset[start]))
        lyrics = lyric_lines(anchors, page_width)
        lyric_height = len(lyrics) * LYRIC_LINE_HEIGHT
        if y - lyric_height < TOP_MARGIN:
            canvas.showPage()
            heading.drawOn(canvas, SIDE_MARGIN, title_y)
            y = first_row_y
        number = measure_numbers.get(row_start)
        if number is not None:
            canvas.setFillColor(MEASURE_NUMBER_COLOR)
            canvas.setFont("Helvetica-Bold", 12)
            canvas.drawString(SIDE_MARGIN, y + BAR_HEIGHT + MEASURE_NUMBER_GAP, number)
        canvas.setStrokeColor(MEASURE_LINE_COLOR)
        canvas.setLineWidth(0.3 * mm)
        # Bars painted over a separator stay continuous when a note crosses it.
        for measure in row:
            x = origin + measure.separator
            canvas.line(x, y - MEASURE_LINE_EXTENSION, x, y + BAR_HEIGHT + MEASURE_LINE_EXTENSION)

        for pitch, x, width, continues_left, continues_right in bars:
            draw_bar(canvas, pitch, x, y, width, colors.get(pitch % 12, black), continues_left, continues_right)
        canvas.setFillColor(black)
        for index, line in enumerate(lyrics, start=1):
            for left, _, size, value in line:
                canvas.setFont("Helvetica", size)
                canvas.drawString(left, y - index * LYRIC_LINE_HEIGHT, value)
        y -= ROW_HEIGHT + lyric_height
        if lyrics:
            y -= AFTER_LYRICS_GAP
    canvas.save()
