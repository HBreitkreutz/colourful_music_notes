# Bunte Klaviernoten

Die Windows-GUI öffnet MusicXML-Partituren und setzt sie in großer Notenschrift als farbiges A4-PDF. Über **Vorschau** öffnet sie das PDF im Standardprogramm. Über **PDF speichern** wählst du den Speicherort.

## Starten

In PyCharm kannst du mit dem Projektinterpreter `main.py` ausführen. Mit der vorhandenen lokalen Umgebung geht es auch in PowerShell.

```powershell
.\.venv\Scripts\python.exe main.py
```

Für eine neue Umgebung brauchst du Python 3.11 oder neuer mit Tk. Installiere die Python-Abhängigkeiten und entpacke das [Windows-Paket von LilyPond 2.26](https://lilypond.org/download.html) in `.venv`. Die GUI findet dort `.venv\lilypond-2.26.0\bin\lilypond.exe`. Bei einer anderen Installation findet sie LilyPond über den `PATH` oder über die Umgebungsvariable `LILYPOND` mit dem vollständigen Pfad zur ausführbaren Datei. `musicxml2ly` ist im LilyPond-Paket enthalten.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Spielstufen

- **Farbbalken** zeigt die ausgeschriebene Melodie als waagerechte Balken in den Tastenfarben. Der Liedtitel steht oben auf jeder Seite. Fehlt er in der Vorlage, dient der Dateiname als Ersatz. Eine halbe Note ist doppelt so lang wie eine Viertelnote und eine Pause lässt entsprechend Platz frei. Ein weißes C markiert das mittlere C. Der Farbbalkenexport erzeugt das PDF auch ohne LilyPond.
- **Melodie** wählt im oberen Klaviersystem die höher liegende Stimme und behält bei Akkorden den obersten Ton. Wiederholungen stehen ausgeschrieben in Spielfolge. Vorschläge und Begleitstimmen entfallen.
- **Melodie mit Bass** ergänzt ein Basssystem. Pro Takt erklingt ab dem ersten verfügbaren Einsatz höchstens ein Basston. Liegen dort mehrere Töne, bekommt der tiefste den Vorzug. Bei Vorlagen ohne Begleitung, etwa der einstimmigen Beispieldatei `hanschen-klein.mxl`, enthält das Basssystem Pausen.
- **Original** übernimmt alle Stimmen aus der Vorlage einschließlich zusätzlicher Instrumente. Die Zeilen- und Seitenumbrüche berechnet LilyPond für das größere Format neu.

Der Prototyp verarbeitet MusicXML im Format `score-partwise` als `.musicxml`, `.xml` und `.mxl`. Die automatische Auswahl der Melodie ist eine Näherung. Tonart und Lage bleiben erhalten. Bei überlappenden Melodietönen endet der erste Ton spätestens am nächsten Einsatz.

Die Notenköpfe erhalten die Farbe der dazugehörigen Klaviertaste. Schwarze Tasten bleiben schwarz. Direkt am mittleren C steht zusätzlich ein weißes C im roten Kreis. Halbe und ganze Noten behalten dabei ihre offenen Notenköpfe.
