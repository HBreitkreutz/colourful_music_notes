from bisect import bisect_right

from music21 import clef
from reportlab.lib.colors import black, white


TREBLE_BOTTOM = clef.TrebleClef().lowestLine
STAFF_STEP = 7
STAFF_TOP = 8
CLEF_WIDTH = 4.5


def staff_position(pitch):
    return pitch.diatonicNoteNum - TREBLE_BOTTOM


def staff_accidentals(notes_by_onset, measure_ends):
    """Spell alterations at the attack and cancel them within each measure."""
    signs = {}
    previous_measure = None
    active = {}
    for onset, event in notes_by_onset.items():
        measure = bisect_right(measure_ends, onset)
        if measure != previous_measure:
            active.clear()
            previous_measure = measure
        if event.tie and event.tie.type in {"stop", "continue"}:
            continue
        pitch = event.pitch
        position = staff_position(pitch)
        alter = pitch.accidental.alter if pitch.accidental else 0
        if alter or active.get(position, 0) != alter:
            signs[onset] = alter
        active[position] = alter
    return signs


def draw_treble_staff(canvas, left, right, baseline, step):
    canvas.saveState()
    canvas.setStrokeColor(black)
    canvas.setLineWidth(step * 0.075)
    for position in range(0, STAFF_TOP + 1, 2):
        y = baseline + position * step
        canvas.line(left, y, right, y)

    # Draw a scalable G clef. The spiral is centered on the second staff line.
    canvas.translate(left + step * 0.25, baseline)
    canvas.scale(step, step)
    canvas.setLineCap(1)
    canvas.setLineWidth(0.23)
    clef_path = canvas.beginPath()
    clef_path.moveTo(1.48, 1.15)
    clef_path.curveTo(0.52, 1.53, 0.97, 3.08, 2.03, 3.11)
    clef_path.curveTo(3.21, 3.15, 3.49, 1.32, 2.45, 0.72)
    clef_path.curveTo(1.45, 0.09, 0.12, 0.81, 0.16, 2.16)
    clef_path.curveTo(0.21, 3.69, 1.48, 4.95, 2.39, 6.10)
    clef_path.curveTo(3.35, 7.30, 2.73, 9.18, 2.48, 9.65)
    clef_path.curveTo(0.68, 8.44, 1.44, 5.57, 1.79, 3.86)
    clef_path.curveTo(2.04, 2.49, 2.33, 1.09, 2.56, -0.37)
    clef_path.curveTo(2.76, -1.65, 2.51, -2.41, 1.58, -2.40)
    clef_path.curveTo(0.91, -2.38, 0.58, -1.99, 0.79, -1.53)
    canvas.drawPath(clef_path)
    canvas.setLineWidth(0.43)
    stroke = canvas.beginPath()
    stroke.moveTo(0.20, 2.12)
    stroke.curveTo(0.25, 3.61, 1.48, 4.81, 2.39, 5.98)
    canvas.drawPath(stroke)
    canvas.setFillColor(black)
    canvas.circle(1.04, -1.63, 0.39, fill=1, stroke=0)
    canvas.restoreState()


def draw_ledger_lines(canvas, position, x, width, left, right, baseline, step):
    if position < 0:
        lines = range(-2, position - 1, -2)
    else:
        lines = range(STAFF_TOP + 2, position + 1, 2)
    for line in lines:
        y = baseline + line * step
        canvas.line(max(left, x - step * 0.65), y, min(right, x + width + step * 0.65), y)


def draw_accidental(canvas, alter, x, y, width, height, background):
    canvas.saveState()
    contrast = 0.299 * background.red + 0.587 * background.green + 0.114 * background.blue
    ink = black if contrast > 0.59 else white
    canvas.setStrokeColor(ink)
    canvas.setFillColor(ink)
    if alter not in {-2, -1, 0, 1, 2}:
        label = f"{alter:+g}"
        canvas.setFont("Helvetica-Bold", min(height * 0.8, width / (0.65 * len(label))))
        canvas.drawCentredString(x + width / 2, y + height / 4, label)
    else:
        glyphs = 2 if alter == -2 else 1
        canvas.translate(x, y)
        canvas.scale(width / glyphs, height)
        canvas.setLineCap(1)
        canvas.setLineWidth(0.11)
        for _ in range(glyphs):
            if alter == 2:
                canvas.line(0.20, 0.20, 0.80, 0.80)
                canvas.line(0.20, 0.80, 0.80, 0.20)
            elif alter == 1:
                canvas.line(0.35, 0.10, 0.42, 0.92)
                canvas.line(0.65, 0.08, 0.72, 0.90)
                canvas.line(0.16, 0.36, 0.86, 0.49)
                canvas.line(0.17, 0.57, 0.87, 0.70)
            elif alter < 0:
                canvas.line(0.29, 0.94, 0.29, 0.10)
                bowl = canvas.beginPath()
                bowl.moveTo(0.29, 0.47)
                bowl.curveTo(0.90, 0.76, 1.03, 0.42, 0.29, 0.10)
                canvas.drawPath(bowl)
            else:
                canvas.line(0.32, 0.94, 0.32, 0.34)
                canvas.line(0.70, 0.66, 0.70, 0.08)
                canvas.line(0.32, 0.55, 0.70, 0.66)
                canvas.line(0.32, 0.34, 0.70, 0.46)
            canvas.translate(1, 0)
    canvas.restoreState()
