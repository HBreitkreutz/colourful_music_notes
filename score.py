from collections import defaultdict
from copy import deepcopy
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
import os
import shutil
import statistics
import subprocess
import sys
from tempfile import NamedTemporaryFile, TemporaryDirectory
from xml.etree import ElementTree

from music21 import (
    bar, chord, clef, converter, instrument, key, layout, meter, note, spanner, stream, text, tie,
)

from color_bars import draw_color_bars
from settings import NotationSettings


class Level(Enum):
    COLOR_BARS = "Farbbalken"
    GRID_BARS = "Balken im Raster"
    STAFF_BARS = "Balken auf Notenlinien"
    MELODY = "Melodie"
    BASS = "Melodie mit Bass"
    ORIGINAL = "Original"


class NotationSize(Enum):
    SMALL = ("Klein", 0.8)
    NORMAL = ("Normal", 1.0)
    LARGE = ("Groß", 1.2)

    def __init__(self, label: str, factor: float):
        self.label = label
        self.factor = factor


@dataclass(frozen=True)
class Tone:
    onset: float
    source: note.Note
    duration: float
    voice: str
    lyrics: tuple[note.Lyric, ...] = ()


def tones_in(measure):
    tones = []
    for container in [measure, *measure.voices]:
        voice = str(container.id) if isinstance(container, stream.Voice) else ""
        for event in container.notes:
            if event.quarterLength <= 0:
                continue
            notes = event.notes if isinstance(event, chord.Chord) else [event]
            for item in notes:
                if isinstance(item, note.Note):
                    tones.append(Tone(
                        event.getOffsetInHierarchy(measure), item, event.quarterLength, voice,
                        tuple(item.lyrics or event.lyrics),
                    ))
    return tones


def piano_staves(score):
    parts = list(score.parts)
    if not parts:
        raise ValueError("Die Datei enthält keine Notensysteme.")

    right = next(
        (part for part in parts if isinstance(part.getInstrument(), instrument.Piano)),
        parts[0],
    )
    for group in score.getElementsByClass(layout.StaffGroup):
        members = group.getSpannedElements()
        if len(members) == 2 and members[0] is right and isinstance(right, stream.PartStaff):
            return right, members[1]
    return right, None


def melody_voice(measures):
    pitches = defaultdict(list)
    for tones in measures:
        for tone in tones:
            pitches[tone.voice].append(tone.source.pitch.ps)
    if not pitches:
        raise ValueError("Im gewählten Notensystem wurden keine spielbaren Noten gefunden.")
    if len(pitches) > 1:
        pitches.pop("", None)
    return max(pitches, key=lambda voice: (statistics.median(pitches[voice]), len(pitches[voice])))


def melody_notes(tones, voice):
    starts = {}
    for tone in tones:
        if tone.voice != voice:
            continue
        current = starts.get(tone.onset)
        if current is None or tone.source.pitch.ps > current.source.pitch.ps:
            starts[tone.onset] = tone
    return [starts[onset] for onset in sorted(starts)]


def new_measure(source):
    result = stream.Measure(number=source.number)
    result.numberSuffix = source.numberSuffix
    result.paddingLeft = source.paddingLeft
    result.leftBarline = deepcopy(source.leftBarline)
    result.rightBarline = deepcopy(source.rightBarline)
    for signature in source.getElementsByClass((key.KeySignature, meter.TimeSignature)):
        result.insert(signature.offset, deepcopy(signature))
    return result


def insert_rest(measure, onset, length):
    if length > 0:
        measure.insert(onset, note.Rest(quarterLength=length))


def insert_notes(measure, size, selected, include_lyrics=False):
    """Fill gaps and trim overlapping attacks to keep the staff monophonic."""
    cursor = 0
    written = []
    for index, tone in enumerate(selected):
        next_onset = selected[index + 1].onset if index + 1 < len(selected) else size
        end = min(tone.onset + tone.duration, next_onset, size)
        if end <= tone.onset:
            continue
        insert_rest(measure, cursor, tone.onset - cursor)
        pitch = deepcopy(tone.source.pitch)
        if pitch.accidental is not None:
            pitch.accidental.displayStatus = None
        item = note.Note(pitch, quarterLength=end - tone.onset)
        if include_lyrics:
            item.lyrics = deepcopy(list(tone.lyrics))
        measure.insert(tone.onset, item)
        written.append((tone, item))
        cursor = end
    insert_rest(measure, cursor, size - cursor)
    return written


