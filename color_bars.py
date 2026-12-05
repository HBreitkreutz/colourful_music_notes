from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from fractions import Fraction
from math import ceil, floor
from xml.sax.saxutils import escape

from music21 import meter, note, stream
from reportlab.lib.colors import Color, HexColor, black, white
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4, landscape as landscape_page_size
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph

from settings import WHITE_KEYS
from staff_bars import (
    CLEF_WIDTH, STAFF_STEP, STAFF_TOP, draw_accidental, draw_ledger_lines, draw_treble_staff,
    staff_accidentals, staff_position,
)


PREFERRED_QUARTER_WIDTH = 14 * mm
COMPACT_QUARTER_WIDTH = 13 * mm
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
GRID_LANE_HEIGHT = 7.5 * mm
GRID_LABEL_SIZE = 12
GRID_LABEL_GAP = 3 * mm
GRID_LINE_COLOR = HexColor("#BCC5CB")
WHITE_KEY_NAMES = {number: name for name, (number, _) in WHITE_KEYS.items()}
BLACK_KEY_PITCH_CLASSES = set(range(12)) - WHITE_KEY_NAMES.keys()


@dataclass(frozen=True)
class PlacedMeasure:
    start: Fraction
    end: Fraction
    left: float
    separator: float


@dataclass(frozen=True)
class PlacedBar:
    pitch: float
    x: float
    width: float
    continues_left: bool
    continues_right: bool
    staff_position: int = 0
    accidental: float | None = None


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


def place_measures(ends, spans, quarter_width, measure_gap):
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
        gap = 0 if end in held_boundaries else measure_gap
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


def neighboring_white_keys(pitch):
    lower, upper = floor(pitch), ceil(pitch)
    if lower % 12 in BLACK_KEY_PITCH_CLASSES:
        lower -= 1
    if upper % 12 in BLACK_KEY_PITCH_CLASSES:
        upper += 1
    return lower, upper


def grid_pitch_labels(spans):
    if not spans:
        return {}
    pitches = [pitch for pitch, _, _ in spans]
    low, _ = neighboring_white_keys(min(pitches))
    _, high = neighboring_white_keys(max(pitches))
    return {
        pitch: f"{WHITE_KEY_NAMES[pitch % 12]}{pitch // 12 - 1}"
        for pitch in range(low, high + 1) if pitch % 12 in WHITE_KEY_NAMES
    }


def grid_beat_offsets(melody):
    beats = {}
    signature = meter.TimeSignature("4/4")
    for measure in melody.getElementsByClass(stream.Measure):
        signature = measure.timeSignature or signature
        start = Fraction(melody.elementOffset(measure))
        # Start pickups partway through the pattern and carry it through overfull measures.
        padding = Fraction(measure.paddingLeft)
        bar_length = Fraction(signature.barDuration.quarterLength)
        patterns = ceil((Fraction(measure.quarterLength) + padding) / bar_length)
        offsets = [Fraction(offset) for offset in signature.getBeatOffsets()]
        beats[start] = [cycle * bar_length + offset - padding for cycle in range(patterns) for offset in offsets]
    return beats


def fit_grid_lanes(labels, bars, capacity):
    if len(labels) <= capacity or not bars:
        return labels
    # For widely separated registers, keep this row's keys large enough to read.
    required = {pitch for bar in bars for pitch in neighboring_white_keys(bar.pitch)}
    low, high = min(required), max(required)
    local = {pitch: name for pitch, name in labels.items() if low <= pitch <= high}
    if len(local) <= capacity:
        return local
    return {pitch: name for pitch, name in local.items() if pitch in required}


def grid_bar_offsets(lanes, bars, lane_height, padding):
    # Black keys sit halfway between the adjacent white-key centers.
    indices = {pitch: index for index, pitch in enumerate(lanes)}
    offsets = {}
    for pitch in {bar.pitch for bar in bars}:
        lower, upper = neighboring_white_keys(pitch)
        index = indices[lower]
        if lower != upper:
            index += (indices[upper] - index) * (pitch - lower) / (upper - lower)
        offsets[pitch] = index * lane_height + padding
    return offsets


