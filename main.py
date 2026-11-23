import os
from pathlib import Path
from queue import Empty, Queue
import subprocess
import sys
from tempfile import TemporaryDirectory, mkdtemp
from threading import Thread
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from score import Level, NotationSize, export_pdf


MUSICXML_FILES = [("MusicXML", "*.musicxml *.mxl *.xml"), ("Alle Dateien", "*.*")]
LEVEL_DETAILS = {
    Level.COLOR_BARS: "Tastenfarben und Balkenlängen",
    Level.MELODY: "Eine Melodiestimme für die rechte Hand",
    Level.BASS: "Melodie rechts und bis zu ein Basston pro Takt links",
    Level.ORIGINAL: "Alle Stimmen der Vorlage",
}


def open_pdf(path):
    if os.name == "nt":
        os.startfile(path)
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)])


class MusicNotesApp:
    def __init__(self, root):
        self.root = root
        self.source = None
        self.preview_dir = TemporaryDirectory(prefix="bunte-klaviernoten-", ignore_cleanup_errors=True)
        self.results = Queue()
        self.busy = False

        root.title("Bunte Klaviernoten")
        root.minsize(490, 465)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.columnconfigure(0, weight=1)

        frame = ttk.Frame(root, padding=22)
        frame.grid(sticky="nsew")
        frame.columnconfigure(0, weight=1)
        ttk.Label(frame, text="Bunte Klaviernoten", font=("TkDefaultFont", 18, "bold")).grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 16),
        )
        self.file_label = ttk.Label(frame, text="Keine MusicXML-Datei ausgewählt", wraplength=320)
        self.file_label.grid(row=1, column=0, sticky="w", padx=(0, 12))
        self.browse_button = ttk.Button(frame, text="Datei öffnen …", command=self.browse)
        self.browse_button.grid(row=1, column=1, sticky="e")

        levels = ttk.LabelFrame(frame, text="Spielstufe", padding=10)
        levels.grid(row=2, column=0, columnspan=2, sticky="ew", pady=16)
        self.level = tk.StringVar(value=Level.MELODY.value)
        self.level_buttons = []
        for row, level in enumerate(Level):
            choice = ttk.Radiobutton(levels, text=level.value, value=level.value, variable=self.level)
            choice.grid(row=row, column=0, sticky="w", pady=3)
            self.level_buttons.append(choice)
            ttk.Label(levels, text=LEVEL_DETAILS[level]).grid(row=row, column=1, sticky="w", padx=(10, 0))

        sizes = ttk.LabelFrame(frame, text="Größe", padding=10)
        sizes.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(0, 16))
        self.notation_size = tk.StringVar(value=NotationSize.NORMAL.name)
        self.size_buttons = []
        for column, size in enumerate(NotationSize):
            choice = ttk.Radiobutton(sizes, text=size.label, value=size.name, variable=self.notation_size)
            choice.grid(row=0, column=column, sticky="w", padx=(0, 16))
            self.size_buttons.append(choice)

        lyrics = ttk.LabelFrame(frame, text="Liedtext", padding=10)
        lyrics.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(0, 16))
        lyrics.columnconfigure(0, weight=1)
        self.include_lyrics = tk.BooleanVar(value=True)
        self.uppercase_lyrics = tk.BooleanVar(value=False)
        self.lyrics_toggle = ttk.Checkbutton(
            lyrics, text="Liedtext anzeigen", variable=self.include_lyrics, command=self.update_lyrics_options,
        )
        self.lyrics_toggle.grid(row=0, column=0, sticky="w")
        self.uppercase_toggle = ttk.Checkbutton(
            lyrics, text="Liedtext in Großbuchstaben", variable=self.uppercase_lyrics,
        )
        self.uppercase_toggle.grid(row=1, column=0, sticky="w", pady=(4, 0))

        buttons = ttk.Frame(frame)
        buttons.grid(row=5, column=0, columnspan=2, sticky="e")
        self.preview_button = ttk.Button(buttons, text="Vorschau", command=self.preview, state="disabled")
        self.preview_button.grid(row=0, column=0, padx=(0, 8))
        self.export_button = ttk.Button(buttons, text="PDF speichern …", command=self.save, state="disabled")
        self.export_button.grid(row=0, column=1)
        self.status = ttk.Label(frame, wraplength=435)
        self.status.grid(row=6, column=0, columnspan=2, sticky="w", pady=(12, 0))

    def browse(self):
        examples = Path(__file__).resolve().parent / "examples"
        initial_dir = self.source.parent if self.source else examples if examples.is_dir() else Path.home()
        selected = filedialog.askopenfilename(
            parent=self.root, title="MusicXML öffnen", filetypes=MUSICXML_FILES, initialdir=initial_dir,
        )
        if selected:
            self.source = Path(selected)
            self.file_label.configure(text=self.source.name)
            self.status.configure(text="")
            self.set_busy(False)

    def preview(self):
        work = Path(mkdtemp(dir=self.preview_dir.name))
        self.start_export(work / f"{self.source.stem}.pdf", preview=True)

    def save(self):
        level = self.level.get().lower().replace(" ", "-")
        filename = filedialog.asksaveasfilename(
            parent=self.root, title="Noten als PDF speichern", defaultextension=".pdf",
            filetypes=[("PDF", "*.pdf")], initialdir=self.source.parent,
            initialfile=f"{self.source.stem}-{level}.pdf",
        )
        if filename:
            destination = Path(filename)
            if destination.suffix.lower() != ".pdf":
                messagebox.showerror("PDF speichern", "Bitte einen Dateinamen mit .pdf wählen.", parent=self.root)
                return
            self.start_export(destination, preview=False)

    def set_busy(self, busy):
        self.busy = busy
        for button in (self.browse_button, self.lyrics_toggle, *self.level_buttons, *self.size_buttons):
            button.configure(state="disabled" if busy else "normal")
        for button in (self.preview_button, self.export_button):
            button.configure(state="disabled" if busy or self.source is None else "normal")
        self.update_lyrics_options()

    def update_lyrics_options(self):
        self.uppercase_toggle.configure(state="normal" if self.include_lyrics.get() and not self.busy else "disabled")

    def start_export(self, destination, preview):
        self.set_busy(True)
        self.status.configure(text="Noten werden gesetzt …")
        source, level = self.source, Level(self.level.get())
        size = NotationSize[self.notation_size.get()]
        include_lyrics = self.include_lyrics.get()
        uppercase_lyrics = self.uppercase_lyrics.get()

        def render():
            try:
                export_pdf(
                    source, destination, level, size=size,
                    include_lyrics=include_lyrics, uppercase_lyrics=uppercase_lyrics,
                )
            except Exception as error:
                self.results.put(error)
            else:
                self.results.put(None)

        Thread(target=render, daemon=True).start()
        self.root.after(75, self.check_result, destination, preview)

    def check_result(self, destination, preview):
        try:
            error = self.results.get_nowait()
        except Empty:
            self.root.after(75, self.check_result, destination, preview)
            return
        self.set_busy(False)
        if error is not None:
            self.status.configure(text="Der Export ist fehlgeschlagen.")
            messagebox.showerror("PDF-Export", str(error), parent=self.root)
        elif preview:
            try:
                open_pdf(destination)
                self.status.configure(text="Vorschau im PDF-Programm geöffnet.")
            except OSError as error:
                messagebox.showerror("Vorschau öffnen", str(error), parent=self.root)
        else:
            self.status.configure(text=f"Gespeichert: {destination.name}")

    def close(self):
        if not self.busy:
            self.preview_dir.cleanup()
            self.root.destroy()


if __name__ == "__main__":
    window = tk.Tk()
    MusicNotesApp(window)
    window.mainloop()