def connect_ties(written):
    for (start, tone, item), (following, next_tone, next_item) in zip(written, written[1:]):
        original_tie = tone.source.tie
        next_tie = next_tone.source.tie
        if (
            original_tie and original_tie.type in {"start", "continue"}
            and next_tie and next_tie.type in {"continue", "stop"}
            and start + item.quarterLength == following
            and item.pitch == next_item.pitch
        ):
            item.tie = tie.Tie("continue" if item.tie else "start")
            next_item.tie = tie.Tie("stop")


def unfold_repeats(part):
    measures = list(part.getElementsByClass(stream.Measure))
    if not measures:
        return part

    # A repeat jump can return to a measure that inherits its key or meter.
    defaults = (key.KeySignature(0), meter.TimeSignature("4/4"))
    signature_types = tuple(type(signature) for signature in defaults)
    original_contexts = {
        measure: (
            measure.keySignature or measure.getContextByClass(key.KeySignature) or defaults[0],
            measure.timeSignature or measure.getContextByClass(meter.TimeSignature) or defaults[1],
        )
        for measure in measures
    }
    expanded = part.expandRepeats(copySpanners=False)
    for index, measure in enumerate(expanded.getElementsByClass(stream.Measure)):
        origin = next((ancestor for ancestor in measure.derivation.chain() if ancestor in original_contexts), None)
        if origin is not None:
            for signature_type, expected, default in zip(signature_types, original_contexts[origin], defaults):
                if (
                    index > 0
                    and not measure.getElementsByClass(signature_type).getElementsByOffset(0)
                    and expected != (measure.getContextByClass(signature_type) or default)
                ):
                    measure.insert(0, deepcopy(expected))
            # The expander turns repeat signs into double bars.
            for side in ("leftBarline", "rightBarline"):
                if isinstance(getattr(origin, side), bar.Repeat):
                    setattr(measure, side, None)
        measure.number = measures[0].number + index
        measure.numberSuffix = None
    return expanded


def simplify(original, level, include_lyrics=False):
    right, left = piano_staves(original)
    with_bass = level is Level.BASS
    if not with_bass:
        right = unfold_repeats(right)
    measures = list(right.getElementsByClass(stream.Measure))
    notes_by_measure = [tones_in(measure) for measure in measures]
    voice = melody_voice(notes_by_measure)
    bass_by_offset = (
        {measure.offset: tones_in(measure) for measure in left.getElementsByClass(stream.Measure)}
        if with_bass and left is not None else None
    )

    result = stream.Score()
    result.metadata = deepcopy(original.metadata)
    for credit in original.getElementsByClass(text.TextBox):
        if credit.page == 1:
            result.insert(0, deepcopy(credit))
    if result.metadata and result.metadata.filePath:
        file = Path(result.metadata.filePath)
        if result.metadata.movementName == file.name:
            result.metadata.movementName = file.stem.replace("-", " ")
    melody = stream.PartStaff(id="Melodie") if with_bass else stream.Part(id="Melodie")
    bass = stream.PartStaff(id="Bass") if with_bass else None
    melody_measures = {}
    written = []

    for index, (source, tones) in enumerate(zip(measures, notes_by_measure)):
        size = (
            measures[index + 1].offset - source.offset
            if index + 1 < len(measures) else source.duration.quarterLength
        )
        if size <= 0:
            size = source.barDuration.quarterLength - source.paddingLeft
        selected = melody_notes(tones, voice if source.hasVoices() else "")
        upper = new_measure(source)
        if index == 0:
            upper.clef = clef.TrebleClef()
        written.extend(
            (source.offset + tone.onset, tone, item)
            for tone, item in insert_notes(upper, size, selected, include_lyrics)
        )
        melody.insert(source.offset, upper)
        melody_measures[source] = upper

        if with_bass:
            lower = new_measure(source)
            # The two staves share the same barlines in the exported MusicXML part.
            lower.leftBarline = None
            lower.rightBarline = None
            if index == 0:
                lower.clef = clef.BassClef()
            if bass_by_offset is not None:
                accompaniment = bass_by_offset.get(source.offset, [])
            else:
                # A lower chord tone or a lower voice can supply the accompaniment.
                high_at_onset = {tone.onset: tone.source.pitch.ps for tone in selected}
                melody_floor = min((tone.source.pitch.ps for tone in selected), default=float("inf"))
                accompaniment = [
                    tone for tone in tones
                    if tone.source.pitch.ps < high_at_onset.get(tone.onset, melody_floor)
                ]
            candidates = [tone for tone in accompaniment if tone.onset < size]
            if candidates:
                lowest = min(candidates, key=lambda tone: (tone.onset, tone.source.pitch.ps))
                insert_notes(lower, size, [Tone(lowest.onset, lowest.source, size - lowest.onset, "")])
            else:
                insert_rest(lower, 0, size)
            bass.insert(source.offset, lower)

    connect_ties(written)
    for ending in right.recurse().getElementsByClass(spanner.RepeatBracket):
        spans = [melody_measures[m] for m in ending.getSpannedElements() if m in melody_measures]
        if spans:
            melody.insert(0, spanner.RepeatBracket(spans, number=ending.number))
    result.insert(0, melody)
    if with_bass:
        result.insert(0, bass)
        result.insert(0, layout.StaffGroup([melody, bass], symbol="brace", barTogether=True))
    return result