def draw_pitch_grid(canvas, lanes, beats, row, left, bottom, lane_height, quarter_width, scale):
    origin = left - row[0].left
    right = origin + row[-1].separator
    top = bottom + len(lanes) * lane_height
    label_size = min(GRID_LABEL_SIZE * scale, lane_height * 0.72)
    canvas.setFont("Helvetica-Bold", label_size)
    canvas.setFillColor(MEASURE_NUMBER_COLOR)
    canvas.setStrokeColor(GRID_LINE_COLOR)
    canvas.setLineWidth(0.18 * mm * scale)
    for index, name in enumerate(lanes.values()):
        y = bottom + index * lane_height
        canvas.line(left, y, right, y)
        canvas.drawRightString(left - GRID_LABEL_GAP * scale, y + lane_height / 2 - label_size * 0.35, name)
    canvas.line(left, top, right, top)
    for measure in row:
        for beat in beats.get(measure.start, ()):
            if 0 < beat < measure.end - measure.start:
                x = origin + measure.left + float(beat) * quarter_width
                canvas.line(x, bottom, x, top)


def draw_hatched_bar(canvas, outline, x, y, width, height, colors):
    canvas.saveState()
    canvas.setFillColor(white)
    canvas.clipPath(outline, stroke=0, fill=1)
    spacing = height * 0.36
    stripe_count = ceil((width + height) / (2 * spacing))
    stripe_origin = x + (width - height - spacing) / 2
    canvas.setLineWidth(height * 0.19)
    for index in range(-stripe_count, stripe_count + 1):
        stripe_x = stripe_origin + index * spacing
        canvas.setStrokeColor(colors[index % 2])
        canvas.line(stripe_x - height, y - height, stripe_x + 2 * height, y + 2 * height)
    canvas.setStrokeColor(black)
    # Keep the outline inside the note's duration by clipping half of the stroke.
    canvas.setLineWidth(min(width, height) * 0.13)
    canvas.drawPath(outline)
    canvas.restoreState()


def draw_bar(
    canvas, x, y, width, color, continues_left, continues_right, scale, *,
    mark_middle_c, accidental=None, badge_ratio=0.31, hatch_colors=None,
):
    # Keep adjacent attacks visible and use flat ends where a hold continues across rows.
    padding = width * 0.025
    if not continues_left:
        x += padding
        width -= padding
    if not continues_right:
        width -= padding
    height = BAR_HEIGHT * scale
    corner = min(width / 4, 2 * mm * scale)
    if hatch_colors:
        left_corner = 0 if continues_left else corner
        right_corner = 0 if continues_right else corner
        outline = canvas.beginPath()
        outline.roundRect(x, y, width, height, (left_corner, right_corner, left_corner, right_corner))
        draw_hatched_bar(canvas, outline, x, y, width, height, hatch_colors)
        return
    canvas.setFillColor(color)
    canvas.roundRect(x, y, width, height, corner, fill=1, stroke=0)
    if continues_left:
        canvas.rect(x, y, corner, height, fill=1, stroke=0)
    if continues_right:
        canvas.rect(x + width - corner, y, corner, height, fill=1, stroke=0)
    if accidental is not None:
        inset = min(height * 0.18, width * 0.12)
        symbol_width = min(height * (1.45 if abs(accidental) == 2 else 1), width * (0.36 if mark_middle_c else 0.75))
        draw_accidental(canvas, accidental, x + inset, y + height * 0.12, symbol_width, height * 0.76, color)
        if mark_middle_c:
            x += inset + symbol_width
            width -= inset + symbol_width
    if mark_middle_c:
        radius = min(height * badge_ratio, width * 0.38)
        center_x, center_y = x + radius * 1.3, y + height / 2
        canvas.setStrokeColor(white)
        canvas.setLineWidth(radius * 0.08)
        canvas.circle(center_x, center_y, radius, fill=1, stroke=1)
        font_size = radius * 1.7
        canvas.setFillColor(white)
        canvas.setFont("Helvetica-Bold", font_size)
        canvas.drawCentredString(center_x, center_y - font_size * 0.35, "C")


