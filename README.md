# Bunte Klaviernoten

Bunte Klaviernoten macht aus einer MusicXML-Datei ein farbiges A4-Blatt zum Klavierspielen. Die Noten sind groß gesetzt. Kinder können die Farbe einer Note auf der passenden Klaviertaste wiederfinden und so leichter mitspielen. Für den Einstieg gibt es Farbbalken. Mit **Balken im Raster** und **Balken auf Notenlinien** können Kinder üben, die Tonhöhe an der Position eines Balkens abzulesen.

## Unter Windows einrichten

1. Installiere **Python 3.11 oder neuer** mit **Tcl/Tk** für das Programmfenster. [Python für Windows herunterladen](https://www.python.org/downloads/windows/)
2. Entpacke das Projekt, falls du es als ZIP heruntergeladen hast. Öffne im Explorer den Ordner, in dem `main.py` und `requirements.txt` liegen. Gib `powershell` in die Adressleiste ein und drücke Enter.
3. Führe in PowerShell die folgenden Befehle nacheinander aus. Sie legen im Projekt eine Python-Umgebung namens `.venv` an und installieren die benötigten Pakete.

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

4. Für **Melodie**, **Melodie mit Bass** und **Original** brauchst du zusätzlich LilyPond. Lade das Windows-Paket für **LilyPond 2.26.0 (x86_64)** herunter und entpacke den vollständigen Ordner `lilypond-2.26.0` nach `.venv`. Danach sollte die Datei `.venv\lilypond-2.26.0\bin\lilypond.exe` existieren. Das zugehörige Programm `musicxml2ly` steckt bereits im Paket. Für die drei Balken-Spielstufen reicht die Python-Einrichtung aus Schritt 3. [LilyPond herunterladen](https://lilypond.org/download.html#windows)

### Programm starten

Führe im Projektordner diesen Befehl aus. Bei späteren Starts genügt derselbe Befehl.

```powershell
.\.venv\Scripts\python.exe main.py
```

In PyCharm kannst du `main.py` mit `.venv\Scripts\python.exe` als Projektinterpreter starten.

## Ein Notenblatt erstellen

MusicXML ist ein Dateiformat, mit dem Notensatzprogramme Partituren austauschen können.

1. Exportiere ein Stück aus deinem Notensatzprogramm als **MusicXML**. Wähle beim Export, falls angeboten, das Format `score-partwise`. Die Datei kann auf `.musicxml`, `.xml` oder `.mxl` enden.
2. Klicke auf **Datei öffnen …** und wähle die MusicXML-Datei aus.
3. Wähle unter **Spielstufe** die gewünschte Darstellung. Für Farbbalken im fünflinigen Notensystem wähle **Balken auf Notenlinien**. Unter **Größe** stehen **Klein**, **Normal** und **Groß** zur Wahl. Die Titelgröße bleibt gleich. Unter **Liedtext** kannst du den vorhandenen Text ausblenden oder in Großbuchstaben drucken.
4. Wähle unter **Seitenformat (A4)** zwischen **Hochformat** und **Querformat**. Standardmäßig ist **Hochformat** ausgewählt. Die Auswahl gilt für Vorschau und PDF-Export in allen Spielstufen.
5. Klicke auf **Vorschau**, um das Ergebnis im Standardprogramm für PDFs anzusehen. Mit **PDF speichern …** wählst du einen Dateinamen und Speicherort für das fertige Blatt. Öffne es zum Drucken in deinem PDF-Programm.

## Spielstufen

- **Farbbalken** zeigt die ausgeschriebene Melodie als waagerechte Balken in den Tastenfarben. Jede Zeile enthält ganze Takte und beginnt mit der Taktnummer der ausgeschriebenen Spielfolge. Dünne senkrechte Striche mit zusätzlichem Abstand markieren die Taktgrenzen. Übergebundene Töne bleiben innerhalb einer Zeile durchgehend. Gerade Balkenenden zeigen an, dass ein Ton über den Zeilenumbruch gehalten wird. Der Liedtitel steht oben auf jeder Seite. Fehlt er in der Vorlage, dient der Dateiname als Ersatz.
- **Balken im Raster** zeigt die Melodie in einem Tastenraster mit einer Zeile pro weißer Taste. Links steht der Tastenname mit Oktave (C4 ist das mittlere C). Höhere Töne liegen weiter oben. Der Balken einer schwarzen Taste sitzt auf der Trennlinie zwischen den beiden benachbarten weißen Tasten. Feine senkrechte Linien markieren die Zählzeiten, kräftigere Linien trennen die Takte.
- **Balken auf Notenlinien** setzt die Melodie als Farbbalken in ein fünfliniges Notensystem mit Violinschlüssel. So können Kinder schon dieselben Tonpositionen lesen, die ihnen in der Spielstufe **Melodie** begegnen. Das mittlere C liegt beispielsweise auf der ersten Hilfslinie unter dem System. Vorzeichen stehen am Anfang des jeweiligen Balkens.
- **Melodie** wählt im oberen Klaviersystem die höher liegende Stimme und behält bei Akkorden den obersten Ton. Wiederholungen stehen ausgeschrieben in Spielfolge. Vorschläge und Begleitstimmen entfallen.
- **Melodie mit Bass** ergänzt eine einfache linke Hand. Pro Takt erklingt ab dem ersten verfügbaren Einsatz höchstens ein Basston. Liegen dort mehrere Töne, bekommt der tiefste den Vorzug. Bei Vorlagen ohne Begleitung enthält das Basssystem Pausen.
- **Original** übernimmt alle Stimmen aus der Vorlage einschließlich zusätzlicher Instrumente. Die Zeilen- und Seitenumbrüche berechnet LilyPond für die gewählte Größe neu.

In allen drei Balken-Spielstufen zeigt die Balkenlänge die Spieldauer. Pausen lassen entsprechend Platz frei. Bei mehrstimmigen Stücken kann die automatisch gewählte Melodie vom gewünschten Verlauf abweichen. Die Tonhöhen bleiben erhalten. Bei überlappenden Melodietönen endet der erste Ton spätestens am nächsten Einsatz.

## Farben auf dem Klavier

Unter **Einstellungen …** kannst du für jede weiße Taste eine Farbe wählen und die Markierung für das mittlere C ein- oder ausschalten. Mit **Speichern** gelten die Werte für Vorschau und PDF-Export in allen Spielstufen, auch nach einem Neustart. **Standardwerte** setzt die Farben und die Markierung im Dialog zurück.

| Taste | Farbe |
| --- | --- |
| C | Rot |
| D | Orange |
| E | Gelb |
| F | Grün |
| G | Hellblau |
| A | Blau |
| H (englisch B) | Violett |

Balken und Notenköpfe für weiße Tasten erhalten die Farbe der dazugehörigen Klaviertaste. Bei **Farbbalken** und **Balken im Raster** haben schwarze Tasten einen schwarzen Rand und eine diagonale Schraffur in den Farben der beiden benachbarten weißen Tasten. Cis liegt zum Beispiel zwischen C und D und wird mit den C- und D-Farben schraffiert. Bei **Balken auf Notenlinien** und den Spielstufen mit Notenköpfen bleiben schwarze Tasten schwarz und werden mit der üblichen Vorzeichennotation gelesen. Bei eingeschalteter Markierung erscheint am mittleren C ein weißes C im Kreis in der gewählten C-Farbe. Halbe und ganze Noten behalten dabei ihre offenen Notenköpfe.

## Liedtext

**Liedtext anzeigen** übernimmt in allen Spielstufen die in der MusicXML-Datei hinterlegten Silben. In den vereinfachten Stufen wird der Text der Melodiestimme verwendet. Schalte die Option aus, wenn du ein Blatt ohne Text möchtest.

Mit **Liedtext in Großbuchstaben** setzt jeder Export die Liedsilben in Großbuchstaben.

## So sieht die PDF-Ausgabe aus

Beide Ausschnitte zeigen den Anfang von „Hänschen klein“ mit eingeschaltetem Liedtext.

### Balken auf Notenlinien

![Hänschen klein als Farbbalken im Violinschlüssel mit Liedtext und mittlerem C auf der Hilfslinie](docs/pdf-balken-auf-notenlinien.png)

### Melodie

![Ausschnitt eines erzeugten A4-PDFs mit farbigen Notenköpfen, Liedtext und dem Symbol für das mittlere C](docs/pdf-melodie.png)

## Wenn etwas hakt

- **PowerShell findet `python` nicht.** Öffne nach der Python-Installation ein neues PowerShell-Fenster und prüfe mit `python --version`, ob der Befehl verfügbar ist. Falls deine Installation den Windows-Launcher bereitstellt, kannst du die Umgebung auch mit `py -3 -m venv .venv` anlegen.
- **Das Programmfenster öffnet sich nicht.** Mit `.\.venv\Scripts\python.exe -m tkinter` kannst du testen, ob Python ein Tk-Fenster öffnen kann. Verwende für die virtuelle Umgebung bei Bedarf eine Python-Installation mit Tcl/Tk.
- **LilyPond wurde nicht gefunden.** Prüfe den Ordner aus Schritt 4. Bei einer anderen Installation kannst du LilyPond über den `PATH` bereitstellen oder vor dem Programmstart in derselben PowerShell den vollständigen Pfad setzen, zum Beispiel `$env:LILYPOND = 'C:\Programme\LilyPond\bin\lilypond.exe'`.
- **Die Datei lässt sich nicht öffnen.** Exportiere die Partitur erneut als MusicXML. Wenn du nur ein PDF oder Foto hast, brauchst du zuerst eine MusicXML-Fassung der Noten.