def find_engraver():
    base = Path(__file__).resolve().parent
    executable = "lilypond.exe" if os.name == "nt" else "lilypond"
    local = sorted(base.glob(f".venv/lilypond-*/bin/{executable}"), reverse=True)
    lilypond = os.environ.get("LILYPOND") or shutil.which(executable) or next(iter(local), None)
    if lilypond is None or not Path(lilypond).is_file():
        raise ValueError("LilyPond wurde nicht gefunden. Die Einrichtung steht in der README.")
    lilypond = Path(lilypond).resolve()
    script = lilypond.with_name("musicxml2ly.py")
    if script.is_file():
        python = lilypond.with_name("python.exe")
        return lilypond, [python if python.is_file() else sys.executable, script]
    musicxml2ly = shutil.which("musicxml2ly") or lilypond.with_name("musicxml2ly")
    if not Path(musicxml2ly).is_file():
        raise ValueError("Das zu LilyPond gehörende Programm musicxml2ly fehlt.")
    return lilypond, [musicxml2ly]


def run_tool(command, workdir, task):
    result = subprocess.run(
        command,
        cwd=workdir,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        encoding="utf-8",
        errors="replace",
        timeout=120,
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        check=False,
    )
    if result.returncode:
        details = "\n".join(result.stdout.strip().splitlines()[-9:])
        raise ValueError(f"{task} fehlgeschlagen.\n\n{details}")


def align_shared_barlines(path):
    """Move shared barlines to the boundaries of the complete MusicXML measure."""
    tree = ElementTree.parse(path)
    for measure in tree.findall("./part/measure"):
        left_index = 0
        for barline in measure.findall("barline"):
            location = barline.get("location", "right")
            if location == "left":
                measure.remove(barline)
                measure.insert(left_index, barline)
                left_index += 1
            elif location == "right":
                measure.remove(barline)
                measure.append(barline)
    tree.write(path, encoding="utf-8", xml_declaration=True)


def engrave_musicxml(source, work, pdf_file, *, size=NotationSize.NORMAL, landscape=False, settings=None):
    if settings is None:
        settings = NotationSettings()
    lilypond, convert_xml = find_engraver()
    ly_file = work / "noten.ly"
    xml_options = ["--no-page-layout", "--no-tagline"]
    if source.suffix.lower() == ".mxl":
        xml_options.append("--compressed")
    run_tool([*convert_xml, *xml_options, "-o", ly_file, source], work, "MusicXML-Import")

    colors = " ".join(f"({pitch} {r} {g} {b})" for pitch, (r, g, b) in settings.palette().items())
    layout_text = Path(__file__).with_name("notation.ily").read_text(encoding="utf-8")
    # Insert the style after the converter's defaults and before the score (or book).
    lines = ly_file.read_text(encoding="utf-8").splitlines(keepends=True)
    score_start = next(
        (i for i, line in enumerate(lines) if line.startswith(("\\score {", "\\book {"))),
        None,
    )
    if score_start is None:
        raise ValueError("Die MusicXML-Datei enthält keine Partitur für den Export.")
    has_lyrics = any(line.lstrip().startswith(("\\new Lyrics ", "\\context Lyrics ")) for line in lines[score_start:])
    paper_size = "a4landscape" if landscape else "a4"
    lines[score_start:score_start] = [
        f"#(define key-colors '({colors}))\n",
        f"#(define mark-middle-c? #{'t' if settings.mark_middle_c else 'f'})\n",
        f"#(define song-has-lyrics? #{'t' if has_lyrics else 'f'})\n",
        f"#(define notation-scale {size.factor:g})\n",
        f'#(define notation-paper-size "{paper_size}")\n',
        layout_text,
        "\n",
    ]
    ly_file.write_text("".join(lines), encoding="utf-8")
    run_tool([lilypond, "--pdf", "-o", pdf_file.stem, ly_file], work, "PDF-Notensatz")