def lyric_lines(anchors, page_width, scale):
    """Keep longer syllables and multiple verses clear of one another."""
    verses = {}
    right_margin = page_width - SIDE_MARGIN
    font_size = LYRIC_FONT_SIZE * scale
    word_gap = LYRIC_WORD_GAP * scale
    for center, lyrics in anchors:
        for lyric in lyrics:
            value = lyric.text.strip() if lyric.text else ""
            if not value:
                continue
            if lyric.syllabic in {"begin", "middle"} and not value.endswith("-"):
                value += "-"
            width = stringWidth(value, "Helvetica", font_size)
            if not width:
                continue
            verses.setdefault(lyric.number, []).append((center, width, value))

    result = []
    for verse in sorted(verses):
        syllables = verses[verse]
        # Try to keep a verse on one line even when capitals take more space.
        fit = min(
            ((following - center - word_gap) / ((width + next_width) / 2)
             for (center, width, _), (following, next_width, _) in zip(syllables, syllables[1:])),
            default=1,
        )
        fit = min(1, max(MIN_LYRIC_FONT_SIZE / font_size, fit))
        lines = []
        for center, width, value in syllables:
            factor = min(fit, (right_margin - SIDE_MARGIN) / width)
            size = font_size * factor
            width *= factor
            left = max(SIDE_MARGIN, min(center - width / 2, right_margin - width))
            line = next(
                (line for line in lines if line[-1][0] + line[-1][1] + word_gap <= left + 1e-6),
                None,
            )
            if line is None:
                line = []
                lines.append(line)
            line.append((left, width, size, value))
        result.extend(lines)
    return result