def song_title(score, source):
    metadata = score.metadata
    if metadata:
        for value in (metadata.title, metadata.movementName):
            if value and value.strip().casefold() not in {"", "title", "titel", source.name.casefold()}:
                return value.strip()

    # Some MusicXML files put the visible title only in the first page's credits.
    credits = [
        box for box in score.getElementsByClass(text.TextBox)
        if box.page == 1 and box.content.strip()
        and (box.style.justify == "center" or box.style.alignHorizontal == "center")
    ]
    if credits:
        largest = max(
            credits,
            key=lambda box: (
                box.style.fontSize if isinstance(box.style.fontSize, (int, float)) else 0,
                box.style.absoluteY or 0,
            ),
        )
        return largest.content.strip()
    return source.stem


def read_score(source):
    reader = converter.Converter()
    reader.parseFileNoPickle(source, format="musicxml")
    return reader.stream


def uppercase_score_lyrics(part):
    for event in part.recurse().notes:
        for lyric in event.lyrics:
            for component in lyric.components or (lyric,):
                if component.text:
                    component.text = component.text.upper()


def prepare_original_lyrics(source, work, include_lyrics, uppercase_lyrics):
    if include_lyrics and not uppercase_lyrics:
        return source
    if source.suffix.lower() == ".mxl":
        root = ElementTree.fromstring(converter.ArchiveManager(source).getData())
    else:
        root = ElementTree.parse(source).getroot()
    for element in root.iter("note"):
        for lyric in element.findall("lyric"):
            if not include_lyrics:
                element.remove(lyric)
            else:
                for syllable in lyric.findall("text"):
                    if syllable.text:
                        syllable.text = syllable.text.upper()

    path = work / "original.musicxml"
    ElementTree.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)
    return path


def save_rendered_pdf(pdf_file: Path, destination: Path):
    if os.name != "nt":
        pdf_file.replace(destination)
        return

    # A rename on Windows would retain the private work directory's permissions.
    # A file created beside the destination inherits the output folder's permissions.
    pending = NamedTemporaryFile(dir=destination.parent, prefix=".noten-", suffix=".tmp", delete=False)
    pending_path = Path(pending.name)
    try:
        with pending, pdf_file.open("rb") as rendered:
            shutil.copyfileobj(rendered, pending)
        pending_path.replace(destination)
    finally:
        pending_path.unlink(missing_ok=True)


def export_pdf(
    source: Path, destination: Path, level: Level, *, size: NotationSize = NotationSize.NORMAL,
    landscape: bool = False,
    include_lyrics: bool | None = None, uppercase_lyrics: bool = False,
    settings: NotationSettings | None = None,
):
    source, destination = source.resolve(), destination.resolve()
    if source.suffix.lower() not in {".musicxml", ".xml", ".mxl"}:
        raise ValueError("Bitte eine MusicXML-Datei (.musicxml, .xml oder .mxl) auswählen.")
    if not source.is_file():
        raise ValueError("Die ausgewählte MusicXML-Datei wurde nicht gefunden.")
    if include_lyrics is None:
        include_lyrics = level is Level.ORIGINAL or uppercase_lyrics
    if settings is None:
        settings = NotationSettings()
    with TemporaryDirectory(prefix="noten-", dir=destination.parent) as directory:
        work = Path(directory)
        pdf_file = work / "noten.pdf"
        if level is Level.ORIGINAL:
            original_xml = prepare_original_lyrics(source, work, include_lyrics, uppercase_lyrics)
            engrave_musicxml(original_xml, work, pdf_file, size=size, landscape=landscape, settings=settings)
        else:
            original = read_score(source)
            simplified = simplify(original, level, include_lyrics=include_lyrics)
            if include_lyrics and uppercase_lyrics:
                uppercase_score_lyrics(simplified.parts[0])
            if level in (Level.COLOR_BARS, Level.GRID_BARS, Level.STAFF_BARS):
                draw_color_bars(
                    simplified.parts[0], pdf_file, song_title(original, source), settings.palette(),
                    scale=size.factor, compact=size is NotationSize.SMALL, mark_middle_c=settings.mark_middle_c,
                    pitch_grid=level is Level.GRID_BARS, staff=level is Level.STAFF_BARS, landscape=landscape,
                )
            else:
                simplified_xml = simplified.write("musicxml", fp=work / "vereinfacht.musicxml")
                if level is Level.BASS:
                    align_shared_barlines(simplified_xml)
                engrave_musicxml(simplified_xml, work, pdf_file, size=size, landscape=landscape, settings=settings)
        save_rendered_pdf(pdf_file, destination)