def draw_color_bars(
    melody, destination, title, palette, *, scale=1.0, compact=False, mark_middle_c=True, pitch_grid=False, staff=False,
    landscape=False,
):
    page_size = landscape_page_size(A4) if landscape else A4
    page_width, page_height = page_size
    content_width = page_width - 2 * SIDE_MARGIN
    flat = melody.flatten()
    spans = note_spans(melody)
    labels = grid_pitch_labels(spans) if pitch_grid else {}
    beats = grid_beat_offsets(melody) if pitch_grid else {}
    left = SIDE_MARGIN
    if labels:
        label_width = max(stringWidth(name, "Helvetica-Bold", GRID_LABEL_SIZE * scale) for name in labels.values())
        left += label_width + GRID_LABEL_GAP * scale
    if staff:
        left += CLEF_WIDTH * STAFF_STEP * scale
    available_width = page_width - SIDE_MARGIN - left
    measure_gap = 0 if pitch_grid or staff else MEASURE_GAP * scale
    line_extension = 0 if pitch_grid else MEASURE_LINE_EXTENSION * scale
    lyric_line_height = LYRIC_LINE_HEIGHT * scale
    ends = measure_end_times(melody)
    measure_numbers = {
        Fraction(melody.elementOffset(measure)): measure.measureNumberWithSuffix()
        for measure in melody.getElementsByClass(stream.Measure)
    }
    longest_measure = max((end - start for start, end in zip([0, *ends], ends)), default=1)
    preferred_quarter_width = COMPACT_QUARTER_WIDTH if compact else PREFERRED_QUARTER_WIDTH
    # Even an unusually long measure fits on one row at the same scale as the rest.
    quarter_width = min(preferred_quarter_width * scale, (available_width - measure_gap / 2) / float(longest_measure))
    starts = [start for _, start, _ in spans]
    stops = [stop for _, _, stop in spans]
    notes_by_onset = {
        Fraction(flat.elementOffset(event)): event
        for event in flat.getElementsByClass(note.Note) if event.quarterLength > 0
    }
    accidentals = staff_accidentals(notes_by_onset, ends) if staff else {}
    measures = place_measures(ends, spans, quarter_width, measure_gap)
    colors = {pitch: Color(*(value / 255 for value in rgb)) for pitch, rgb in palette.items()}
    canvas = Canvas(str(destination), pagesize=page_size)
    canvas.setTitle(" ".join(title.split()))
    heading = Paragraph(escape(title), ParagraphStyle(
        "SongTitle", fontName="Helvetica-Bold", fontSize=24, leading=29, alignment=TA_CENTER,
    ))
    _, title_height = heading.wrap(content_width, page_height)
    title_y = page_height - TOP_MARGIN - title_height
    first_row_top = title_y - TITLE_GAP
    heading.drawOn(canvas, SIDE_MARGIN, title_y)
    row_top = first_row_top
    for row in measure_rows(measures, available_width):
        row_start, row_end = row[0].start, row[-1].end
        origin = left - row[0].left
        bars = []
        anchors = []
        for pitch, start, end in spans[bisect_right(stops, row_start):bisect_left(starts, row_end)]:
            visible_start, visible_end = max(start, row_start), min(end, row_end)
            measure = measures[bisect_right(ends, visible_start)]
            x = origin + measure.left + float(visible_start - measure.start) * quarter_width
            width = float(visible_end - visible_start) * quarter_width
            event = notes_by_onset[start]
            bars.append(PlacedBar(
                pitch, x, width, start < row_start, end > row_end,
                staff_position(event.pitch) if staff else 0,
                accidentals.get(start) if start == visible_start else None,
            ))
            if start == visible_start and event.lyrics:
                anchors.append((x + width / 2, event.lyrics))
        lyrics = lyric_lines(anchors, page_width, scale)
        lyric_height = len(lyrics) * lyric_line_height
        bar_scale = scale
        row_height = BAR_HEIGHT * scale
        bar_offsets = {}
        room = max(STAFF_STEP * scale, first_row_top - TOP_MARGIN - lyric_height)
        if labels:
            lane_height = GRID_LANE_HEIGHT * scale
            room = max(lane_height, room)
            lanes = fit_grid_lanes(labels, bars, room / lane_height)
            lane_height = min(lane_height, room / len(lanes))
            row_height = len(lanes) * lane_height
            padding = 0.1 * lane_height
            bar_scale = (lane_height - 2 * padding) / BAR_HEIGHT
            bar_offsets = grid_bar_offsets(lanes, bars, lane_height, padding)
        elif staff:
            positions = [bar.staff_position for bar in bars]
            low = min(-3, min(positions, default=0))
            high = max(STAFF_TOP + 2, max(positions, default=0))
            step = min(STAFF_STEP * scale, room / (high - low + 1.45))
            bar_scale = 1.45 * step / BAR_HEIGHT
            row_height = (high - low) * step + BAR_HEIGHT * bar_scale
        if row_top - row_height - lyric_height < TOP_MARGIN and row_top != first_row_top:
            canvas.showPage()
            heading.drawOn(canvas, SIDE_MARGIN, title_y)
            row_top = first_row_top
        y = row_top - row_height
        number = measure_numbers.get(row_start)
        if number is not None:
            canvas.setFillColor(MEASURE_NUMBER_COLOR)
            canvas.setFont("Helvetica-Bold", 12 * scale)
            canvas.drawString(SIDE_MARGIN if staff else left, row_top + MEASURE_NUMBER_GAP * scale, number)
        canvas.setStrokeColor(black if staff else MEASURE_LINE_COLOR)
        canvas.setLineWidth(0.3 * mm * scale)
        measure_bottom, measure_top = y - line_extension, row_top + line_extension
        if labels:
            canvas.saveState()
            draw_pitch_grid(canvas, lanes, beats, row, left, y, lane_height, quarter_width, scale)
            canvas.restoreState()
            canvas.line(left, y, left, row_top)
        elif staff:
            measure_bottom = y - low * step + BAR_HEIGHT * bar_scale / 2
            measure_top = measure_bottom + STAFF_TOP * step
            right = origin + row[-1].separator
            draw_treble_staff(canvas, SIDE_MARGIN, right, measure_bottom, step)
            for bar in bars:
                draw_ledger_lines(canvas, bar.staff_position, bar.x, bar.width, left - step, right, measure_bottom, step)
        # Bars painted over a separator stay continuous when a note crosses it.
        for measure in row:
            x = origin + measure.separator
            canvas.line(x, measure_bottom, x, measure_top)

        for bar in bars:
            offset = (bar.staff_position - low) * step if staff else bar_offsets.get(bar.pitch, 0)
            pitch_class = bar.pitch % 12
            hatch_colors = None
            if not staff and pitch_class in BLACK_KEY_PITCH_CLASSES:
                hatch_colors = colors.get(pitch_class - 1, black), colors.get(pitch_class + 1, black)
            draw_bar(
                canvas, bar.x, y + offset, bar.width, colors.get(pitch_class, black),
                bar.continues_left, bar.continues_right, bar_scale,
                mark_middle_c=mark_middle_c and bar.pitch == 60, accidental=bar.accidental,
                badge_ratio=0.46 if staff else 0.31, hatch_colors=hatch_colors,
            )
        canvas.setFillColor(black)
        for index, line in enumerate(lyrics, start=1):
            for text_left, _, size, value in line:
                canvas.setFont("Helvetica", size)
                canvas.drawString(text_left, y - index * lyric_line_height, value)
        row_top = y - (ROW_HEIGHT - BAR_HEIGHT) * scale - lyric_height
        if lyrics and not pitch_grid:
            row_top -= AFTER_LYRICS_GAP * scale
    canvas.save()
