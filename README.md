# real-fast-filmlab

**Version 26.12.0** · [English](README.en.md)

> Wandelt Kamera-RAW-Scans von Filmnegativen (Farbe und Schwarzweiß) automatisch in DNG-, TIFF- und JPEG-Positive um.

[![CI](https://github.com/jcmx9/real-fast-filmlab/actions/workflows/ci.yml/badge.svg)](https://github.com/jcmx9/real-fast-filmlab/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

## Schnellstart

1. **Installieren.** Ein Befehl richtet alles ein, auch die Ordner `Negative Farbe`, `Negative SW`, `Fotos` und `Archiv` unter `Bilder/rffilmlab` (Einzelheiten: [Installation](#installation)). macOS und Linux (Terminal):

   ```bash
   curl -LsSf https://raw.githubusercontent.com/jcmx9/real-fast-filmlab/main/install.sh | sh
   ```

   Windows (PowerShell):

   ```powershell
   powershell -ExecutionPolicy ByPass -c "irm https://raw.githubusercontent.com/jcmx9/real-fast-filmlab/main/install.ps1 -OutFile install.ps1; .\install.ps1"
   ```

   Der Befehl lädt den Installer als Datei `install.ps1` in den aktuellen Ordner und startet ihn; die Datei kann danach gelöscht werden.

2. **Erster Lauf.** Die RAW-Dateien eines Films in den passenden Ordner legen (Verknüpfungen auf dem Schreibtisch), am besten alle auf einmal: Farbnegative nach `Negative Farbe`, Schwarzweiß-Negative nach `Negative SW`. Der Ordner legt fest, wie entwickelt wird; aus dem Bild wird das nicht erraten. Der Hintergrunddienst beginnt von selbst, sobald das Kopieren fertig ist; wer nicht warten will, startet das Programm „Negative entwickeln“.
3. **Ergebnisse.** In `Fotos` liegen je Bild `<name>.jpg`, `<name>.tif` und `<name>.dng`, dazu ein Kontaktabzug des Laufs. Die Originale liegen danach in `Archiv`. Eine Mitteilung meldet „N Fotos fertig“.
4. **Wenn etwas nicht geht.** Eine Datei, die sich nicht entwickeln lässt, liegt im Unterordner `_Fehler` ihres Eingangsordners (z. B. `Negative Farbe/_Fehler`); daneben steht eine Textdatei mit dem Grund. Liegt es nicht an der Datei (Speicher voll, Laufwerk getrennt), bleibt sie im Eingangsordner, und die Mitteilung nennt den Grund. Bilder, die einen Blick verdienen, sind im Kontaktabzug orange eingerahmt. Mehr unter [Fehlersuche](#fehlersuche).

Alles Weitere auf dieser Seite ist Nachschlagewerk: [Ordner und täglicher Gebrauch](#ordner-und-täglicher-gebrauch), [Konfiguration](#konfiguration), [Verarbeitung Schritt für Schritt](#verarbeitung-schritt-für-schritt), [was das Programm nicht tut](#was-das-programm-nicht-tut).

## Update

Auf die neueste Version bringen: denselben Befehl wie bei der Installation ausführen. macOS und Linux (Terminal):

```bash
curl -LsSf https://raw.githubusercontent.com/jcmx9/real-fast-filmlab/main/install.sh | sh
```

Windows (PowerShell):

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://raw.githubusercontent.com/jcmx9/real-fast-filmlab/main/install.ps1 -OutFile install.ps1; .\install.ps1"
```

Einstellungen, Ordner und Bilder bleiben erhalten; die Schalter in der Konfiguration bleiben, wie sie sind (ein Update ohne Option schaltet nichts um, siehe [Installer-Optionen](#installer-optionen)). Die Konfiguration bekommt nur Schlüssel dazu, die ihr fehlen. Das Programm aktualisiert sich nie selbst; mit `update_check = true` weist es auf eine neue Version hin (siehe [Hinweis auf neue Versionen](#hinweis-auf-neue-versionen)). Manuell mit uv: siehe [Für Fortgeschrittene](#für-fortgeschrittene-manuell-mit-uv).

Während das Programm ersetzt wird, ist der Hintergrunddienst angehalten; danach läuft er wieder, auch wenn das Update scheitert oder abgebrochen wird (dann mit der bisherigen Version). Wandelt das Programm gerade außerhalb des Dienstes um (zum Beispiel über „Negative entwickeln“ oder `rffilmlab` im Terminal), bricht das Update mit dem Hinweis „Gerade läuft eine Verarbeitung (zum Beispiel „Negative entwickeln“). Sie wird nicht unterbrochen – bitte warten, bis sie fertig ist, und das Update dann erneut starten.“ ab und ändert nichts.

### Eine bestimmte Version installieren

Jeder Installer installiert genau die Version, zu der er gehört, mit den für sie festgelegten Bibliotheksversionen. Für eine bestimmte Version – zum Beispiel zurück zur vorherigen, wenn eine neue Probleme macht – führt man den Installer dieser Version aus: in der Adresse `main` durch `v` und die Versionsnummer ersetzen (hier `vX.Y.Z`; alle Versionen stehen unter [Releases](https://github.com/jcmx9/real-fast-filmlab/releases)). macOS und Linux (Terminal):

```bash
curl -LsSf https://raw.githubusercontent.com/jcmx9/real-fast-filmlab/vX.Y.Z/install.sh | sh
```

Windows (PowerShell):

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://raw.githubusercontent.com/jcmx9/real-fast-filmlab/vX.Y.Z/install.ps1 -OutFile install.ps1; .\install.ps1"
```

Einstellungen, Ordner und Bilder bleiben erhalten. Kennt die ältere Version einen Schlüssel der Konfiguration noch nicht, meldet sie ihn als ungültige Einstellung; dann die genannte Zeile aus der Konfigurationsdatei löschen (Ort siehe [Konfiguration](#ort-der-konfigurationsdatei)). Manuell mit uv:

```bash
uv tool install --force git+https://github.com/jcmx9/real-fast-filmlab.git@vX.Y.Z
```

## Grundsätze

- **Vollautomatisch.** RAW-Dateien in einen Ordner legen, fertige Bilder bekommen. Keine Bedienoberfläche, und für den täglichen Gebrauch sind keine Einstellungen nötig; die Konfiguration wird einmal geschrieben (vier Ordner, bei Bedarf die Ausrichtung).
- **Nachvollziehbar und transparent.** Jede Entscheidung folgt festen, dokumentierten Regeln und Schwellwerten; die Regeln und die maßgeblichen Schwellwerte sind unten beschrieben, mit den Namen der Konstanten im Code. Jede Ausgabedatei trägt eine Zeile, wie sie verarbeitet wurde (Farbe/SW, Filmbasis, Rollen-Fallback, Zuschnitt).
- **Deterministisch.** Derselbe Film mit denselben Scans, Einstellungen, Programm- und Bibliotheksversionen ergibt in derselben Umgebung identische Bilddaten. FilmLab berücksichtigt die anderen Bilder der Gruppe. Eine zusätzliche Referenz kann das Ergebnis eines bereits entwickelten Bildes verbessern. Der Installer verwendet die zu dieser Programmversion gehörenden Bibliotheken aus `constraints.txt` (aus `uv.lock` erzeugt).
- **Belichtung.** FilmLab mildert leichte Fehlbelichtungen um bis zu eine halbe Blende. Bei Gegenlicht kann es zusätzlich Zeichnung in den Schatten sichtbar machen, auch bei kleinen hellen Fenstern. Jedes Bild behält seinen eigenen Weiß- und Schwarzpunkt. `exposure_compensation = 0` erhält die Lichtstimmung der neutralen Grundentwicklung.
- **Keine KI.** Keine neuronalen Netze, keine trainierten Modelle, kein maschinelles Lernen, keine Cloud. Nur klassische Bildverarbeitung (Logarithmen, Perzentile, Morphologie, Konturen, Drehung) mit festen Zahlen.
- **Sicher für die Originale.** RAW-Dateien werden nur gelesen und danach ins Archiv verschoben. Vorhandene Ausgaben werden nie überschrieben. Jede Datei wird zuerst als temporäre Datei geschrieben und erst umbenannt, wenn sie vollständig ist; das gilt auch für das Verschieben ins Archiv auf ein anderes Laufwerk. Während des Verschiebens tragen das Original und seine Begleitdatei `.xmp` im Eingangsordner versteckte Namen (`.<Name>.claim.…`), damit ein neuer Scan mit demselben Namen sie nicht verdrängt. Nach einem Fehler oder Abbruch bekommen sie ihre Namen zurück, oder gemeinsam den nächsten freien (`<name>_2`), wenn inzwischen eine andere Datei so heißt. Wurde das Programm hart beendet, holen der nächste Lauf oder der Dienst die Dateien zurück; bis dahin sind sie ausgeblendet. Ist ein Ordner nicht erreichbar, voll oder nicht beschreibbar, bleiben die RAW-Dateien unverändert im Eingangsordner.

## Voraussetzungen

- macOS, Windows 10/11 oder Linux und eine Internetverbindung für die Installation. Keine Administratorrechte nötig.
- Alles Weitere richtet der Installer ein (siehe unten). Nur für die manuelle Installation: [uv](https://docs.astral.sh/uv/) (installiert selbst ein passendes Python ≥ 3.12), git und [exiftool](https://exiftool.org/) (empfohlen, übernimmt die Kameradaten): `brew install exiftool` (macOS), `winget install OliverBetz.ExifTool` (Windows) oder der Paketmanager der Distribution (Linux). Ohne exiftool übernimmt FilmLab die verfügbaren Basisdaten.
- Nur Linux: Perl für exiftool (meist vorhanden) und für Mitteilungen `notify-send` (z. B. Paket `libnotify-bin` unter Debian/Ubuntu)

## Installation

Ein Befehl richtet alles ein. macOS und Linux (Terminal):

```bash
curl -LsSf https://raw.githubusercontent.com/jcmx9/real-fast-filmlab/main/install.sh | sh
```

Windows (PowerShell):

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://raw.githubusercontent.com/jcmx9/real-fast-filmlab/main/install.ps1 -OutFile install.ps1; .\install.ps1"
```

**Update:** denselben Befehl noch einmal ausführen (siehe [Update](#update)).

Der Installer

1. richtet [uv](https://docs.astral.sh/uv/) ein, falls es fehlt (uv bringt sein eigenes Python mit),
2. installiert real-fast-filmlab in der zum Installer gehörenden Version, mit den dafür festgelegten Bibliotheksversionen (`constraints.txt` dieser Version),
3. legt im Bilder-Ordner des Benutzers (macOS und Linux `~/Pictures`, Windows „Bilder“) die Ordner `rffilmlab/Negative Farbe`, `Negative SW`, `Fotos` und `Archiv` an und schreibt die vollständige Konfiguration: jeden Schlüssel mit seinem Wert und einem kurzen Kommentar, alle Schalter auf `true`. Gibt es schon eine Konfiguration, gelten ihre Ordner und Werte; sie bekommt nur fehlende Schlüssel dazu, jeweils mit dem Wert, der bisher galt (ein fehlendes `service` mit dem aktuellen Zustand: Dienst eingerichtet – `true`, sonst `false`; ein fehlendes `negative_bw_dir` mit dem Ordner `Negative SW` neben dem Eingangsordner für Farbnegative, den sie nennt und der heißen darf, wie er will – der Ordner wird dabei angelegt). Als Option angegebene Schalter werden auf `false` gesetzt (siehe [Installer-Optionen](#installer-optionen)),
4. richtet den Hintergrunddienst nach dem Schalter `service` ein: `true` richtet ihn ein und startet ihn, `false` entfernt einen vorhandenen,
5. legt die Verknüpfungen „Negative Farbe“, „Negative SW“ und „Fotos“ auf den Schreibtisch (gleichnamige eigene Verknüpfungen bleiben unberührt),
6. legt das Programm „Negative entwickeln“ an: macOS im Ordner „Programme“ des Benutzers (`~/Applications`), Windows im Startmenü, Linux im Anwendungsmenü (`~/.local/share/applications`); ein gleichnamiges eigenes Programm bleibt unberührt,
7. richtet zuletzt exiftool ein, falls es fehlt (macOS mit Homebrew über `brew`, sonst das offizielle Paket von exiftool.org mit geprüfter Prüfsumme im Programmdatenordner; unter Linux nur, wenn Perl vorhanden ist). Das dauert meist höchstens etwa eine Minute. Ist der Server nicht erreichbar, gibt der Installer nach etwa 20 Sekunden auf (Verbindungsaufbau höchstens 10 Sekunden, eine Wiederholung; eine abgelehnte Verbindung sofort). Mit curl dauert ein Download einschließlich einer Wiederholung höchstens etwa 2 Minuten, das exiftool-Paket höchstens etwa 10 Minuten; scheitert es, wird es einmal vom Spiegelserver geladen (wieder höchstens etwa 10 Minuten). Unter Windows bricht ein Download ab, wenn der Server 30 Sekunden lang nicht antwortet (keine Wiederholung); das exiftool-Paket hat höchstens 10 Minuten und wird bei einem Fehler einmal vom Spiegelserver geladen. Ohne curl, mit wget, gibt es keine Gesamtgrenze: Ein Download bricht ab, sobald 10 Sekunden lang keine Daten kommen, und wird einmal wiederholt. Die Installation über Homebrew hat keine Zeitgrenze. Klappt es nicht, erscheint ein Hinweis, und alles andere ist trotzdem eingerichtet,
8. zeigt Version, Dienststatus und wo die Ordner liegen. Ließen sich die Einstellungen nicht einrichten oder der Dienst nicht starten, steht dort statt „Fertig!“ eine Zeile „Nicht fertig: …“ mit dem, was fehlt, und der Installer endet mit einem Fehler (Exit-Code 1); das Programm selbst ist dann installiert. Wird `rffilmlab` danach im Terminal nicht gefunden, ein neues Terminalfenster öffnen.

Ein Update hält nur den Hintergrunddienst an und startet ihn danach wieder; läuft gerade eine Verarbeitung über „Negative entwickeln“, wird sie nicht unterbrochen, sondern das Update bricht mit einem Hinweis ab, ändert nichts und kann danach wiederholt werden.

Danach genügt es, Scans in den Ordner „Negative Farbe“ oder „Negative SW“ zu legen (der Ordner legt fest, wie entwickelt wird: Farbfilm oder Schwarzweißfilm); die Bilder erscheinen automatisch in „Fotos“. Wer nicht warten will, startet „Negative entwickeln“.

### Installer-Optionen

Jede Option setzt einen Schalter in der Konfiguration auf `false`:

| macOS, Linux | Windows | Schalter | Wirkung |
|--------------|---------|----------|---------|
| `--ohne-dng` | `-OhneDng` | `dng = false` | keine DNG-Dateien |
| `--ohne-tiff` | `-OhneTiff` | `tiff = false` | keine TIFF-Dateien |
| `--ohne-jpeg` | `-OhneJpeg` | `jpeg = false` | keine JPEG-Dateien |
| `--ohne-kontaktabzug` | `-OhneKontaktabzug` | `contact_sheet = false` | kein Kontaktabzug nach einem Lauf |
| `--ohne-dienst` | `-OhneDienst` | `service = false` | kein Hintergrunddienst (ein vorhandener wird entfernt); die Verarbeitung startet dann nur über „Negative entwickeln“ |

Genau so gilt es:

- Ein Lauf des Installers ändert nur die Schalter, die als Option angegeben sind. Alle anderen behalten den Wert, der in der Konfiguration steht – auch bei einem Update ohne Option.
- Eine Option schaltet nur aus. Eingeschaltet wird ein Schalter, indem man in der Konfigurationsdatei `false` durch `true` ersetzt (Ort siehe [Konfiguration](#ort-der-konfigurationsdatei)). Bei `service` richtet der nächste Lauf (Programm „Negative entwickeln“, `rffilmlab run` oder der Installer) den Dienst dann wieder ein.
- Optionen lassen sich kombinieren. Mindestens eines der Formate DNG, TIFF und JPEG muss aktiviert bleiben.

Beispiel ohne Dienst und ohne TIFF, macOS und Linux:

```bash
curl -LsSf https://raw.githubusercontent.com/jcmx9/real-fast-filmlab/main/install.sh | sh -s -- --ohne-dienst --ohne-tiff
```

Windows (PowerShell):

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://raw.githubusercontent.com/jcmx9/real-fast-filmlab/main/install.ps1 -OutFile install.ps1; .\install.ps1 -OhneDienst -OhneTiff"
```

### Für Fortgeschrittene: manuell mit uv

uv installieren (einmalig), macOS und Linux:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Windows (PowerShell):

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

real-fast-filmlab installieren (braucht git):

```bash
uv tool install git+https://github.com/jcmx9/real-fast-filmlab.git
```

Ohne `--constraints` löst uv dabei die jeweils neuesten passenden Bibliotheken auf; dieselben Versionen wie der Installer ergibt `--constraints constraints.txt` mit der Datei aus dem Repository.

Update auf die neueste Version (die Konfiguration bleibt erhalten; `config init` danach ergänzt fehlende Schlüssel):

```bash
uv tool install --force git+https://github.com/jcmx9/real-fast-filmlab.git
```

Ordner und vollständige Konfiguration anlegen (eine vorhandene bekommt nur fehlende Schlüssel; `--off SCHALTER` setzt einen Schalter auf `false`; der Ordner `Negative SW` entsteht neben dem der Farbnegative, an anderer Stelle mit `--negative-bw PATH`) und den Dienst starten:

```bash
rffilmlab config init --negative ~/Pictures/rffilmlab/"Negative Farbe" --photos ~/Pictures/rffilmlab/Fotos --archive ~/Pictures/rffilmlab/Archiv
```

```bash
rffilmlab service install
```

## Deinstallation

macOS und Linux:

```bash
curl -LsSf https://raw.githubusercontent.com/jcmx9/real-fast-filmlab/main/install.sh | sh -s -- --uninstall
```

Windows (PowerShell):

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://raw.githubusercontent.com/jcmx9/real-fast-filmlab/main/install.ps1 -OutFile install.ps1; .\install.ps1 -Uninstall"
```

Entfernt werden der Hintergrunddienst, das Programm, „Negative entwickeln“ und die vom Installer angelegten Verknüpfungen auf dem Schreibtisch (nur, wenn sie noch auf die Ordner zeigen); exiftool und uv nur, wenn der Installer sie selbst eingerichtet hat (vermerkt in der Datei `installer-state` im Programmdatenordner). Das von uv verwaltete Python und der Tool-Ordner von uv werden nur entfernt, wenn der Installer uv selbst eingerichtet hat und `uv tool list` erfolgreich meldet, dass keine anderen uv-Tools mehr installiert sind. **Die Ordner, die Bilder, die Konfiguration und die Log-Dateien werden nie gelöscht.** Hat der Installer uv eingerichtet, wird außerdem der Download-Zwischenspeicher von uv geleert. Manuell: `rffilmlab service uninstall`, dann `uv tool uninstall real-fast-filmlab`.

## Ordner und täglicher Gebrauch

Das Programm arbeitet mit vier Ordnern, die einmal in der Konfiguration festgelegt werden (die Namen sind frei wählbar; hier: `Negative Farbe`, `Negative SW`, `Fotos`, `Archiv`). Es gibt zwei Eingänge, und der Ordner legt fest, wie die Scans darin entwickelt werden; aus dem Bild wird das nicht erraten:

| Ordner | Schlüssel | Zweck |
|--------|-----------|-------|
| `Negative Farbe/` | `negative_dir` | Eingang für Farbnegative: hier RAW-Dateien hineinlegen; immer als Farbe entwickelt |
| `Negative SW/` | `negative_bw_dir` | Eingang für Schwarzweiß-Negative: hier RAW-Dateien hineinlegen; immer als Schwarzweiß entwickelt |
| `Fotos/` | `photos_dir` | Ergebnisse beider Eingänge: `<name>.dng`, `<name>.tif`, `<name>.jpg` |
| `Archiv/` | `archive_dir` | Originale beider Eingänge nach erfolgreicher Verarbeitung |

Täglicher Gebrauch:

1. Die RAW-Dateien eines Films in den passenden Eingangsordner kopieren (`Negative Farbe/` oder `Negative SW/`) – am besten den ganzen Film auf einmal, weil Bilder desselben Films aufeinander abgestimmt werden.
2. Verarbeitung starten (Programm „Negative entwickeln“, `rffilmlab run` oder gar nichts, wenn der Hintergrunddienst läuft).
3. Die Bilder erscheinen in `Fotos/`, die Originale wandern nach `Archiv/`.
4. Ist eine Datei selbst fehlerhaft (unlesbares oder beschädigtes RAW, Analyse gescheitert), wandert sie in den Unterordner `_Fehler/` ihres Eingangsordners; daneben liegt eine `.txt`-Datei mit dem Grund in einfachen Worten. Vorhandene Text- und Begleitdateien werden nie überschrieben; ist der Name belegt, bekommt die neue Datei die Endung `_2`, `_3` … im Namen. Liegt der Grund woanders (Speicher voll, keine Berechtigung, Laufwerk getrennt, zu wenig Arbeitsspeicher), bleibt die Datei im Eingangsordner, und eine Meldung nennt den Grund.
5. Um ein Bild neu zu erzeugen (z. B. nach einer Änderung der Konfiguration), das RAW aus `Archiv/` zurück in den Eingangsordner schieben. Die Ausgaben erhalten die nächste freie Nummer. Bestehende Dateien bleiben erhalten.

**Farbe oder Schwarzweiß.** Was in `Negative Farbe/` liegt, wird immer als Farbe entwickelt, was in `Negative SW/` liegt, immer als Schwarzweiß (alle Formate mit drei gleichen RGB-Kanälen), wie auch immer das Bild aussieht. `Fotos/` und `Archiv/` sind für beide Eingänge dieselben; jeder Eingangsordner hat seinen eigenen Unterordner `_Fehler/`, und seine Bilder werden nur untereinander abgestimmt. Passt ein Bild sichtbar nicht zu seinem Ordner, trägt es im Kontaktabzug den Hinweis „sieht farbig aus“ (in `Negative SW/`) oder „sieht schwarzweiß aus“ (in `Negative Farbe/`); entwickelt wird es trotzdem, wie der Ordner es sagt (Schritt 2.16). Liegt ein Film im falschen Ordner: die RAW-Dateien aus `Archiv/` in den richtigen schieben. Fehlt `negative_bw_dir` in der Konfiguration, gibt es nur den Eingang für Farbnegative.

**Zuschnitt von Hand vorgeben.** Im Regelfall findet das Programm das Bildfeld selbst. Für schlecht fotografiertes Material lässt sich der Zuschnitt vorher in Lightroom oder Camera Raw setzen; das Programm übernimmt ihn samt Drehung statt der eigenen Bildsuche (Schritt 2.2a). Bei einem DNG steht er in der Datei, bei jedem anderen RAW in der Begleitdatei `<name>.xmp`, die mit dem RAW in den Eingangsordner gehört. Lightroom schreibt den Zuschnitt erst mit „Metadaten in Datei speichern“ in die Datei oder die Begleitdatei; vorher steht er nur im Katalog. Die Begleitdatei wandert mit dem RAW nach `Archiv/` (bei einem Fehler nach `_Fehler/`). Kontaktabzug und Log nennen bei solchen Bildern „Zuschnitt aus Datei übernommen“; orange markiert wird ein solches Bild im Kontaktabzug nicht.

### Programm „Negative entwickeln“

So findet man es: unter macOS im Ordner „Programme“ des eigenen Benutzerordners (im Finder: Gehe zu › Benutzerordner › Programme), außerdem über Launchpad oder Spotlight („Negative entwickeln“ eintippen); unter Windows im Startmenü, unter Linux im Anwendungsmenü.

Ein Klick verarbeitet beide Eingangsordner einmal, zuerst `Negative Farbe/`, dann `Negative SW/`. Zu Beginn erscheint kurz der Hinweis „Negative werden entwickelt …“ (verschwindet von selbst), danach meldet ein kleines Fenster mit „OK“ das Ergebnis:

| Meldung | Bedeutung |
|---------|-----------|
| „12 Fotos fertig.“ | Alles umgewandelt |
| „12 Fotos fertig, 1 Fehler – Details im Unterordner „_Fehler“ des Eingangsordners.“ | Eine Datei ging nicht; der Grund steht im Unterordner `_Fehler/` des Eingangsordners, in dem sie lag |
| „Keine neuen Negative gefunden.“ | Die Eingangsordner enthielten keine RAW-Dateien |
| „Wird gerade im Hintergrund verarbeitet.“ | Der Dienst (oder ein anderer Lauf) arbeitet gerade; die Dateien werden von ihm erledigt |
| „Die Negative konnten nicht entwickelt werden.“ | Mit dem Grund darunter, z. B. „Ordner nicht erreichbar: … – ist das Laufwerk angeschlossen?“, „Kein Speicherplatz mehr frei. Verarbeitung angehalten: …“ oder eine fehlerhafte Konfiguration |

Darunter stehen nur bei Bedarf weitere Zeilen: je ein Problem der [Selbstprüfung](#selbstprüfung) (z. B. „Wenig Speicherplatz frei: 1,5 GB …“) und, wenn es eine neue Version gibt, „Neue Version X verfügbar – siehe Update-Abschnitt auf der Projektseite.“ Dann hat das Fenster einen zweiten Knopf „Projektseite öffnen“, der den Abschnitt [Update](#update) dieser Seite im Browser öffnet (Windows: Knöpfe „Ja“/„Nein“ auf die Frage „Projektseite öffnen?“; Linux ohne zenity und kdialog: die Adresse steht in der Meldung).

Die Verarbeitung kann bei einem ganzen Film einige Minuten dauern; die Ergebnismeldung erscheint erst danach. Ein zweites Programm oder einen zweiten Knopf für die Prüfung gibt es nicht. Das Programm führt `rffilmlab -Q run --summary` aus (der Pfad zu `rffilmlab` und unter macOS und Linux der `PATH` werden bei der Installation eingetragen). Umsetzung: macOS `~/Applications/Negative entwickeln.app` mit einem Shell-Skript und AppleScript-Dialog; Windows `Negative entwickeln.lnk` im Startmenü, das `negative-entwickeln.vbs` im Programmdatenordner mit `wscript.exe` startet; Linux `negative-entwickeln.desktop`, das `negative-entwickeln.sh` im Programmdatenordner startet und das Ergebnis mit zenity, kdialog oder notify-send zeigt (je nachdem, was vorhanden ist; den Hinweis zu Beginn nur mit notify-send).

### Ohne Terminal: Doppelklick-Starter

`scripts/rffilmlab.command` (macOS) und `scripts/rffilmlab.bat` (Windows) verarbeiten beide Eingangsordner einmal und lassen das Fenster offen, bis die Eingabetaste (macOS) bzw. eine beliebige Taste (Windows) gedrückt wird; nach einem Fehler steht dort „Es gab ein Problem – siehe oben.“ Die Datei aus dem Repository z. B. auf den Schreibtisch kopieren. Ein Start, während der Hintergrunddienst arbeitet, ist unschädlich: Eine Sperre je Eingangsordner verhindert doppelte Verarbeitung, und der Starter meldet „Der Dienst verarbeitet gerade – bitte später erneut versuchen.“

### Hintergrunddienst

Der Dienst beobachtet beide Eingangsordner (`Negative Farbe/` und `Negative SW/`), wartet, bis das Kopieren abgeschlossen ist, und verarbeitet die Dateien dann selbstständig, jeden Ordner in eigenen Läufen. Er startet bei jeder Anmeldung. Am Ende jedes Laufs zeigt eine Desktop-Mitteilung „N Fotos fertig, M Fehler“, bei Fehlern mit dem Ort der Gründe („… – Details in Negative Farbe/_Fehler“, der Eingangsordner des Laufs), bei Problemen mit einem Ordner mit dem Grund. Ist ein Ordner nicht erreichbar (z. B. externes Laufwerk getrennt), meldet der Dienst das einmal (Log und Mitteilung) und versucht es still weiter, bis der Ordner wieder da ist. Scheitert ein Lauf aus einem unvorhergesehenen Grund, meldet er auch das einmal („Unerwarteter Fehler bei der automatischen Verarbeitung – die Negative bleiben liegen, der nächste Versuch folgt von selbst. Bleibt es dabei, hilft das Protokoll weiter.“), schreibt die Einzelheiten ins Log und versucht es weiter. Hat ein voller Datenträger einen Lauf angehalten, startet der Dienst keinen neuen Lauf, bis auf dem Laufwerk von `Fotos/` mindestens 1 GB mehr frei ist als beim Anhalten oder 10 Minuten vergangen sind (neue Dateien in beiden Eingangsordnern warten so lange). Danach versucht er die übrigen Negative automatisch erneut; die Mitteilung sagt das dazu („Sobald wieder Platz frei ist, geht es von selbst weiter.“). Vor jedem Lauf prüft er sich still selbst ([Selbstprüfung](#selbstprüfung)); jedes Problem erscheint als eine Mitteilung, und erst wieder, wenn es sich geändert hat oder verschwunden und zurückgekehrt ist. Eine neue Version meldet er einmal mit „Neue Version X verfügbar – siehe Update-Abschnitt auf der Projektseite“. Es läuft immer nur ein Dienst je Benutzer; ein zweiter Start endet sofort. Wird der Dienst vom System beendet (Abmeldung, Update unter macOS und Linux), bringt er die Dateien in Arbeit noch zu Ende und beginnt keine weitere; dafür lässt ihm das System bis zu 5 Minuten (`ExitTimeOut` bei launchd, `TimeoutStopSec` bei systemd).

**Der Dienst folgt dem Schalter `service`.** Jeder Lauf („Negative entwickeln“, `rffilmlab run`) und jeder Lauf des Installers gleicht ihn ab: `service = true` und kein Dienst eingerichtet – einrichten und starten; `service = false` und ein Dienst eingerichtet – entfernen. Ist er schon so, wie der Schalter sagt, wird nichts angefasst. Das gilt nur für Läufe mit der normalen Konfigurationsdatei (der Dienst benutzt immer diese); ein Lauf mit `--config ANDERE.toml` ändert und prüft den Dienst nicht. Der Dienst selbst liest die Konfiguration vor jedem seiner Läufe neu: Geänderte Schalter gelten ab seinem nächsten Lauf; geänderte Ordner erst nach einem Neustart des Dienstes (z. B. nach der nächsten Anmeldung), was er einmal meldet („Die geänderten Ordner gelten erst nach einem Neustart des Dienstes – bis dahin arbeitet er mit den bisherigen Ordnern weiter.“); ist die Datei fehlerhaft, arbeitet er mit den zuletzt gültigen Einstellungen weiter und meldet das einmal; ist sie schon beim Start des Dienstes fehlerhaft, meldet er das einmal („Konfiguration fehlerhaft – die automatische Verarbeitung wartet auf die Korrektur: …“) und beginnt, sobald die Datei korrigiert ist. Unter Windows endet ein laufender Dienst nach `service = false` nach seinem aktuellen Lauf. Die Befehle unten wirken sofort; beim nächsten Lauf gilt aber wieder der Schalter. Dauerhaft ausschalten: `service = false` setzen oder mit `--ohne-dienst` installieren.

```bash
rffilmlab service install
```

```bash
rffilmlab service status
```

```bash
rffilmlab service uninstall
```

Umsetzung: macOS LaunchAgent `~/Library/LaunchAgents/io.github.jcmx9.rffilmlab.plist` (nach einem Absturz neu gestartet), Windows `rffilmlab.vbs` im Autostart-Ordner (keine Administratorrechte nötig), Linux systemd-User-Unit `~/.config/systemd/user/rffilmlab.service` (`Restart=on-failure`). Der Dienst führt `rffilmlab -Q watch` aus; der `PATH` zum Zeitpunkt der Installation wird übernommen, damit exiftool gefunden wird.

### Selbstprüfung

Vor jedem Lauf („Negative entwickeln“, `rffilmlab run`) und vor jedem Lauf des Dienstes prüft das Programm still:

| Prüfung | Meldung nur bei einem Problem |
|---------|-------------------------------|
| Die vier Ordner sind erreichbar und beschreibbar | „Ordner nicht erreichbar – ist das Laufwerk angeschlossen? (…)“ oder „Keine Berechtigung für den Ordner: …“; ein Lauf startet dann nicht (der Dienst meldet Ordnerprobleme selbst, siehe oben) |
| Freier Speicher auf den Laufwerken der Eingangsordner und von `Fotos/` mindestens 2 GiB (etwa 2,1 GB; die Meldung nennt GB wie Finder und Explorer) | „Wenig Speicherplatz frei: 1,5 GB auf dem Laufwerk mit dem Ordner „Fotos“.“ |
| exiftool wird gefunden | „exiftool wurde nicht gefunden – nur verfügbare Basisdaten der Kamera.“ |
| Neue Dateien in `_Fehler/` eines Eingangsordners seit der letzten Prüfung | „1 neue Datei in Negative SW/_Fehler – der Grund steht jeweils in der .txt-Datei daneben.“ (je Eingangsordner eine Meldung) |
| Der Hintergrunddienst entspricht dem Schalter `service` | „Der Hintergrunddienst ist nicht eingerichtet, obwohl „service = true“ eingestellt ist.“ (oder umgekehrt) |

Ist alles in Ordnung, erscheint nichts. Probleme stehen bei „Negative entwickeln“ als zusätzliche Zeilen im Ergebnisfenster, bei `rffilmlab run` in der Konsole, beim Dienst als je eine Mitteilung (nicht bei jedem Lauf wiederholt, solange sich nichts ändert), und immer im Log. Welche Dateien in `_Fehler/` schon gemeldet sind, merkt sich das Programm einmal für alle Läufe und den Dienst gemeinsam (Datei `selfcheck.json` im Programmdatenordner): Eine Datei wird nur einmal gemeldet – im Ergebnis des Laufs, der sie dorthin gelegt hat, oder von der nächsten Selbstprüfung –, nicht noch einmal vom Dienst oder von „Negative entwickeln“. Lässt sich ein `_Fehler/` nicht lesen, bleibt dieser Vermerk unverändert.

### Hinweis auf neue Versionen

Mit `update_check = true` fragt das Programm höchstens einmal in 7 Tagen (vor einem Lauf oder einem Lauf des Dienstes) bei GitHub nach der neuesten Version. Gesendet wird genau eine HTTPS-Anfrage an `https://api.github.com/repos/jcmx9/real-fast-filmlab/releases/latest` (mit der Kennung `real-fast-filmlab/<Version>`), sonst nichts – keine Dateinamen, Bilder oder Einstellungen. Wie bei jeder Webseite sieht GitHub dabei die IP-Adresse. Wartezeit höchstens 5 Sekunden; ohne Internet oder bei einem Fehler passiert nichts (der nächste Versuch nach 7 Tagen). Ist die Version auf GitHub neuer als die installierte, meldet es das einmal je neuer Version:

- „Negative entwickeln“: eine Zeile im Ergebnisfenster und der Knopf „Projektseite öffnen“, der den Abschnitt [Update](#update) im Browser öffnet,
- Dienst: eine Mitteilung „Neue Version X verfügbar – siehe Update-Abschnitt auf der Projektseite“,
- `rffilmlab run`: eine Zeile mit der Adresse.

Das Programm aktualisiert sich nie selbst; das Update startet man mit dem Befehl unter [Update](#update). `update_check = false` schaltet die Anfrage ganz ab. Eine Version gilt erst als gemeldet, wenn der Hinweis angezeigt wurde: Ein stiller Lauf (`-Q` ohne `--summary`) und ein Dienst mit `notify = false` verbrauchen ihn nicht. Der Zeitpunkt der letzten Anfrage und die gemeldeten Versionen stehen in `update-check.json` im Programmdatenordner.

## Konfiguration

### Ort der Konfigurationsdatei

| System | Pfad |
|--------|------|
| macOS | `~/Library/Application Support/real-fast-filmlab/config.toml` |
| Linux | `~/.config/real-fast-filmlab/config.toml` |
| Windows | `%LOCALAPPDATA%\real-fast-filmlab\config.toml` |

Eine andere Datei lässt sich mit `--config PATH` angeben. Fehlt die Datei oder ist ein Ordner nicht gesetzt, nennt das Programm den fehlenden Schlüssel und den erwarteten Pfad der Datei. Unbekannte Schlüssel sind ein Fehler (Schutz vor Tippfehlern; Ausnahmen: `verbosity`, `flatfield` und `jpeg_sharpen` werden ignoriert), ebenso Werte der falschen Art: Schalter sind `true` oder `false` (nicht `"no"` oder `1`), Zahlen stehen ohne Anführungszeichen und sind endlich (kein `inf`), Ordner und Dateien sind vollständige Pfade (ab `/` oder `~`, unter Windows ab `C:\`), weil der Hintergrunddienst keinen eigenen Ordner hat, von dem aus er zählen könnte. Die Meldung nennt den Schlüssel und was erlaubt ist.

### Beispiel

`rffilmlab config init` (und damit der Installer) schreibt jeden Schlüssel mit seinem Wert und einem kurzen Kommentar, gruppiert wie unten; wer etwas ändern will, ersetzt nur einen Wert, z. B. `true` durch `false`. Ein Ausschnitt:

```toml
# Ordner
negative_dir = "~/Film/Negative Farbe"  # Eingang Farbnegative: hier RAW-Dateien hineinlegen
negative_bw_dir = "~/Film/Negative SW"  # Eingang Schwarzweiß-Negative
photos_dir = "~/Film/Fotos"             # fertige Bilder
archive_dir = "~/Film/Archiv"           # Originale nach der Verarbeitung

# Ausgaben (mindestens ein Bildformat aktivieren)
dng = true                  # DNG schreiben
tiff = true                 # TIFF schreiben
jpeg = true                 # JPEG schreiben
contact_sheet = true        # nach jedem Lauf ein Kontaktabzug in „Fotos“
dng_finder_preview = false  # true für Finder und Quick Look, begrenzt auf 0 bis 1
jpeg_quality = 95           # JPEG-Qualität, 1 bis 100
grain_reduction = 0.0       # Kornreduzierung für TIFF und JPEG, 0 = aus bis 1
sharpening = 0.0            # Nachschärfung für TIFF und JPEG, 0 = aus bis 1

# Bildwirkung
exposure_compensation = 1.0       # Belichtung ausgleichen, 0 = aus bis 1 = moderat
dng_exposure_compensation = true  # Belichtung auch im DNG ausgleichen
contrast = 0.3              # Grundkontrast, 0 = aus
saturation = 1.0            # Grundsättigung, 1 = unverändert

# Ausrichtung
perspective = false         # Perspektive bei vier sicheren Bildkanten korrigieren
rotate = 0                  # 0, 90, 180 oder 270 (im Uhrzeigersinn)
mirror = false              # true: von der Schichtseite fotografiert

# Dienst und Betrieb
service = true              # Hintergrunddienst: neue Negative automatisch umwandeln
update_check = true         # höchstens einmal pro Woche nach neuer Version sehen
```

Eine Konfiguration, der Schlüssel fehlen, ergänzt `rffilmlab config init` (auch bei jedem Lauf des Installers) am Ende der Datei um diese Schlüssel, jeweils mit dem Wert, der bisher galt (Standardwert oder aus anderen Schlüsseln abgeleitet, z. B. `holder_min` aus `holder_delta`; ein fehlendes `service` mit dem aktuellen Zustand des Dienstes, damit ein Update einen entfernten Dienst nicht zurückbringt; ein fehlendes `negative_bw_dir` mit dem Ordner `Negative SW` neben dem Eingangsordner für Farbnegative, den die Datei nennt, oder mit dem Pfad aus `--negative-bw`); vorhandene Zeilen und Werte bleiben unverändert. Eine fehlerhafte Konfiguration wird nicht angefasst.

`~` steht für den Benutzerordner. Die vier Ordner müssen verschieden sein („negative_dir, negative_bw_dir, archive_dir und photos_dir müssen verschiedene Ordner sein“). Ein fehlender Ordner wird bei der Verarbeitung nur angelegt, wenn der Ordner darüber existiert; sonst (z. B. Laufwerk nicht angeschlossen) meldet das Programm „Ordner nicht erreichbar“, statt die Ordner auf der Systemfestplatte anzulegen. `rffilmlab config init` legt die Ordner samt fehlender übergeordneter Ordner an.

### Alle Schlüssel

Jeder Schlüssel ist optional, außer `negative_dir`, `photos_dir` und `archive_dir` (ein fehlender gilt mit seinem Standardwert; ohne `negative_bw_dir` gibt es nur den Eingang für Farbnegative). Die Schalter `dng`, `tiff`, `jpeg`, `contact_sheet`, `service` und `update_check` stehen in einer neuen Konfiguration alle auf `true`. Typen: `path` = Text in Anführungszeichen, `bool` = `true`/`false`, `int`/`float` = Zahl.

#### Ordner

| Schlüssel | Typ | Standard | Erlaubt | Wirkung |
|-----------|-----|----------|---------|---------|
| `negative_dir` | path | – (Pflicht) | vorhandener Ordner oder einer, dessen übergeordneter Ordner existiert | Eingang für Farbnegative: Jede RAW-Datei darin wird als Farbe entwickelt (Gradation `gamma_color`); nur Dateien direkt darin werden verarbeitet |
| `negative_bw_dir` | path | leer (kein Eingang für Schwarzweiß) | wie `negative_dir`; verschieden von den anderen drei | Eingang für Schwarzweiß-Negative: Jede RAW-Datei darin wird als Schwarzweiß entwickelt (Gradation `gamma_bw`), ohne Dia-Prüfung; nur Dateien direkt darin werden verarbeitet. `config init` trägt den Schlüssel ein und legt den Ordner an |
| `photos_dir` | path | – (Pflicht) | verschieden von den anderen Ordnern | Ausgabeordner für DNG, TIFF, JPEG beider Eingänge |
| `archive_dir` | path | – (Pflicht) | verschieden von den anderen Ordnern | Originale beider Eingänge werden nach Erfolg hierher verschoben |

#### Ausgaben

| Schlüssel | Typ | Standard | Erlaubt | Wirkung |
|-----------|-----|----------|---------|---------|
| `dng` | bool | `true` | `true`, `false` | DNG schreiben |
| `tiff` | bool | `true` | `true`, `false` | TIFF schreiben |
| `jpeg` | bool | `true` | `true`, `false` | JPEG schreiben |
| `contact_sheet` | bool | `true` | `true`, `false` | Nach einem Lauf mit neuen Bildern einen [Kontaktabzug](#kontaktabzug) in `Fotos/` schreiben |
| `dng_finder_preview` | bool | `false` | `true`, `false` | `false`: float16-DNG mit Deflate (kleiner), unbegrenzt: behält Werte über dem Weißpunkt und unter dem Schwarzpunkt. `true`: unkomprimiertes uint16-DNG, das Finder und Quick Look unter macOS anzeigen (größer), auf 0–1 begrenzt. Beide enthalten die Korrektur (Abschnitt 5) |
| `jpeg_quality` | int | `95` | 1–100 | JPEG-Qualität |
| `grain_reduction` | float | 0.0 | 0–1 | Korn in TIFF und JPEG reduzieren. 0 erhält das Korn. |
| `sharpening` | float | 0.0 | 0–1 | TIFF und JPEG nachschärfen. 0 lässt die Schärfe unverändert. |

#### Bildwirkung

| Schlüssel | Typ | Standard | Erlaubt | Wirkung |
|-----------|-----|----------|---------|---------|
| `exposure_compensation` | float | `1.0` | 0–1 | `0` erhält die Lichtstimmung, `1` mildert leichte Fehlbelichtungen. Zwischenwerte ändern die Stärke stufenlos. |
| `dng_exposure_compensation` | bool | `true` | `true`, `false` | Bei `false` bleibt die Belichtung im DNG samt Vorschau unverändert. TIFF und JPEG folgen weiter der gewählten Stärke. |
| `contrast` | float | `0.30` | 0–0,8 | Grundkontrast jedes Bildes (Abschnitt 5). `0` schaltet den Grundkontrast ab. |
| `saturation` | float | `1.0` | 1–1,6 | Grundsättigung jedes Farbbildes (Abschnitt 5). `1` erhält die Grundsättigung. |

#### Ausrichtung

| Schlüssel | Typ | Standard | Erlaubt | Wirkung |
|-----------|-----|----------|---------|---------|
| `rotate` | int | `0` | `0`, `90`, `180`, `270` | Im Uhrzeigersinn drehen (je Scan-Aufbau, gilt für alle Dateien). Ausgangslage ist das Bild, wie der Sensor es aufgenommen hat; die Lage-Markierung der Kamera wird nicht ausgewertet (Schritt 2.1) |
| `perspective` | bool | `false` | `true`, `false` | Perspektive bei eindeutig gemessenen vier Kanten korrigieren (Schritt 2.12a) |
| `mirror` | bool | `false` | `true`, `false` | Horizontal spiegeln, vor dem Drehen (Film von der Schichtseite fotografiert) |

#### Korrektur

Die drei Formate gehen vom selben neutralisierten Positiv aus. Kontrast und Sättigung gelten für alle. Die Belichtung wird standardmäßig auch im DNG ausgeglichen. Mit `dng_exposure_compensation = false` bleibt sie dort unverändert. Kornreduzierung und Nachschärfung gelten ausschließlich für TIFF und JPEG. Das float16-DNG bewahrt auch Werte außerhalb von 0 bis 1. Sein Profil verlangt eine lineare Tonkurve ohne automatischen Schwarzabzug. TIFF enthält die fertigen Tonwerte in ProPhoto RGB, JPEG in sRGB.

#### Dienst und Betrieb

| Schlüssel | Typ | Standard | Erlaubt | Wirkung |
|-----------|-----|----------|---------|---------|
| `service` | bool | `true` | `true`, `false` | Hintergrunddienst: `true` = eingerichtet, `false` = nicht eingerichtet; jeder Lauf und der Installer gleichen ihn ab |
| `update_check` | bool | `true` | `true`, `false` | Höchstens einmal in 7 Tagen nach einer neuen Version sehen ([Hinweis auf neue Versionen](#hinweis-auf-neue-versionen)) |
| `notify` | bool | `true` | `true`, `false` | Desktop-Mitteilung mit dem Ergebnis jedes Laufs (nicht bei „Negative entwickeln“, das sein eigenes Fenster zeigt); beim Dienst auch Probleme der Selbstprüfung und eine neue Version |
| `slide_reject` | bool | `true` | `true`, `false` | Ein Scan im Eingang für Farbnegative, der nach einem Dia aussieht, wird nicht entwickelt und landet in `_Fehler/`; `false`: Er wird als Negativ entwickelt und nur gekennzeichnet (Kontaktabzug „Dia?“, Hinweis des Laufs; Schritt 2.16) |
| `parallel_jobs` | int | `0` | ≥ 0 | Gleichzeitig verarbeitete Dateien; `0` = automatisch: min(CPU-Kerne, ⌊halber Arbeitsspeicher / 4 GiB⌋, Anzahl Dateien), mindestens 1. Der Kommentar in der Datei nennt den automatischen Wert des Rechners, auf dem `config init` sie geschrieben hat |
| `settle_seconds` | float | `5.0` | > 0 | So lange müssen die Dateien unverändert sein, bevor ein Lauf startet (ein einzelner Lauf wartet nur, wenn noch kopiert wird); im Watch-Modus auch die Wartezeit vor einem neuen Versuch (begrenzt auf 5–60 s) |
| `exiftool_path` | path | leer | Pfad zum Programm | Gesetzt: nur dieses Programm (gibt es die Datei nicht, ohne exiftool). Leer: `exiftool` im `PATH`, sonst die Kopie des Installers im Programmdatenordner |

Die Ausgabemenge wird nur auf der Kommandozeile gewählt (`-Q`, `-v`, `-vv`); ein Schlüssel `verbosity` in der Datei wird ignoriert. Ebenso bleiben `flatfield` und `jpeg_sharpen` ohne Wirkung und ohne Meldung: FilmLab gleicht die Ausleuchtung des Scans nicht aus, und die Nachschärfung stellt `sharpening` ein. Die drei Zeilen können gelöscht werden; jeder andere unbekannte Schlüssel ist ein Fehler.

#### Experten-Schwellen

Nur nötig, wenn die Erkennung bei ungewöhnlichem Material scheitert. Namen wie im Code (`AnalyzerSettings`, `RollSettings`); die Schritte sind unter [Verarbeitung Schritt für Schritt](#verarbeitung-schritt-für-schritt) erklärt.

Ein Update lässt geänderte Werte stehen. `rffilmlab config init --negative … --photos … --archive … --expert-reset` setzt alle Experten-Schwellen auf ihren Standard zurück; alle anderen Schlüssel bleiben unverändert.

| Schlüssel | Typ | Standard | Erlaubt | Wirkung |
|-----------|-----|----------|---------|---------|
| `crop_inset` | float | `0.01` | 0–0,1 | Höchstens dieser Anteil je Seite wird bei geschätzten Rändern abgeschnitten. Bei 0 entfällt der Ersatzbeschnitt. Er gilt nur, wenn höchstens eine Kante gemessen ist. Sonst legen die gemessenen Kanten den Ausschnitt fest. |
| `measure_inset` | float | `0.10` | 0–0,25 | Inneres Messfenster: Anteil von Höhe/Breite des Zuschnitts, der je Seite ausgelassen wird (0,10 = innere 80 %) |
| `holder_delta` | float | `1.8` | > 0 | Filmmaske: Dichte über der klarsten Basis, bis zu der ein Pixel als Film zählt |
| `holder_min` | float | `1.0` | ≥ 0,3 | Durchscheinender Halter: Mindestdichte über der klarsten Basis, ab der ein Randstreifen als Halter gelten kann (Schritt 4). Wirksam ist max(0,3; min(`holder_min`; `holder_delta`)): Wer `holder_delta` senkt, muss `holder_min` nicht mitändern |
| `gap_delta` | float | `0.10` | > 0 | Strenges Basis-Pixel (Steg zwischen Bildern): Dichtegrenze über der Basis |
| `gap_std` | float | `0.03` | > 0 | Strenges Basis-Pixel: Grenze der lokalen Standardabweichung |
| `loose_delta` | float | `0.15` | > 0 | Lockeres Basis-Pixel (Randbeschnitt): Dichtegrenze über der Basis |
| `loose_std` | float | `0.08` | > 0 | Lockeres Basis-Pixel: Grenze der lokalen Standardabweichung |
| `aspect_tol` | float | `0.08` | > 0 und < 1 | Auf ein Filmformat einrasten, wenn das Seitenverhältnis um weniger als diesen Anteil abweicht |
| `min_skew_deg` | float | `0.2` | 0–45 | Kleinster Schräglagenwinkel, der korrigiert wird (Grad) |
| `max_skew_deg` | float | `5.0` | 0–45 | Größter Schräglagenwinkel, der korrigiert wird (Grad) |
| `dmin_percentile` | float | `0.2` | 0–100 | Perzentil der übereinstimmenden Dichteproben direkt an der Bildkante für die Filmbasis `d_min` |
| `white_percentile` | float | `99.5` | > 0 und ≤ 100 | Perzentil (in %) der Dichte im inneren Fenster, das als Weißpunkt gilt |
| `edge_white` | float | `0.10` | 0–0,5 | Weißpunkt: So viel Dichte dürfen helle Bildteile nahe am Bildrand ihn höchstens anheben (Schritt 2.15); `0` = nur das innere Fenster zählt |
| `bw_threshold` | float | `0.03` | > 0 | Grenze der Hinweise „sieht farbig aus“ und „sieht schwarzweiß aus“ im Kontaktabzug: Kanalabweichung (99,9-%-Perzentil; Schritt 2.16). Ein Bild im Eingang für Farbnegative, das unter ihr bleibt, gilt zudem nie als Dia. Wie entwickelt wird, legt allein der Eingangsordner fest |
| `slide_range` | float | `1.7` | 0–5 | Dia-Prüfung: Ein farbiges Bild, dessen Dichteumfang in Rot diesen Wert erreicht, gilt als Dia; `0` schaltet die Prüfung ab (Schritt 2.16) |
| `slide_mask` | float | `0.25` | 0–2 | Dia-Prüfung: Bis 0,3 unter `slide_range` gilt ein Bild als unsicher, wenn seine Filmbasis in Blau um weniger als diesen Wert dichter ist als in Rot (keine Orangemaske); `0`: nie unsicher (Schritt 2.16) |
| `gamma_color` | float | `0.6` | > 0 | Gradation von Farbfilm bei der Umrechnung in lineares Licht |
| `gamma_bw` | float | `0.65` | > 0 | Gradation von Schwarzweißfilm |
| `hue_tol` | float | `0.06` | > 0 | Rollen-Gruppierung: größter Abstand des Farbtons der Filmbasis |
| `highkey_delta` | float | `0.10` | ≥ 0 | Mindestanhebung der Filmbasis je Kanal für helle Motive. Für unscharfe Stege gilt Schritt 3.2. |
| `uniform_ratio` | float | `2.0` | ≥ 1 | High-Key-Fallback: größte Anhebung höchstens so viel mal die kleinste |
| `crossover_limit` | float | `0.10` | 0–0,5 | Farbübergangs-Korrektur: So weit darf ein Bild höchstens vom Wert seiner Rolle abweichen; `0` schaltet die Korrektur ab (Schritt 3.4) |
| `crossover_roll_limit` | float | `0.30` | 0–0,5 | Farbübergangs-Korrektur: Der Wert der Rolle ist höchstens so weit von 1 entfernt (Schritt 3.4) |
| `white_limit` | float | `0.10` | 0–0,5 | Farbe des Weißpunkts: So weit darf ein Bild höchstens von der Rolle abweichen (Schritt 3.5); `0` = jedes Bild behält seinen eigenen Weißpunkt |
| `white_check` | float | `0.75` | 0–1 | Prüfung der Weißpunkt-Farbe an den neutralen Flächen des Bildes: Dieser Anteil einer gefundenen Abweichung wird ausgeglichen (Schritt 3.5); `0` = keine Prüfung |

### Feste Werte (nicht konfigurierbar)

| Konstante | Wert | Modul | Bedeutung |
|-----------|------|-------|-----------|
| `PREVIEW_EDGE` | 1000 | `core/analyzer.py` | Analyse-Vorschau: Schrittweite n = max(1, ⌊lange Kante / 1000⌋) |
| `EDGE_BAND_FRACTION` | 0.6 | `core/analyzer.py` | Randbeschnitt: Spalte/Zeile entfernen, solange > 60 % lockere Basis-Pixel |
| `GAP_FRACTION` | 0.9 | `core/analyzer.py` | Steg: Spalte/Zeile mit > 90 % strengen Basis-Pixeln; Filmrand hinter einer weichen Filmkante: > 90 % lockere Basis-Pixel |
| `BAR_SPAN`, `BAR_FLOOR`, `BAR_SHARE` | 0.04, 0.30, 0.3 | `core/analyzer.py` | Schmaler Steg: Tal höchstens 4 % der längeren Seite des Filmkastens breit (zugleich die Nähe zu einem Ende), Boden höchstens 0,30 über der Basis, Tal auf > 30 % der Zeilen quer |
| `BAR_FIT`, `BAR_FAINT_DEPTH` | 0.5, 2.0 | `core/analyzer.py` | Steg im Bildfeld: Eine Lesart gewinnt mit höchstens der halben Abweichung der anderen; schwacher Steg: Tal ≥ 2 × `gap_delta` tief |
| `BAR_EXACT`, `BAR_SOLID` | 0.01, 0.95 | `core/analyzer.py` | Steg nahe einem Ende: Trifft das dort geschnittene Bildfeld sein Format auf 1 %, gilt es; darüber wird geprüft, ob der Steg eine Linie im Motiv ist. Bild vor dem Steg: Zeilen, die zu > 95 % Film sind |
| `GIVEN_MIN_SIDE`, `GIVEN_MAX_ANGLE`, `GIVEN_SLACK` | 0.02, 45°, 0.002 | `core/geometry.py` | Zuschnitt aus der Datei: brauchbar ab 2 % der Bildseite je Richtung, bis 45° Drehung, höchstens 0,2 % außerhalb des Bildes |
| `OUTSIDE_FRACTION` | 0.5 | `core/analyzer.py` | Weiche Filmkante: Spalte/Zeile des Filmkastens mit > 50 % außerhalb der Filmmaske zählt nicht zur Kante |
| `EDGE_FACTOR` | 2.5 | `core/analyzer.py` | Verankerte Kante: Kantenwert ≥ 2,5 × typischer Kantenwert |
| `EDGE_WINDOW` | 0.06 | `core/analyzer.py` | Suchfenster um ein Ende: ±6 % der Achsenlänge |
| `EDGE_BAND` | 0.04 | `core/analyzer.py` | Schräglage: Band je Kante, 4 % der längeren Seite des groben Rechtecks nach innen und außen |
| `COARSE_STEP`, `FINE_STEP` | 0.25°, 0.02° | `core/analyzer.py` | Schräglage: Schrittweite der groben und der feinen Suche |
| `MIN_GAIN` | 0.01 | `core/analyzer.py` | Schräglage: weniger als 1 % Gewinn gegenüber 0° = keine Kante, Umriss der Filmmaske gilt |
| `HOLDER_P10` | 0.8 | `core/analyzer.py` | Durchscheinender Halter: 10-%-Perzentil ≥ 0,8 × `holder_min` |
| `HOLDER_STEP` | 0.005 | `core/analyzer.py` | Durchscheinender Halter: basisartige Linie innerhalb max(2, 0,5 % der langen Kante) |
| `STRIP_FRAME_SHARE`, `STRIP_AREA_SLACK` | 0.005, 0.03 | `core/analyzer.py` | Durchscheinender Halter: Ein sicheres Bildfeld wird neu bestimmt, wenn mehr als 0,5 % seiner Fläche Halterstreifen sind; das neue darf darüber hinaus höchstens 3 % kleiner sein |
| `BORDER_MARGIN` | 0.02 | `core/analyzer.py` | Blankes Licht: Rand von 2 % der langen Kante je Seite für die erste Basis-Schätzung ausgelassen |
| `BARE_GAP` | 0.2 | `core/analyzer.py` | Blankes Licht: mehr als 0,2 unter der ersten Basis-Schätzung |
| `RIM_COVERAGE` | 0.8 | `core/analyzer.py` | Blankes Licht: klare Pixel entlang von mindestens 80 % jeder der vier Bildseiten sind der Filmrand eines Bildes, kein Licht |
| `BOX_PERCENTILE`, `LINE_FLAT`, `LINE_RANGE`, `LINE_SURE` | 0.05 %, 0.05, 1.0, 2 | `core/analyzer.py` | Licht neben dem Film: klarste Pixel für den Filmkasten (0,05-%-Perzentil); Pixel einer klaren Linie weichen höchstens 0,05 von ihrem Median ab; eine Linie mehr als 1,0 über den klarsten Pixeln ist keine Filmbasis; eine Linie mit Bild auf beiden Seiten zählt doppelt |
| `PATCH_DECILE`, `PATCH_BIN`, `PATCH_VALLEY` | 10 %, 0.02, 0.1 | `core/analyzer.py` | Blankes Licht in Flecken: klarste 10 % der Pixel, Dichte-Raster 0,02, Tal = Zellen mit höchstens 10 % der höchsten Zelle darunter |
| `PATCH_MIN_COUNT`, `PATCH_AREA_RATIO`, `PATCH_SPAN`, `PATCH_MIN_PIXELS` | 4, 4, 0.25, 9 | `core/analyzer.py` | Blankes Licht in Flecken: mindestens 4 Flecken, größter höchstens 4 × so groß wie der kleinste, keiner länger als 25 % der langen Kante, kleinere als 9 Pixel zählen nicht |
| `BW_PERCENTILE`, `BW_BLOCK`, `COLOUR_BLOCK`, `COLOUR_CLEAR` | 99.9, 4, 16, 2.0 | `core/analyzer.py` | Zeigt das Bild Farbe: Perzentil der Block-Abweichung; Blockgröße in Vorschau-Pixeln für „sieht schwarzweiß aus“ und für „sieht farbig aus“; „sieht farbig aus“ ab 2 × `bw_threshold` |
| `SLIDE_DOUBT` | 0.3 | `core/analyzer.py` | Dia-Prüfung: Breite des unsicheren Bereichs unter `slide_range` |
| `SLIDE_HINT_NAMES` | 3 | `service/batch.py` | Dia-Hinweis: so viele Dateinamen nennt er, die übrigen zählt er |
| `HOLDER_MIN_FLOOR` | 0.3 | `config.py` | Untergrenze von `holder_min` |
| `ASPECTS` | 1:1 = 1,00, 6x7 = 1,24, 6x4.5 = 1,35, 3:2 = 1,50 | `core/analyzer.py` | Filmformate zum Einrasten |
| `EDGE_DEPTH`, `MIN_RAYS` | 0.012, 12 | `core/film_base.py` | Reichweite der Randmessung und Mindestzahl übereinstimmender Proben |
| `FLAT_TOLERANCE`, `SHARP_STEP` | 0.02, 0.36 | `core/film_base.py` | Filmbasis am Rand: größte Dichteschwankung eines kurzen ebenen Stücks; Mindesthöhe des Übergangs ins Bild als Anteil der größten örtlichen Durchlässigkeit |
| `EDGE_SEARCH`, `MIN_SUPPORT`, `MARGIN` | 0.065, 0.55, 1 px | `core/boundaries.py` | Suchbereich, Mindestanteil bestätigter Messlinien und Sicherheitsabstand |
| `PART_SUPPORT`, `FORMAT_MATCH` | 1/3, 0.005 | `core/boundaries.py` | Teilweise sichtbare Kante: kleinerer Mindestanteil, wenn alle vier Kanten zusammen das Seitenverhältnis des Formats auf 0,5 % treffen |
| `MAX_SLOPE` | 0.14 | `core/boundaries.py` | Größte Neigung einer Bildkante gegenüber der Bildachse nach dem Geraderichten (etwa 8°) |
| `CROP_INSET` | 0.01 | `core/geometry.py` | Standardwert von `crop_inset` |
| `RIM_LINES`, `RIM_SHADOW` | 2, 2 | `core/analyzer.py` | Sicherheitsrand: zwei Zeilen des Vorschaubilds hinter dem klaren Rand werden mitgeschnitten (bei einer blieb an echten Scans ein Saum von etwa 6 Pixeln der vollen Auflösung); klarer Film, der weiter als 2 × `crop_inset` ins Bildfeld reicht, ist Schatten im Motiv und kein Rand |
| `MEASURE_INSET` | 0.10 | `core/geometry.py` | Standardwert von `measure_inset` |
| `EDGE_INSET` | 0.03 | `core/geometry.py` | Abstand der zusätzlichen Weißpunktmessung zum Rand. Bei vier bestätigten Grenzen genügen 1 % je Seite. |
| `PICTURE_INTERPOLATION` | Lanczos (8 × 8) | `core/geometry.py` | Entzerren des Bildes in voller Auflösung |
| `MAX_BALANCE_GAIN` | 16 | `fileio/raw_loader.py` | größte Anhebung eines Kanals für das Demosaicing |
| `EDGE_TOLERANCE`, `FIT_EDGE_FACTOR` | 2 px, 2.5 | `core/geometry.py` | Bildgröße der Rolle: Eine Kante darf 2 Vorschau-Pixel neben der erwarteten Stelle liegen; klare Kante = 2,5 × typischer Kantenwert |
| `FORMAT_EDGE_FACTOR` | 25 | `core/geometry.py` | Format der Rolle: Ein Bildfeld der Rolle, das in ein sicheres Bild anderen Formats hineinschneidet, braucht an jedem Ende eine starke Kante (25 × typischer Kantenwert) oder unbelichteten Film. In echten Bildern erreichen die stärksten 1 % der Kanten im Bildinhalt meist das 3- bis 23-Fache, die Kante eines Bildrands am Steg das 100-Fache |
| `MIN_SPREAD` | 0.05 | `core/converter.py` | Kleinster Dichteumfang je Kanal |
| `black_point(percentile)` | 0.5 | `core/converter.py` | Schwarzpunkt: 0,5-%-Perzentil der Luminanz |
| `EPS` | 1/65535 | `core/converter.py` | Kleinster Wert vor dem Logarithmus |
| `BASE_CONTRAST`, `BASE_SATURATION` | 0.30, 1.0 | `core/look.py` | Standardwerte von `contrast` und `saturation` |
| `LUMA` | 0.2126, 0.7152, 0.0722 | `core/look.py` | Gewichte von Rot, Grün und Blau für die Helligkeit |
| `BLEND_WIDTH` | 0.125 | `core/look.py` | Kontrastschutz: Breite des weichen Auslaufs jenseits der Kurvenmitte in sRGB-Einheiten |
| `MAX_TOTAL_CONTRAST`, `MAX_TOTAL_SATURATION` | 0.8, 1.6 | `core/look.py` | Obergrenzen für Grundwert plus Zugabe |
| `COLOR_STRENGTH`, `BW_STRENGTH` | 1.0, 0.5 | `core/look.py` | Stärke der Zugabe für Farbe und SW |
| `SPREAD_TARGET`, `MAX_CONTRAST` | 0.70, 0.35 | `core/look.py` | Kontrast-Zugabe (Gruppe) |
| `CHROMA_TARGET`, `SAT_GAIN`, `MAX_SATURATION`, `CHROMA_FULL` | 0.10, 1.5, 1.15, 0.5 | `core/look.py` | Sättigungs-Zugabe und Chroma-Gewichtung |
| `SAMPLE_STEP` | 4 | `core/look.py` | Look-Statistik auf jedem 4. Pixel |
| `MID_BAND`, `MIN_MID_PIXELS` | 0.05, 200 | `core/crossover.py` | Farbübergang: Mittelgrau-Pixel mit \|x_G − 0,5\| < 0,05; weniger als 200 im inneren Fenster: keine Messung |
| `MAX_MID_CHROMA` | 0.12 | `core/crossover.py` | Farbübergang: größter Abstand der Kanäle eines Mittelgrau-Pixels |
| `MID_CLIP` | 0.05–0.95 | `core/crossover.py` | Farbübergang: Mittelwerte vor dem Logarithmus auf diesen Bereich begrenzt |
| `ROLL_MIN_FRAMES`, `ROLL_AGREEMENT` | 3, 0.8 | `core/crossover.py` | Farbübergang je Rolle: mindestens 3 gemessene Farbbilder, davon ≥ 80 % je Kanal R und B auf derselben Seite des Grün-Medians |
| `ROLL_LIMIT` | 0.30 | `core/crossover.py` | Standardwert von `crossover_roll_limit` |
| `DARKEST`, `LEVELS`, `MIN_LEVELS`, `MIN_LEVEL_SHARE`, `MIN_PIXELS` | 0.25, 10, 3, 0.01, 200 | `core/white_check.py` | Prüfung des Weißpunkts: untere Grenze von x_G, Helligkeitsstufen, Mindestzahl der Stufen mit Stimme, Mindestanteil je Stufe, Mindestzahl der Pixel |
| `NEUTRAL_WIDTH` | 0.02 | `core/white_check.py` | Prüfung des Weißpunkts: Abstand von Neutral (Standardabweichung der Gewichtung), bis zu dem ein Pixel als fast neutral zählt |
| `RED_RAMP`, `BLUE_HIGH_RAMP`, `BLUE_LOW_RAMP` | 0.98–0.95, 1.04–1.02, 0.94–0.96 | `core/white_check.py` | Prüfung des Weißpunkts: Beginn und volle Wirkung der Korrektur |
| `ROLL_MIN_FRAMES`, `SIZE_TOLERANCE` | 3, 0.03 | `core/rolls.py` | Rollenwerte für Weißpunkt-Farbe und Bildgröße: mindestens 3 Bilder; Bildgrößen innerhalb von 3 % gelten als gleich |
| `FORMAT_MAJORITY`, `SIZE_NOTE_TOLERANCE` | 0.75, 0.06 | `core/rolls.py` | Format der Rolle: das Format von mindestens 75 % der sicheren Bilder einer Gruppe (kleinster Fall: 3 von 4). Gleiches Format, aber mehr als 6 % größer oder kleiner: Hinweis „Bildgröße anders als die Rolle“ (richtig zugeschnittene Bilder echter Rollen weichen bis 4,4 % vom Median ab; der kleinste Schritt zwischen zwei Formaten ist 8,9 %) |
| `BASE_TOO_DARK`, `BASE_CLIPPED` | 0.125, 0.98 | `core/rolls.py` | Hinweis zur Scan-Belichtung: Filmbasis unter einem Achtel bzw. an der Grenze des Sensorbereichs |
| `KEYSTONE_TOLERANCE` | 0.4° | `core/rolls.py` | Hinweis, wenn gegenüberliegende Bildkanten im Median des Laufs um mehr abweichen |
| `CLEARLY_CLOSER` | 0.5 | `core/rolls.py` | Filmgruppe: Ein Bild löst sich von einem Film, wenn ein weniger als halb so weit entferntes Nachbarbild diesem Film widerspricht |
| `BASE_LEVEL_TOLERANCE` | 0.10 | `core/rolls.py` | Filmgruppe: größter Unterschied der mittleren Basisdichte bei zwei gemessenen Rändern |
| `SAME_CORRELATION`, `SAME_DENSITY` | 0.96, 0.03 | `core/negatives.py` | Mehrere Scans eines Negativs: kleinste Korrelation der Dichtebilder und größter Median ihres Dichteunterschieds |
| `GREY`, `MAX_EV`, `COMPENSATION` | 0.18, 0.5, 0.4 | `core/exposure.py` | Belichtung: mittleres Grau, größte Korrektur in Blenden, ausgeglichener Anteil einer kleinen Abweichung |
| `SHADOW_JOIN` | 0.02 | `core/exposure.py` | Belichtung: Bis zu diesem linearen Wert setzt die Korrektur über Schwarz weich ein |
| `LIFT_AMOUNT`, `LIFT_SHOULDER`, `LIFT_TOE` | 0.2, 0.012, 0.0005 | `core/exposure.py` | Schattenkurve in linearem Licht: Höhe, Helligkeit des Auslaufs und weicher Beginn über Schwarz |
| `GRAIN_RANGE`, `SHARPEN_SIGMA`, `SHARPEN_AMOUNT` | 0.12, 1.0 px, 0.5 | `core/detail.py` | Grenze für lokale Glättung, Radius und maximale Verstärkung feiner Details |
| `CHUNK_ROWS` | 256 | `core/color.py` | Zeilen je Rechenblock, gleich in `core/look.py`, `core/exposure.py` und `core/detail.py`; begrenzt den Speicherbedarf |
| `SAMPLE_MAX_PIXELS` | 87 381 | `core/crossover.py` | Dichte-Stichprobe des inneren Fensters je Bild (höchstens 1 MiB) |
| `PREVIEW_LONG_EDGE` | 1024 | `service/render.py` | Lange Kante der im DNG eingebetteten Vorschau |
| `MEMORY_PER_WORKER` | 4 GiB | `system.py` | Arbeitsspeicher-Budget je parallelem Job |
| `STALE_TEMP_SECONDS` | 3600 | `service/batch.py` | Ab diesem Alter räumt Schritt 1.5 liegengebliebene Kopien in `Archiv/` auf |
| `NAME_ATTEMPTS` | 5 | `service/batch.py` | Ausgaben: so viele Namen werden versucht, wenn ein Name inzwischen vergeben wurde |
| `TEMP_NAME`, `ARCHIVE_TEMP_NAME` | `.<name>.tmp.<pid>.<zufall>` | `service/pending.py`, `service/batch.py` | Namensform dieser temporären Dateien (`Fotos/`, `Archiv/`). In `Fotos/` genügt der Name nicht zum Löschen (Schritt 1.5) |
| `TIMEOUT_SECONDS` | 300 | `fileio/exiftool.py` | Längste Laufzeit eines exiftool-Aufrufs |
| `RESCAN_SECONDS` | 60 | `service/watcher.py` | Watch-Modus: Ordner mindestens einmal pro Minute neu prüfen |
| `COPY_WAIT_SECONDS` | 600 | `service/settle.py` | Ruhephase: So lange hält eine Datei, die noch kopiert wird, die übrigen zurück |
| `STOP_TIMEOUT_SECONDS` | 300 | `service/daemon.py` | Dienst: Zeit, die das System dem Dienst zum Beenden lässt (macOS, Linux) |
| `MIN_BACKOFF`, `MAX_BACKOFF` | 5 s, 60 s | `service/watcher.py` | Watch-Modus: Grenzen der Wartezeit vor einem neuen Versuch |
| `DISK_FULL_PAUSE` | 600 s | `service/watcher.py` | Watch-Modus: längste Pause nach einem vollen Datenträger, solange nicht genug Platz frei wird |
| `DISK_FULL_RESUME_BYTES` | 1 GiB | `service/watcher.py` | Watch-Modus: so viel mehr freier Platz als beim Anhalten beendet die Pause vorzeitig |
| `FINDER_BUSY_DAY` | 24.01.1984 (±12 h) | `service/settle.py` | macOS: Erstellungsdatum, mit dem der Finder eine Datei während des Kopierens markiert |
| `LOW_SPACE_BYTES` | 2 GiB | `service/selfcheck.py` | Selbstprüfung: darunter Warnung „Wenig Speicherplatz frei“ |
| `CHECK_INTERVAL_SECONDS` | 7 Tage | `service/update.py` | Höchstens eine Anfrage nach neuer Version in diesem Abstand |
| `TIMEOUT_SECONDS` | 5 s | `service/update.py` | Längste Wartezeit auf die Antwort von GitHub |
| `COLUMNS`, `THUMB_SIZE`, `LABEL_HEIGHT` | 6, 320 × 240 px, 28 px | `service/contact_sheet.py` | Kontaktabzug: Spalten, Feld je Vorschaubild, Platz für den Dateinamen |
| `NOTE_HEIGHT`, `NOTE_FRAME` | 20 px, 3 px | `service/contact_sheet.py` | Kontaktabzug: Zeile für den Prüfhinweis, Rahmenbreite um ein markiertes Bild |
| `SHEET_MAX_PICTURES` | 300 | `service/contact_sheet.py` | Kontaktabzug: höchstens so viele Bilder je Datei, darüber „Teil 1“, „Teil 2“ … |
| `GAP`, `MARGIN`, `FONT_SIZE`, `QUALITY` | 16 px, 24 px, 14 px, 85 | `service/contact_sheet.py` | Kontaktabzug: Abstand, Rand, Schriftgröße (Standardschrift von Pillow), JPEG-Qualität |

## Verarbeitung Schritt für Schritt

### Überblick

FilmLab verarbeitet die Dateien jedes Eingangsordners in zwei Durchgängen. **Durchgang 1** analysiert jede Datei auf einer kleinen Vorschau, danach vergleicht der **Rollen-Kontext** die Dateien miteinander, und **Durchgang 2** entwickelt jede Datei in voller Auflösung und schreibt die Ausgaben. Ob als Farbe oder als SW entwickelt wird, legt der Eingangsordner fest (`Negative Farbe/` oder `Negative SW/`); aus dem Bild wird das nicht bestimmt. Drei Bereiche des Scans werden unterschieden, und sie werden in dieser Reihenfolge bestimmt:

1. **Filmmaske.** Sie trennt den Filmstreifen von Halter und erkennbarem blankem Licht. Sie dient der Suche nach dem Bildfeld und der Dia-Prüfung.
2. **Zuschnitt.** Am zunächst erkannten Bildfeld wird die Filmbasis für den Weißabgleich gemessen. Dann folgt der randfreie Ausschnitt für TIFF und JPEG. Das DNG enthält ihn als zurücksetzbare Einstellung. Ein vorgegebener Ausschnitt aus der Datei hat Vorrang.
3. **Inneres Fenster.** Die mittleren 80 % der Höhe und Breite des endgültigen Zuschnitts liefern die Messwerte für Weißpunkt, Schwarzpunkt, Farbübergang, Belichtung, Kontrast und Sättigung. Damit bleiben Halter und Filmrand aus der Messung heraus.

### 1. Auslöser und Lauf-Start

1. **Auslöser.** `rffilmlab run`, `rffilmlab` ohne Befehl und „Negative entwickeln“ verarbeiten in einem Lauf zuerst `Negative Farbe/` und dann `Negative SW/`. Die Entwicklungswerte werden je Eingang getrennt bestimmt. Die Zusammenfassung und der Kontaktabzug umfassen beide. Bei vollem Datenträger oder verschwundenem Laufwerk wartet auch der zweite Eingang. Im Watch-Modus (`rffilmlab watch`) startet jeder Eingang eigene Läufe mit eigener Ruhephase. Die Überwachung reagiert auf Dateisystemereignisse und prüft spätestens alle 60 Sekunden erneut. Bereits beim Start vorhandene Dateien werden berücksichtigt.
2. **Ruhephase.** Im Watch-Modus: Alle 0,5 s werden Größe und Änderungszeit (`mtime_ns`) aller Kandidaten gelesen; eine Datei, die sich noch nicht zum Lesen öffnen lässt (Windows während des Kopierens) oder die der Finder unter macOS noch kopiert (Erstellungsdatum 24.01.1984, `FINDER_BUSY_DAY`), gilt als „wird kopiert“. Der Lauf startet, sobald sich Größen und Zeiten `settle_seconds` (5 s) lang nicht geändert haben und keine Datei mehr kopiert wird: Die Bilder eines Films gehören in einen Lauf, damit der Rollen-Kontext alle vergleichen kann. Endet ein Kopiervorgang 10 Minuten lang nicht (eine Datei, die dauerhaft gesperrt ist), läuft der Rest ohne diese Datei. Fehlgeschlagene Dateien, die im Eingangsordner geblieben sind, werden übersprungen, bis sich Größe oder Zeit ändern (ein Lauf über „Negative entwickeln“ oder `rffilmlab run` versucht sie erneut). Ein einzelner Lauf nimmt Dateien, die seit `settle_seconds` unverändert und nicht als „wird kopiert“ erkennbar sind, sofort; wurde eine Datei später geändert oder wird eine noch kopiert, wartet er dieselbe Ruhephase ab, also auch auf das Ende des Kopierens (höchstens 10 Minuten; danach lässt er Dateien aus, die immer noch kopiert werden). Zu den Kandidaten zählen auch die Begleitdateien der RAW-Dateien (`<name>.xmp`): Ein Lauf beginnt nicht, während eine von ihnen noch geschrieben wird.
3. **Ordner.** `negative_dir`, `photos_dir` und `archive_dir` müssen gesetzt sein, und alle vier Ordner müssen verschieden sein („negative_dir, negative_bw_dir, archive_dir und photos_dir müssen verschiedene Ordner sein“; verglichen wird der Ordner selbst, nicht die Schreibweise: eine Verknüpfung auf einen Ordner oder eine andere Groß-/Kleinschreibung auf einem Dateisystem, das sie nicht unterscheidet, ist derselbe Ordner). Ein fehlender Ordner wird nur angelegt, wenn der Ordner darüber existiert. Ist ein Ordner nicht erreichbar oder nicht beschreibbar (auch beim Anlegen der Sperrdatei oder beim Lesen des Eingangsordners), endet der Lauf mit einer klaren Meldung, z. B. `Error: Ordner nicht erreichbar – ist das Laufwerk angeschlossen? (<Pfad>)`, `Keine Berechtigung für den Ordner: …`, `Der Ordner ist schreibgeschützt: …` oder `Kein Speicherplatz mehr frei: …` (Exit-Code 1). Der Watch-Modus meldet das einmal in Log und Mitteilung, versucht es alle min(60, max(5, `settle_seconds`)) s still erneut (ist ein Eingangsordner selbst nicht lesbar, spätestens bei der Neuprüfung alle 60 s) und meldet erst eine Änderung wieder.
4. **Sperre.** Exklusive, nicht blockierende Sperre je Eingangsordner, auf `.rffilmlab.lock` darin (z. B. `Negative Farbe/.rffilmlab.lock`). Hält ein anderer Lauf sie, endet dieser Lauf sofort, ohne etwas anzufassen („Der Dienst verarbeitet gerade – bitte später erneut versuchen.“, Exit-Code 0; die Meldung erscheint nur, wenn auch im anderen Eingangsordner nichts verarbeitet wurde); der Watch-Modus versucht es nach min(60, max(5, `settle_seconds`)) s erneut. Dateisysteme ohne Sperr-Unterstützung (manche Netzlaufwerke): Die Sperre liegt dann in den Programmdaten dieses Rechners (`locks/<Kennung des Ordners>.lock`) und schützt weiter vor einem zweiten Lauf auf demselben Rechner; lässt sich auch sie nicht anlegen: Warnung, Lauf ohne Sperre.
5. **Aufräumen.** Zuerst bekommen Dateien, die ein hart beendeter Lauf unter versteckten Namen hinterlassen hat, ihre Namen zurück (Schritt 17). Dann werden temporäre Dateien abgebrochener Läufe gelöscht. In `Fotos/` gilt das nur für Dateien, die das Programm nachweislich selbst angelegt hat: Ihr zufälliger Name steht im Merker des Bildes (Schritt 18), bevor sie entstehen. Name und Alter allein genügen nicht: Eine Datei ohne diesen Nachweis bleibt liegen, auch wenn ihr Name genau die Form `.<name>.tmp.<pid>.<zufall>` hat. In `Archiv/` liegen Originale, dort entscheidet der Inhalt: Eine mehr als 1 h alte Kopie `.<name>.tmp.<pid>.<zufall>` wird nur gelöscht, solange `<name>` noch in einem Eingangsordner liegt und mit genau ihren Bytes beginnt. Sonst bleibt sie liegen (versteckt, sie belegt Speicherplatz und kann von Hand gelöscht werden); Dateien mit RAW-Endung löscht das Aufräumen in `Archiv/` nie. Eine Datei, die nur ähnlich heißt (zum Beispiel `.film.tmp.scan.arw`), und eine Verknüpfung bleiben liegen: Es könnte ein Original sein.
6. **Eingabeliste.** Je Eingangsordner die Dateien direkt darin (keine Unterordner, `_Fehler/` wird also ignoriert), deren Endung ein bekanntes RAW-Format ist (Groß-/Kleinschreibung egal), ohne Namen, die mit `.` beginnen (versteckte Dateien, macOS-`._`-AppleDouble-Dateien). Nach Namen sortiert.
7. **exiftool und Parallelität.** exiftool wird gesucht: Ist `exiftool_path` gesetzt, nur dort; sonst im `PATH`, dann die Kopie des Installers im Programmdatenordner (fehlt es: eine Warnung). Anzahl paralleler Jobs: siehe `parallel_jobs`. Parallele Jobs sind Threads; sie ändern das Ergebnis nicht.

### 2. Durchgang 1: Analyse jeder Datei

Auf einer Vorschau des RAW in halber Auflösung. Eine Datei, die hier scheitert, wandert sofort nach `_Fehler/`; nur bei zu wenig Arbeitsspeicher oder einem Fehler des Dateisystems bleibt sie im Eingangsordner (Schritt 4.18).

1. **Laden.** LibRaw (über rawpy) dekodiert das RAW in halber Auflösung mit 16 bit, linear (Gamma 1), ohne Weißabgleich (alle Multiplikatoren 1), ohne automatische Helligkeit, im eigenen RGB-Farbraum der Kamera; das Demosaicing ist der LibRaw-Standard. Das Bild wird so dekodiert, wie der Sensor es aufgenommen hat (`user_flip = 0`): Die Lage-Markierung der Kamera ist zufällig, wenn die Kamera senkrecht nach unten auf den Film blickt, deshalb bestimmen allein `rotate` und `mirror` die Lage; alle Ausgaben tragen `Orientation = 1`. Die Werte behalten den Maßstab des Sensors (`adjust_maximum_thr = 0`; LibRaw würde eine Datei sonst auf ihr eigenes hellstes Pixel umrechnen, was die Dichten von Bild zu Bild verschiebt) und werden durch 65535 geteilt (0–1). Die Farbmatrix der Kamera (XYZ → Kamera) wird mitgelesen; fehlt sie, gilt die Einheitsmatrix. Aus den Aufnahmedaten wird die *Scan-Belichtung* gelesen: log10(Belichtungszeit · ISO / Blende²); ohne Zeit oder ISO gilt sie als unbekannt, eine fehlende Blende (manuelles Objektiv) zählt als 1. FilmLab übernimmt die Ausleuchtung und Objektivgeometrie des Scans ohne eigene Korrektur.
2. **Vorschau.** Jedes n-te Pixel in beiden Richtungen, n = max(1, ⌊lange Kante / 1000⌋); die lange Kante der Vorschau hat also 1000–1999 Pixel.
2a. **Zuschnitt aus der Datei.** Bringt die Datei einen Camera-Raw-Zuschnitt mit (`crs:HasCrop = True` mit `CropTop`, `CropLeft`, `CropBottom`, `CropRight` und `CropAngle`; bei DNG im eingebetteten XMP, bei jedem anderen RAW in der Begleitdatei `<name>.xmp` oder `<name>.XMP` daneben), ersetzt er die Bildsuche der Schritte 4–11. Die Werte sind Bruchteile des Bildes, wie der Sensor es aufgenommen hat (vor jeder Ausrichtung; in dieser Lage dekodiert auch das Programm). Mit Winkel sind links/oben und rechts/unten die zwei gegenüberliegenden Ecken des gedrehten Rechtecks: Das Bild wird um `CropAngle` gegen den Uhrzeigersinn um die Mitte zwischen beiden Ecken gedreht, dann steht der Zuschnitt aufrecht an derselben Stelle. Er wird genau so verwendet (kein Sicherheitsrand, kein Einrasten) und gilt als sicher; als Format wird das nächstliegende genannt, wenn es innerhalb von `aspect_tol` liegt, sonst `free`. Filmmaske ist der Zuschnitt selbst: Weißpunkt und alle weiteren Messungen laufen innerhalb davon. **Filmbasis.** Liegt der vorgegebene Ausschnitt innerhalb des Motivs, folgt die Messung der zusammenhängenden Bildfläche bis zum ersten klaren Film am Bildrand. Halter und entferntes Licht bleiben ausgeschlossen. Ohne sichtbaren Filmrand dient die innere Randzone des Ausschnitts als Schätzung. *Unbrauchbarer Zuschnitt:* Fehlen Werte oder sind sie keine Zahlen, liegt eine Seite mehr als 0,2 % außerhalb des Bildes (`GIVEN_SLACK`; weniger wird begrenzt), ist der Winkel größer als 45° (`GIVEN_MAX_ANGLE`), ist der Zuschnitt in einer Richtung kürzer als 2 % der Bildseite (`GIVEN_MIN_SIDE`; leer oder verkehrt herum) oder passt er aufgerichtet nicht ins Bild, warnt das Log „<Datei>: Der Zuschnitt aus der Datei ist unbrauchbar; es wird automatisch zugeschnitten“, das Bild läuft wie ohne Zuschnitt, und der Lauf nennt die Anzahl als Hinweis. *Kein Zuschnitt:* `HasCrop = False`, `AlreadyApplied = True`, eine Begleitdatei ohne Zuschnitt, eine nicht lesbare, eine über 16 MiB oder eine mit Dokumenttyp-Deklaration (`<!DOCTYPE`, in XMP nicht vorgesehen) ändern nichts; das Ergebnis ist bitgleich mit dem ohne Begleitdatei. *Eigenes DNG:* Ein DNG, das dieses Programm geschrieben hat (Profilname `rffilmlab linear` oder Software `real-fast-filmlab …`), ist ein entwickeltes Bild und kein Scan; es wandert mit diesem Grund nach `_Fehler/`.
3. **Dichte.** Je Kanal D = −log10(max(T, 1/65535)), T = linearer Wert. Auf einem Negativ hat die Filmbasis die geringste Dichte, die hellsten Stellen der Szene die höchste. Für die Erkennung wird das Kanalmittel `lum` verwendet.
4. **Filmmaske** (Bereich 1). Die grobe Referenz `d_ref` ist das 0,5-%-Perzentil der mittleren Kanaldichte ohne erkennbares blankes Licht. Am äußersten Rand bleiben für die erste Schätzung 2 % der langen Seite außer Betracht. Ist dort ein schmaler Filmrand auf allen vier Seiten sichtbar, bleibt er erhalten. Durchgehende klare Linien liefern weitere Anhaltspunkte. Ein Steg mit Bild auf beiden Seiten zählt doppelt. Stimmen zwei solche Stege überein, werden auch innen liegende Bereiche ausgeschlossen, die um mehr als 0,2 Dichteeinheiten heller sind, etwa Perforationslöcher. Bei schwächerem Nachweis werden nur helle Bereiche am Fensterrand ausgeschlossen. Die größte zusammenhängende Fläche unterhalb `d_ref + holder_delta` ergibt nach morphologischem Öffnen und Schließen die Filmmaske. Dichte Streifen eines durchscheinenden Halters werden anhand ihres Verlaufs und des angrenzenden klaren Films geprüft. Eine Häufung ähnlich großer Lichtflecken wird im Protokoll vermerkt.
5. **Schräglage** (an den Außenkanten des Bildfelds). Zuerst laufen die Schritte 6–11 ohne Drehung und liefern ein grobes Bildfeld-Rechteck: die Kanten des gefundenen Segments *vor* dem Format-Einrasten und Kürzen (Schritte 9–10), bei unsicherer Erkennung das umschließende Rechteck der Filmmaske. So hängt der Winkel nicht davon ab, welches Ende gekürzt wird. Kantenbild = Betrag des Gradienten von `lum`, nur auf Film-Pixeln (Filmmaske, um max(3, lange Kante / 100) Pixel geschrumpft, ungerade; die Kante Film/Halter zählt nicht) und nur in vier Bändern um die Außenkanten dieses Rechtecks: je Kante 4 % seiner längeren Seite nach innen und nach außen. Das Bildinnere zählt nicht, Linien im Motiv beeinflussen den Winkel also nicht. Die Band-Pixel werden probeweise um θ gedreht (gegen den Uhrzeigersinn, um die Bildmitte, wie beim Entzerren); Gütemaß = Summe der quadrierten Zeilenprofile des oberen und unteren Bands plus Summe der quadrierten Spaltenprofile des linken und rechten Bands (Profilschritt 1 Pixel, lineare Verteilung auf die zwei Nachbarzellen nach einem festen Zufallsversatz von ±0,5 Pixel je Pixel, damit 0° nicht durch das Pixelraster bevorzugt wird). θ läuft von −`max_skew_deg` bis +`max_skew_deg` (5°) in Schritten von 0,25°, dann in Schritten von 0,02° im Bereich ±0,25° um das beste Grobergebnis (13 Schritte je Seite); bei Gleichstand gewinnt der kleinere |θ|, bei ±θ der negative. Liegt das beste Gütemaß weniger als 1 % über dem bei θ = 0 (keine nennenswerte Kante), liefert stattdessen `cv2.minAreaRect` um den Umriss der Filmmaske den Winkel, normiert auf −45° bis +45°. Nur wenn `min_skew_deg` (0,2°) ≤ |Winkel| ≤ `max_skew_deg` (5°), werden Vorschau und Maske um die Mitte um diesen Winkel gedreht und die Schritte 6–11 laufen erneut auf dem gedrehten Bild; sonst ist der Winkel 0 und das Ergebnis des ersten Laufs gilt. War der erste Lauf sicher, der zweite (gedrehte) aber nicht, gilt ebenfalls das ungedrehte Ergebnis des ersten Laufs (Winkel 0). *Parallelität der Kanten:* Liefern die Kanten einen Winkel, wird jedes der vier Bänder zusätzlich allein über die groben Winkel bewertet (Scheitel per Parabel verfeinert; ein Band ohne klare Kante zählt nicht) und der Unterschied oben − unten sowie links − rechts festgehalten. Ein einzelnes Bild ist dabei unzuverlässig; ausgewertet wird nur der Median über den ganzen Lauf (Schritt 3.7).
6. **Basis-Pixel.** Lokale Standardabweichung von `lum` in einem Fenster von max(3, lange Kante / 100) Pixeln (ungerade: `max(3, Kante // 100) | 1`), nur über Film-Pixel (der Halter kann sie an der Filmkante nicht anheben). *Strenges* Basis-Pixel: `lum < d_ref + gap_delta` (0,10) und Standardabweichung < `gap_std` (0,03). *Lockeres* Basis-Pixel: `lum < d_ref + loose_delta` (0,15) und Standardabweichung < `loose_std` (0,08), oder außerhalb der Filmmaske. Die folgenden Schritte arbeiten innerhalb des umschließenden Rechtecks der Filmmaske; seine längere Seite ist die lange Achse des Streifens.
7. **Ränder beschneiden.** Für jede Spalte (und Zeile) wird der Anteil lockerer Basis-Pixel berechnet; von beiden Enden werden Spalten/Zeilen entfernt, solange der Anteil > 60 % ist (Filmrand, Steg-Saum, Halterkante). Bliebe weniger als 10 % der Achse übrig, wird nichts beschnitten. *Weiche Filmkante:* Ist die Kante zwischen Film und Halter nicht pixelscharf (Unschärfe, schräg liegender oder entzerrter Film), sind die äußersten Zeilen des Films ein Gemisch aus beidem und keine lockere Basis; der Filmrand dahinter würde dann nicht entfernt, und das Bildfeld samt Filmrand kann auf ein breiteres Format passen. Deshalb wird ein zweites Mal beschnitten, wobei ein Band auch dann entfernt wird, wenn es erst innerhalb von 1 % der langen Kante hinter dem Ende beginnt (mit den Zeilen davor). Gezählt wird ab der ersten Zeile, die nicht überwiegend außerhalb des Films liegt (> 50 % außerhalb der Filmmaske): Liegt der Film nicht genau parallel zum Bild, hat der Kasten um ihn an jedem Ende ein paar solche Zeilen, und sie sind kein Filmrand. Weil ein solches Band das Ende nicht berührt, muss es fast auf ganzer Länge klar sein (> 90 % lockere Basis, wie ein Steg); ein Band, das nur überwiegend basisartig ist, kann ebenso ein dunkler Teil des Motivs sein und bleibt. Dieses Ergebnis gilt nur, wenn es in Schritt 9 auf ein anderes Format führt als das erste; führen beide auf dasselbe Format, bleibt es beim ersten.
8. **An Stegen teilen** (nur lange Achse). Im beschnittenen Bereich sind Folgen von Spalten mit > 90 % strengen Basis-Pixeln, die mindestens max(2, lange Seite des Rechtecks / 100) breit sind, Stege zwischen Bildern. Das breiteste Segment dazwischen ist das Bildfeld. Tiefe Schatten im Motiv erfüllen die strengen Kriterien praktisch nie.
8a. **Schmale Stege und Ränder** (beide Achsen). Ob ein Basis-Pixel „ruhig“ ist, wird in einem quadratischen Fenster gemessen (Schritt 6); von einem Steg bleiben deshalb nur die Spalten, die ein halbes Fenster von beiden Bildern entfernt liegen, und Schritt 8 verlangt eine Mindestbreite. Ein Steg unter etwa 2 % der langen Kante ist so kein Steg: Das Bildfeld reicht über ihn hinweg ins Nachbarbild und rastet auf das nächstbreitere Format ein. Ebenso geht der Filmrand hinter einer weichen Filmkante verloren. Ein solcher Steg ist ein eigenes Merkmal: ein Tal der Dichte, links und rechts Bild (oder Halter), am Boden die Filmbasis. Je Zeile quer zum Film gehört ein Pixel zu einem Steg, wenn es in einem Tal liegt, das höchstens 4 % (`BAR_SPAN`) der längeren Seite des Filmkastens breit und tiefer als `gap_delta` ist (morphologischer Black-Top-Hat entlang des Films) und dessen Boden höchstens 0,30 (`BAR_FLOOR`) über der Basis liegt (Unschärfe füllt einen dünnen Steg so weit), oder wenn es basisartig ist (Dichte < `d_ref + loose_delta`). Eine Spalte ist ein Steg, wenn > 90 % ihrer Pixel dazugehören und > 30 % (`BAR_SHARE`) das Tal zeigen (sonst ist sie ein dunkler Teil des Motivs). Dazu zählen die Stege aus Schritt 8, hier auch entlang der kürzeren Seite gesucht (6×4,5 mit einem Streifen des Nachbarbilds ist quer zum Film länger als das Filmstück im Scan). *Steg nahe einem Ende* (innerhalb von 4 % der längeren Seite, mindestens 2 Spalten breit, `BAR_MIN`): Liegt vor ihm kein Bild, ist er klarer Film, und das Bildfeld endet vor ihm (Saum eines Stegs, Filmrand neben der Halterkante). Das gilt, wenn er am Ende selbst oder höchstens max(2, lange Seite / 100) Zeilen davor beginnt (hinter einer weichen Filmkante liegen einige Zeilen aus Film und Halter gemischt) oder wenn weniger als 90 % der Zeilen zwischen Ende und Steg durchgehend Film sind; durchgehend Film ist eine Zeile, wenn > 95 % (`BAR_SOLID`) ihrer Pixel unter der Haltergrenze `holder_delta` liegen. Sonst liegen dort die Filmkante, Klammern eines Halters oder der Rand seines Fensters. Liegt zwischen Ende und Steg Bild, ist er der Steg vor einem Streifen des Nachbarbilds oder eine klare Linie im Motiv (Horizont, Hauskante). Zuerst wird dort geschnitten. Passt das so entstandene Bildfeld zu einem Format (Abweichung unter `aspect_tol`), aber nicht genau (Abweichung ab 1 %, `BAR_EXACT`), wird auch die Lesart mit stehen gelassenem Ende geprüft: Sie gewinnt, wenn auch sie ein Bildfeld ergibt und dieses höchstens halb so weit (`BAR_FIT`) von seinem Format abweicht; die Linie gilt dann als Motiv („line across the frame taken for picture“). Ein Steg liegt dort, wo das Format endet, eine Linie im Motiv fast nie. Passt das geschnittene Bildfeld zu keinem Format, bleibt es dabei: Die Erkennung ist dann ohnehin unsicher, und keine Linie macht sie sicher. *Steg weiter innen:* Ein Film läuft nur in eine Richtung. Zeigt ein Steg mit Bild auf beiden Seiten diese Richtung, ist jede Linie längs des Films Motiv, und das ganze Segment muss zu einem Format passen. Sonst gilt: Er ist der Steg zwischen zwei Bildern oder eine dünne klare Linie in einem Bild; lokal sieht beides gleich aus, deshalb werden beide Lesarten gegeneinander bewertet. Das ganze Segment kann nur ein Bild sein, wenn jenseits beider Enden klarer Film liegt (mindestens max(2, lange Seite / 100) der 3-mal so vielen Zeilen dahinter sind zu > 60 % basisartiger Film); ein Ende am Halterfenster oder am Bildrand kann das Bild irgendwo abschneiden. Seine Abweichung ist die vom nächsten Format wie in Schritt 9. Das breiteste Teilstück zwischen den Stegen ist ein Bild mit dem Film quer zum Steg: seine Abweichung wird gegen Länge/Höhe 1,00 (6×6), 1,24 (6×7), 1/1,35 (6×4,5) und 1,50 (6×9, Kleinbild) gemessen. Es gewinnt die Lesart, deren Abweichung unter `aspect_tol` liegt und höchstens halb so groß ist (`BAR_FIT`) wie die der anderen: das Teilstück („narrow bar to the neighbouring frame“) oder das Ganze („line across the frame taken for picture“). Ist keine so viel besser, lässt das Bild allein die Frage offen, und die Erkennung ist unsicher. *Schwacher Steg:* Liegt im Inneren des Bildfelds (mehr als 4 % von beiden Enden) eine Spalte, die zu > 90 % in einem Tal von mindestens 2 × `gap_delta` (`BAR_FAINT_DEPTH`) Tiefe liegt, gleich wie hoch sein Boden ist, kann das ein von Unschärfe gefüllter Steg sein oder eine gerade dunkle Linie im Motiv: unsicher. Grenze: Ein Steg, der schmaler ist als die Unschärfe (0,5 % der Bildlänge bei 3 Pixeln Unschärfe), zeigt sich gar nicht mehr. Findet erst der entzerrte Durchlauf einen Steg, gilt sein Ergebnis auch dann, wenn es unsicher ist (Schritt 5).
9. **Format einrasten.** Das Verhältnis lange/kurze Seite wird mit 1:1 (1,00), 6×7 (1,24), 6×4,5 (1,35) und 3:2 (1,50) verglichen; das Format mit der kleinsten relativen Abweichung gewinnt, wenn diese < `aspect_tol` (8 %) ist. Die zu lange Seite wird auf das genaue Verhältnis gekürzt. Sonst bleibt das Format „frei“.
10. **Welches Ende gekürzt wird** (nur nach dem Einrasten; zuerst entlang der Spalten, dann entlang der Zeilen). Kantenwert einer Spalte = Median über die Zeilen des Bildfelds der absoluten Dichtedifferenz zur nächsten Spalte. Ein Ende ist *verankert* (scharfer Bildrand), wenn der höchste Kantenwert innerhalb ±6 % der Achsenlänge um das Ende 2,5 × (`EDGE_FACTOR`) den Median der Kantenwerte im Segment erreicht. Beide Enden verankert: als Kante gilt die Stelle des höchsten Kantenwerts im Fenster; was zwischen Segmentende und Kante liegt, ist Außenstreifen (Schleier, Filmrand). Der Überstand wird je zur Hälfte an beiden Enden entfernt, außer dabei bliebe ein Außenstreifen stehen: dann wird die Aufteilung gerade so weit verschoben, dass er wegfällt. Sind beide Außenstreifen zusammen breiter als der Überstand, liegt der Ausschnitt mittig zwischen den beiden Kanten (höchstens der ganze Überstand an einem Ende); ist das Bildfeld kürzer als das Format, kann der Ausschnitt dabei einige Zeilen über eine Kante hinausreichen. Bekannte Schwäche: Die steilste Stufe im Fenster ±6 % kann eine gerade Motivkante statt des Bildrands sein; der Schaden ist auf den Überstand begrenzt. Ein Ende verankert: der ganze Überstand wird am anderen Ende entfernt. Kein Ende verankert: von allen möglichen Aufteilungen wird die gewählt, deren entfernte Streifen die geringste summierte Median-Dichte haben (nahe Filmbasis: Schleier, Filmrand, Steg-Saum); bei Gleichstand gewinnt die symmetrische Aufteilung.
11. **Sicherheit und Fallback.** Die Erkennung ist *sicher*, wenn das Format eingerastet ist, mindestens ein Rand beschnitten oder ein Steg gefunden wurde und das Bildfeld 25–98 % der Fläche im Umriss (konvexe Hülle) der Filmmaske bedeckt, und wenn kein Steg im Bildfeld offen bleibt (Schritt 8a). Sonst gilt das umschließende Rechteck der Filmmaske als Bildfeld (`crop=uncertain` in der Beschreibung).
11a. **Kantenprofile.** Zum gefundenen Bildfeld werden über das umschließende Rechteck der Filmmaske zwei Profile festgehalten, je Spalte und je Zeile der Vorschau: der Median des Dichteschritts zur nächsten Spalte bzw. Zeile (deutlich von 0 verschieden nur, wo eine gerade Kante über den größten Teil des Films läuft; positiv, wo unbelichteter Film in Bild übergeht, also am Anfang eines Bildfelds, negativ an seinem Ende) und ob die Spalte bzw. Zeile unbelichteter Film ist (entlang des Films die Stege aus Schritt 8, quer dazu die Randzeilen aus Schritt 7). Der Rollen-Kontext braucht sie, um ein Bildfeld bekannter Größe zu platzieren (Schritt 3.6).
12. **Bildgrenzen und endgültiger Zuschnitt.** Für eine verlässliche Kante müssen mindestens 55 % der Messlinien auf einer Geraden liegen. Verdeckt ein tiefer Schatten einen Teil der Kante, genügt ein Drittel, wenn alle vier Kanten zusammen das Seitenverhältnis des Formats auf 0,5 % genau ergeben. Fehlen eine oder zwei Kanten, begrenzen die übrigen den Zuschnitt weiterhin. An den fehlenden gilt die erste Schätzung, und das Bild wird zur Kontrolle markiert. Ist der Übergang vom klaren Film in ein Schattenmotiv schwach, fasst FilmLab kurze Abschnitte entlang der Kante zusammen und misst den Dichteanstieg über vier Zeilen. Liegt der schwarze Halter direkt am Bild, ergibt sich die nutzbare Grenze aus dem Anstieg der Lichtdurchlässigkeit. Der Abstand zur Öffnung hängt von der gemessenen Unschärfe ab. Innerhalb der vier Geraden sucht FilmLab das größte achsenparallele Rechteck im erkannten Format mit einem Vorschaupixel Reserve. Die Lage kann sich dabei verschieben. Bei abgerundeten Ecken vergleicht es die verbleibende Fläche für verschiedene Randabstände. Breite Eckstücke müssen die Durchlässigkeit von Halter oder klarem Film erreichen, damit ein Motivdetail bis in die Ecke erhalten bleiben kann.
12a. **Unsichere Grenzen und Perspektive.** Fehlen eine oder zwei Kanten, bleiben die gemessenen Grenzen erhalten. Für die fehlenden Seiten gilt die erste Schätzung. Bei drei oder vier fehlenden Kanten begrenzt `crop_inset` den geschätzten Sicherheitsrand. Unsichere Beschnitte erhalten einen Hinweis. Nur vier sichere Kanten des Films erlauben mit `perspective = true` eine Perspektivkorrektur. Eine Halterkante kann in einer anderen Ebene liegen und dient nur als Grenze für den Beschnitt. Parallele Kanten, instabile Abbildungen und vorgegebene Ausschnitte lösen keine perspektivische Umrechnung aus. Die normale Begradigung bleibt davon unabhängig.
13. **Inneres Fenster** (Bereich 3). Die Messung lässt auf jeder Seite des endgültigen Ausschnitts `measure_inset` (10 %) der Breite bzw. Höhe aus. Auch die Schwarzpunktmessung im zweiten Durchgang bezieht sich auf diesen Ausschnitt. Bei einer erneuten Bestimmung des Bildfelds durch den Filmvergleich werden die Messungen wiederholt.
14. **Filmbasis `d_min`.** FilmLab misst kurze Profile senkrecht zur ersten Bildgrenze und lässt die Ecken aus. Ein Messband umfasst 1,2 % der kurzen Seite, mindestens drei Vorschaupixel. Die Suche reicht ein Band ins Bild und zwei nach außen, damit sie auch nach der ersten Formatanpassung den tatsächlichen Rand erreicht. Pro Profil zählt ein heller Messwert vor dem Dichteanstieg ins Bild. Benachbarte Pixel müssen die Messung bestätigen. Ein schmaler, unscharfer Steg ohne eindeutig erkennbare Filmbasis liefert nur eine Schätzung. Die RGB-Proben müssen in allen Kanälen zum gemeinsamen Median passen und mindestens zwölf Werte, die Hälfte der Kandidaten und ein Achtel des Bildumfangs abdecken. Daraus stammt je Kanal das `dmin_percentile`-Perzentil. Fehlt der Übergang, wird die Basis am inneren Bildrand geschätzt. Unbelichteter Film ist die klarste Stelle eines Negativs, deshalb liegt eine Schätzung nie dichter als der klarste Film im Bildausschnitt (ein robustes unteres Perzentil). Muss sie sinken, sinken alle Kanäle gemeinsam, und der Farbton des Randes bleibt. Das gilt auch bei vorgegebenem Zuschnitt; der Kontaktabzug nennt eine geschätzte Filmbasis. Gemessene Filmbasen bleiben unverändert. Die Signatur für den Filmvergleich ist (R − G, B − G) in Dichte.
15. **Weißpunkt `d_white`** (Bereich 3). FilmLab misst je Kanal das `white_percentile`-Perzentil (99,5 %) der Dichte im inneren Fenster. Helle Bildteile wie Himmel am Rand können über diesem Weißpunkt liegen. Deshalb prüft FilmLab bei erkanntem Bildformat dasselbe Perzentil zusätzlich innerhalb der Filmmaske bis auf 1 % an die vier bestätigten Grenzen heran. Bei unsicherer Kante oder vorgegebenem Ausschnitt bleiben es 3 %. Diese Messung darf den Weißpunkt je Kanal höchstens um `edge_white` (0,10) anheben. `edge_white = 0` schaltet sie ab.
16. **Zeigt das Bild Farbe? Dia?** (Bereich 2). Ob ein Bild als Farbe oder als SW entwickelt wird, legt allein der Eingangsordner fest (`negative_dir`: Farbe, `negative_bw_dir`: SW); gemessen wird hier nur für einen Hinweis im Kontaktabzug. Die Dichte des Zuschnitts wird wie in Durchgang 2, Schritt 3 normiert (mit eigenem `d_min` und `d_white` dieses Bildes) und über Blöcke gemittelt; je Block die mittlere absolute Abweichung der drei Kanäle von ihrem Mittel, davon das 99,9-%-Perzentil (schon ein kleiner Anteil klar farbiger Details zählt also). *Keine Farbe:* Über Blöcke von 4 × 4 Vorschau-Pixeln bleibt dieser Wert unter `bw_threshold` (0,03); ein solches Bild im Eingang für Farbnegative trägt den Hinweis „sieht schwarzweiß aus“. *Klar farbig:* Der Wert erreicht über Blöcke von 4 × 4 Pixeln `bw_threshold` und über Blöcke von 16 × 16 Vorschau-Pixeln 2 × `bw_threshold`, dort gemessen als Abweichung vom Median gleich heller Blöcke (10 Gruppen, `TONE_GROUPS`): An der Grenze des Sensors laufen die Kanäle eines dichten SW-Negativs mit der Dichte auseinander, Farben dagegen unterscheiden sich bei gleicher Helligkeit; ein solches Bild im Eingang für SW-Negative trägt den Hinweis „sieht farbig aus“. Dazwischen wird nichts gesagt: Das Rauschen dichter SW-Negative an der Grenze des Sensors ist in jedem Kanal anders und liest sich in kleinen Blöcken wie Farbe (erst in großen Blöcken mittelt es sich heraus), und ein Farbbild eines fast farblosen Motivs liegt ebenfalls dort. Entwickelt wird das Bild in jedem Fall so, wie der Ordner es sagt. *Dia?* (nur im Eingang für Farbnegative) Ob ein Scan ein Negativ oder ein Dia (Positiv) zeigt, lässt sich an einem einzelnen Bild nicht beweisen, und die Farbe der Filmbasis allein entscheidet es nicht: Die Lampe des Scans verschiebt sie so weit wie die Orangemaske (kaltes Licht nimmt einem Farbnegativ die Maske, warmes Licht gibt einem Dia eine). Unabhängig von der Lampe ist der Dichteumfang. Ein Dia ist zum Ansehen gemacht: etwa die dreifache Gradation eines Negativs, in allen drei Schichten gleich, von klaren Lichtern bis zu einem Schwarz der Dichte 3 und mehr. Ein Farbnegativ ist flach, am flachsten in Rot, wie eine Kamera es sieht. Gemessen wird deshalb der *Dichteumfang in Rot*: das `white_percentile`-Perzentil der Rot-Dichte im inneren Fenster (Bereich 3) minus Filmbasis `d_min` in Rot (Schritt 14). Dabei zählen nur Pixel innerhalb des Umrisses des Films (konvexe Hülle der Filmmaske aus Schritt 4): Die dunklen Bildteile eines Dias liegen darin, der Halter neben einem Film, den der Zuschnitt nicht abgetrennt hat, nicht. Bei 28 echten Farbnegativen aus sechs Kameras lag dieser Umfang zwischen 0,5 und 1,3. Drei Ergebnisse: (a) Umfang ≥ `slide_range` (1,7): *Dia*. Die Datei wird nicht entwickelt und landet mit diesem Grund in `_Fehler/` (Schritt 4.18; die Begründung endet mit „Schwarzweiß-Negative gehören in den Ordner für Schwarzweißfilm: Dort gibt es diese Prüfung nicht.“); mit `slide_reject = false` wird sie stattdessen entwickelt und wie unter (b) gekennzeichnet. (b) Umfang ≥ `slide_range` − 0,3 (`SLIDE_DOUBT`) und keine Orangemaske – die Filmbasis ist, bezogen auf das, was die Kamera als neutral sieht (D65 durch die Kameramatrix), in Blau um weniger als `slide_mask` (0,25) dichter als in Rot: *unsicher*. Das Bild wird als Negativ entwickelt, trägt im Kontaktabzug „Dia?“ und wird im Hinweis des Laufs genannt (Schritt 3.7). In diesem Bereich kann auch ein sehr kontrastreiches Negativ liegen; eine Maske spricht für das Negativ, ihr Fehlen beweist nichts. (c) Sonst: Negativ. Im Eingang für SW-Negative gibt es die Prüfung nicht, und ein Bild im Eingang für Farbnegative, das nirgends Farbe zeigt (oben: keine Farbe), gilt nie als Dia (die Gradation von SW-Negativen hängt zu stark von der Entwicklung ab); ohne brauchbare Kameramatrix gibt es kein „unsicher“. Nicht erkannt und als Negativ entwickelt werden Dias mit wenig Kontrast (Nebel, flaues Licht), Dias in nur einer Farbe oder ohne Farbe (sie gelten als Bilder ohne Farbe: Schnee, Abendrot, SW-Dias), Nachtaufnahmen mit wenigen Lichtern und Dias, deren Bild unter einem hellen Himmel fast schwarz ist. Fälschlich als Dia gelten können Farbnegative mit steiler Gradation ohne Maske (crossentwickelter Diafilm, maskenlose Farbnegativfilme) und Negative, neben denen blankes Licht als Filmbasis gemessen wird; dafür gibt es `slide_reject = false`. `slide_range = 0` schaltet die Prüfung ab. Ohne sicher gemessene Filmbasis schätzt allein die Dia-Prüfung die Spannweite auf der Filmmaske. Dieser Schätzwert verändert den Weißabgleich nicht.
17. **Tonwertmessung.** Im inneren Fenster entwickelt FilmLab jedes vierte Pixel in beiden Richtungen wie in Durchgang 2 bis einschließlich Schwarzpunkt. Für die Belichtung misst es den Median der linearen Helligkeit. Für Gegenlicht prüft es zusätzlich helle Flächen und die Zeichnung in den Schatten. Kontrast und Farbsättigung verwenden die auf 0 bis 1 begrenzte sRGB-Vorschau. Ändert sich nach dem Filmvergleich die Kalibrierung, berechnet FilmLab die Werte erneut.
18. **Stichproben für Farbübergang und Look** (Bereich 3). Die Dichte des inneren Fensters wird in Rasterreihenfolge auf jedes s-te Pixel ausgedünnt, s = ⌈Pixelzahl / 87 381⌉ (höchstens 1 MiB je Bild), dazu die Dichte des Look-Rasters aus Schritt 17 (inneres Fenster, jedes 4. Pixel). Beide werden bis zum Rollen-Kontext aufbewahrt (Schritte 3.3 und 3.4) und danach verworfen. Bis dahin braucht der Lauf je Datei im Ordner etwa 1,3–2,3 MiB zusätzlich (100 Dateien ≈ 130–230 MiB).

### 3. Rollen-Kontext

Gilt für die Dateien eines Laufs, die Durchgang 1 bestanden haben, in Namensreihenfolge. Jeder Eingangsordner hat seine eigenen Läufe: Verglichen werden nur Bilder desselben Eingangsordners, Farbnegative also nie mit SW-Negativen.

1. **Gruppierung nach Filmbasis.** Filmtyp und Kameramatrix müssen übereinstimmen. Der Abstand der Signaturen aus Schritt 2.14 muss kleiner als `hue_tol` (0,06) sein. Bei zwei sicher gemessenen Rändern gilt die halbe Toleranz. Die mittlere Basisdichte darf dann höchstens um 0,10 abweichen, bei bekannten Scanbelichtungen nach deren Ausgleich. In einer Gruppe passt jedes Bild zu jedem anderen. Passt ein Bild zu Bildern, die untereinander nicht zusammenpassen, entscheidet die Nähe: Es bleibt bei den Bildern, deren Signatur weniger als halb so weit entfernt ist (`CLEARLY_CLOSER`). Wie weit zwei Bilder auseinanderliegen, sagt dabei der größte Schritt auf dem besten Weg über dazwischenliegende Bilder: Nur eine Lücke trennt zwei Filme, die gleichmäßige Streuung eines Films hat keine. Liegt ein Bild ungefähr in der Mitte einer Lücke, wird es einzeln entwickelt, ebenso die äußersten Bilder einer zu weiten Streuung. Für die übrigen zählt danach nur noch ihre Verträglichkeit untereinander: Einzelne Ausreißer lösen eine eindeutige Gruppe nicht auf, und ein Bild zwischen zwei Filmen verbindet sie nicht. Die Reihenfolge der Dateien spielt keine Rolle. Eine erneute Randmessung kann die Gruppe weiter aufteilen. Physisch verschiedene Filme mit gleichen Messwerten lassen sich nicht zuverlässig unterscheiden. *Mehrere Scans desselben Negativs* zählen überall als ein Bild, auch bei der Gruppierung und überall, wo Bilder einer Rolle einander bestätigen müssen (Schritte 3.2, 3.4 bis 3.7, Belichtung, Kontrast und Sättigung): Ihr Median ergibt einen Messwert. FilmLab erkennt sie am Dichtebild über der Filmbasis, auch verschoben, um 180° gedreht oder gespiegelt: Es muss zu mehr als 0,96 korrelieren und darf im Median weniger als 0,03 abweichen. Eine Belichtungsreihe desselben Motivs bleibt eine Reihe verschiedener Negative.
2. **Helle Motive.** Ein sicher gemessener Rand behält seine Filmbasis. Bei einer Schätzung hilft der Median der gemessenen Ränder der Gruppe. Fehlen diese, gilt das untere Quartil der Schätzungen. Bekannte Scanbelichtungen werden für den Vergleich herausgerechnet. Eine Übernahme (`fallback=yes`) verlangt eine ähnliche Signatur, mehr als `highkey_delta` (0,10) zusätzliche Dichte in jedem Kanal und eine größte Abweichung von höchstens `uniform_ratio` (2) mal der kleinsten. Bei einem unscharfen Steg sinkt die Schwelle auf höchstens 0,02, wenn gemessene Ränder vorliegen und die Scanbelichtungen bekannt sind oder mindestens zwei gemessene Ränder innerhalb von 0,02 Dichte übereinstimmen.
3. **Kontrast und Farbsättigung.** Grundlage sind die Messwerte nach der endgültigen Neutralisierung vor dem Belichtungsausgleich. Für die Zugabe gilt je Gruppe der Median von Kontrastumfang und Farbsättigung. Bilder mit ersetzter Filmbasis bleiben dabei außen vor, solange andere Bilder verfügbar sind. Die Formeln stehen in [Korrektur im Detail](#5-korrektur-im-detail).
4. **Farbübergang.** FilmLab verwendet die Mitteltöne des Bildes. In der normierten Dichte x muss Grün zwischen 0,45 und 0,55 liegen. Die Kanäle dürfen weniger als 0,12 auseinanderliegen. Ab hochgerechnet 200 solchen Pixeln im inneren Fenster gilt für Rot und Blau `k = ln(Median Grün) / ln(Median Kanal)` mit Medianen zwischen 0,05 und 0,95. Grün behält 1. Ab drei Messungen mit mindestens 80 % Übereinstimmung der Richtung je Kanal gilt zusätzlich der Gruppenwert aus den Medianen. Er wird auf 1 ± `crossover_roll_limit` begrenzt und mit der auf 1 ± `crossover_limit` begrenzten Quadratwurzel aus Bildwert durch Gruppenwert multipliziert. Fehlende Werte zählen als 1. Für SW und bei `crossover_limit = 0` entfällt dieser Schritt.

5. **Farbe des Weißpunkts.** *Prüfung am Bild:* Ist die hellste Stelle eines Farbnegativs angeblitzte Haut, würde Haut zu Weiß, und Wände oder graue Haare würden mint. FilmLab sucht deshalb die Faktoren f für den Dichteumfang von Rot und Blau (0,88–1,08 in Schritten von 0,01), mit denen die meisten Flächen neutral werden. Es zählen Pixel des inneren Fensters mit 0,25 < x_G < 1 in zehn Helligkeitsstufen. Jede Stufe mit mehr als 1 % dieser Pixel hat eine Stimme, damit eine große farbige Fläche nicht entscheidet. Korrigiert wird nur, wenn fast nur Rot fehlt: Die Korrektur setzt bei f_Rot unter 0,98 ein und ist ab 0,95 voll wirksam, f_Blau muss zwischen 0,94 und 1,04 liegen (voll wirksam von 0,96 bis 1,02). Ausgeglichen wird der Anteil `white_check` (0,75) der Abweichung; die Höhe des Weißpunkts bleibt gleich. Bei weniger als 200 Pixeln, weniger als drei Stufen oder einem Ergebnis am Rand des Suchbereichs gilt der gemessene Weißpunkt. Eine Korrektur steht als `white: R x… B x…` in der Beschreibung der Ausgaben. *Vergleich mit der Rolle:* Der Weißpunkt eines Bildes ist die Dichte seiner hellsten Stelle je Kanal. Seine Höhe (Mittel der drei Kanäle über der Filmbasis) gehört zum Bild, das Verhältnis der Kanäle zueinander aber zum Film – außer die hellste Stelle ist farbig (blauer Himmel, eine Lampe): Dann würde das eigene Verhältnis genau diese Farbe zu Weiß machen. In einer Gruppe mit ≥ 3 Farbnegativen gilt deshalb je Bild: Verhältnis r_c = d_hi_c / Mittel(d_hi) mit d_hi = max(d_white − d_min_used, 0,05); Rollenwert = Median der r_c über die Farbbilder der Gruppe (auf Mittel 1 normiert); verwendet wird Rollenwert · clip(sqrt(r_Bild / r_Rolle), 1 ± `white_limit` (0,10)), wieder auf Mittel 1 normiert, mal die eigene Höhe. SW-Bilder, kleinere Gruppen und `white_limit = 0` behalten den eigenen Weißpunkt.
6. **Bildgröße und Format der Rolle.** Alle Bilder einer Rolle haben dieselbe Größe und dasselbe Format, außer die Rolle ist gemischt (Kamera mit Formatmaske, zwei Kameras mit demselben Film). Ein dunkler Bildrand (Nachthimmel, schwarze Wand) sieht aus wie unbelichteter Film, sodass ein einzelnes Bild dort abgeschnitten wird, auf ein kleineres Format einrastet oder gar kein Bildfeld findet; ein Steg, der nicht erkannt wird, nimmt einen Streifen des Nachbarbilds mit ins Bild, das dann auf ein breiteres Format einrastet. *Bildgröße eines Formats:* Hat eine Gruppe ≥ 3 sichere Bilder desselben Formats und derselben Lage (Quer/Hoch), deren Größen innerhalb von 3 % um ihren Median liegen, ist deren Median die Bildgröße dieses Formats. *Format der Rolle:* Haben mindestens 75 % der sicheren Bilder der Gruppe ein Format mit Bildgröße, ist es das Format der Rolle. Ohne solche Mehrheit (gemischte Rolle, Gleichstand, Rolle mit zwei oder drei Bildern) hat die Rolle keines, und kein Bild wird an ein anderes Format angeglichen oder deshalb als unsicher eingestuft. Je Bild gilt: (a) Ein sicheres Bild, dessen Format eine Bildgröße hat, wird nur mit dieser verglichen (so bleibt das zweite Format einer gemischten Rolle unberührt, sobald drei Bilder es zeigen). Ist es in einer Richtung um mehr als 3 % kleiner und in keiner größer, wurde es abgeschnitten und bekommt die Bildgröße; das Bildfeld muss das gefundene ganz enthalten. Sonst bleibt es, wie es ist; weicht es in einer Richtung um mehr als 6 % ab, trägt es im Kontaktabzug den Hinweis „Bildgröße anders als die Rolle“ (gleiches Format, andere Größe: kein Formatfehler). (b) Ein sicheres Bild mit einem Format ohne Bildgröße ist in einer Rolle mit Format ein Ausreißer. Ist es in einer Richtung um mehr als 3 % kleiner und in keiner größer, bekommt es das Bildfeld der Rolle wie in (a); das fügt nur Bild hinzu. Sonst würde das Bildfeld der Rolle Bild wegschneiden und muss sich deshalb im Bild zeigen: Gesucht wird ein Bildfeld mit dem Seitenverhältnis der Rolle, dessen lange Seite höchstens 3 % von der Bildgröße abweicht (jede Länge in ganzen Vorschau-Pixeln) und dessen vier Enden jeweils auf einer starken Kante liegen (≥ 25 × typischer Kantenwert, ± 2 Vorschau-Pixel) oder direkt an unbelichtetem Film (Rand oder Steg, ± 2 Vorschau-Pixel); unter mehreren gewinnt das mit den stärksten Kanten genau an den Enden, dann das mit den stärksten Kanten in der Nähe, dann das der Bildgröße nächste. Wird es gefunden, ersetzt es den Zuschnitt (Hinweis „Beschnitt aus der Rolle: 1:1 statt 6x7“). Wird es nicht gefunden, bleibt der eigene Zuschnitt, gilt aber als unsicher (`crop=uncertain`, Hinweis „Beschnitt unsicher: 6x7 erkannt, Rolle hat 1:1“): Ob das Bild ein anderes Format hat oder falsch erkannt wurde, lässt sich dann nicht unterscheiden. (c) Ein unsicheres Bild (ganzer Filmstreifen) bekommt das Bildfeld der Rolle, wenn es darin in beiden Richtungen an beiden Enden auf einer klaren Kante liegt (≥ 2,5 × typischer Kantenwert). Platziert wird je Achse mit den Kantenprofilen (Schritt 2.11a): dort, wo am Anfang eine steigende und am Ende eine fallende Kante am stärksten sind (± 2 Vorschau-Pixel), ohne unbelichtete Linien in der Mitte (das wäre der Steg zum Nachbarbild); das Bildfeld enthält das gefundene, wenn dieses kürzer ist, und liegt in ihm, wenn es länger ist. Lässt sich ein Bild in (a) oder (c) nicht platzieren, bleibt es, wie es ist. Der Grund des Zuschnitts nennt `frame size of the roll (<Format>) used instead of the frame's own (<Format>)`, `format of the roll (<Format>) found in the picture and used instead of the frame's own (<Format>)` oder `format (<Format>) is not the roll's (<Format>) and the roll's frame was not found in the picture: crop uncertain`. Die Rolle ist, was ein Lauf zusammen entwickelt: Bilder, die später einzeln oder zu wenigen nachkommen, haben keine Mehrheit und werden nicht mit der Rolle verglichen. Dieser Schritt wird als erster bestimmt: Jedes Bild, das so ein anderes Bildfeld bekommt, durchläuft Durchgang 1 noch einmal mit diesem Bildfeld (die Filmbasis bleibt dieselbe), sodass Weißpunkt, Farbübergang und Look-Statistik aus dem endgültigen Zuschnitt und seinem inneren Fenster stammen; erst danach folgen die Schritte 1–5. Ein Zuschnitt aus der Datei (Schritt 2.2a) ist eine Wahl des Ausschnitts und keine Messung: Er zählt weder für die Bildgröße noch für das Format der Rolle, und die Rolle verändert ihn nie. Filmbasis, Weißpunkt und Farbübergang des Bildes nehmen am Rollen-Kontext teil wie bei jedem anderen.
7. **Hinweise zum ganzen Lauf.** *Scan-Belichtung:* Die Filmbasis ist die hellste Stelle eines Negativs. Liegt ihr hellster Kanal im Median einer Gruppe unter einem Achtel des Sensorbereichs (10^−min(d_min) < 0,125), meldet der Lauf „Die Scans sind dunkel belichtet (der Filmrand nutzt weniger als ein Achtel des Sensorbereichs): länger belichten verringert das Bildrauschen.“; erreicht er 0,98, „Die Scans sind zu hell belichtet (der Filmrand ist übersteuert): kürzer belichten, sonst stimmen die Farben nicht.“ *Kamera nicht senkrecht:* Weicht der Median der Kantenunterschiede (Schritt 2.5) über mindestens 3 Bilder des Laufs um mehr als 0,4° von 0 ab, „Gegenüberliegende Bildkanten sind nicht parallel (um etwa X°): Die Kamera steht nicht genau senkrecht über dem Film.“ *Beschnitt unsicher:* Wurden Bilder mit einem Zuschnitt geschrieben, der nicht als sicher gilt (Schritt 2.11 oder 3.6), „Bei N Bildern ist der Beschnitt unsicher: bitte prüfen (im Kontaktabzug orange markiert).“; im Log steht für so ein Bild `CHECK <Datei>` statt `OK <Datei>`. *Dia?* Wurde ein Bild entwickelt, das die Dia-Prüfung (Schritt 2.16) für unsicher hält oder – mit `slide_reject = false` – für ein Dia, „<Dateinamen> sieht nach einem Dia aus (großer Dichteumfang) und wurde trotzdem als Negativ entwickelt: bitte prüfen. Dias werden nicht unterstützt.“ (bei mehreren Bildern „sehen … wurden“; genannt werden höchstens 3 Namen, dann „und N weitere“). Die Hinweise stehen im Log (WARNING), in der Konsole, bei „Negative entwickeln“ als zusätzliche Zeilen im Ergebnisfenster; an den Bildern ändern sie nichts.

### 4. Durchgang 2: Entwicklung und Ausgabe jeder Datei

In voller Auflösung, parallel; die Schritte einer Datei laufen in dieser Reihenfolge.

1. **Laden.** Wie in Durchgang 1, Schritt 1, aber in voller Auflösung und mit ausgeglichenen Kanälen: Für das Demosaicing wird jeder Kanal auf das Niveau des stärksten gehoben (Faktor = Durchlass der Filmbasis `d_min_used` im stärksten Kanal geteilt durch den im jeweiligen Kanal, höchstens 16) und danach wieder zurückgerechnet. Die Werte bleiben dieselben; aber neben starken Kanälen rekonstruiert das Demosaicing einen schwachen mit Fehlern, die so groß sind wie sein Signal, und die nach der Umkehrung als einzelne falsche Pixel erscheinen. Werte bis zur Filmbasis bleiben unberührt; helleres (blankes Licht neben dem Film) kann in den angehobenen Kanälen begrenzt werden.
2. **Dichte und Ausrichtung.** Die Dichte je Kanal ist −log10(max(T, 1/65535)). Geraderichtung und gegebenenfalls Perspektivkorrektur werden in einer Abbildung kombiniert. Lanczos-Interpolation mit Begrenzung auf die lokale 3 × 3-Spanne schützt Details vor Überschwingern. Die Bildfläche wird bei Bedarf erweitert, damit die vier ursprünglichen Ecken des Scans im DNG bleiben. Die Messfenster und der Ausschnitt werden um denselben Betrag verschoben.
3. **Neutralisierung und Kanal-Normierung.** `d_min_used` = Filmbasis aus dem Rollen-Kontext, `d_white` = Weißpunkt aus dem Rollen-Kontext (Schritt 3.5), sonst der aus Durchgang 1. Je Kanal d_hi = max(d_white − d_min_used, 0,05), D_target = Mittel der drei d_hi, D_norm = max(D − d_min_used, 0) · D_target / d_hi. Der Abzug der Filmbasis entfernt die orange Maske; die Skalierung gibt allen drei Kanälen denselben Dichteumfang, sodass Filmbasis und Weißpunkt neutral werden.
4. **Farbübergang und lineares Licht.** x = D_norm / D_target je Kanal, x' = x^k_c mit k aus Schritt 3.4 (Filmbasis 0 und Weißpunkt 1 bleiben fest, nur die Mitteltöne verschieben sich), dann Y = 10^((x' · D_target − D_target) / γ) mit γ = `gamma_color` (0,6) bzw. `gamma_bw` (0,65) je nach Eingangsordner (Farbe bzw. SW). Der Weißpunkt wird 1,0, die Filmbasis der dunkelste Wert. Die Korrektur gehört zur Umkehrung, nicht zum Look: DNG, TIFF und JPEG enthalten sie gleichermaßen.
5. **Bildfeld.** Das Bildfeld ist das aus dem Rollen-Kontext (Schritt 3.6), sonst das aus Durchgang 1.
6. **Ausrichtung.** Erst horizontal spiegeln (`mirror`), dann im Uhrzeigersinn um `rotate` drehen; das Zuschnitt-Rechteck folgt.
7. **Schwarzpunkt** (Bereich 3). b = 0,5-%-Perzentil der Luminanz (Mittel der Kanäle, jedes 4. Pixel) im inneren Fenster des ausgerichteten Zuschnitts. Wenn 0 < b < 0,99: Y = (Y − b) / (1 − b), derselbe Versatz für alle Kanäle. Die Werte werden hier nicht begrenzt: Was über dem Weißpunkt liegt, bleibt über 1, was unter dem Schwarzpunkt liegt, unter 0 (für das DNG).
8. **SW.** Bei SW-Bildern werden die drei Kanäle zu einem zusammengefasst, gewichtet mit der Durchlässigkeit der Filmbasis je Kanal: Gewicht_c = 10^−d_min_used_c, auf Summe 1 normiert. Die drei Kanäle eines Silberbilds zeigen dasselbe Bild, aber ein Kanal, der durch Filmbasis, Lampe und Sensor weniger Licht bekommt, rauscht stärker.
9. **Farbraum.** Das lineare Positiv behält die Reserven jedes Kamerakanals. Die normierte Kameramatrix bildet neutrale Töne auf neutrale Töne ab. Bei einer unbrauchbaren Matrix verwendet das Programm die Einheitsmatrix und warnt. Für SW wird der Grauwert aus Schritt 8 verwendet. Alle drei Ausgaben enthalten auch bei SW drei RGB-Kanäle mit identischen Grauwerten.
10. **Belichtung und Kontrast.** Die Belichtungskorrektur wirkt pro Pixel mit demselben Faktor auf alle linearen Kanäle. Für die Aufhellung zählt, welcher Kanal zuerst an die Weißgrenze stößt. FilmLab prüft dazu Kamera-RGB und lineares sRGB. Die verwendete Umrechnung nach ProPhoto RGB bildet gewichtete Mittel der sRGB-Kanäle und bleibt damit ebenfalls innerhalb der oberen Grenze. Die Korrektur lässt sich für DNG getrennt ausschalten. Anschließend berechnet FilmLab Kontrast und Farbsättigung in sRGB und überträgt das Ergebnis in die linearen Kamerawerte zurück. Werte außerhalb von 0 bis 1 behalten ihren Abstand zur Grenze.
11. **Entwicklungsdaten.** Jede Ausgabe enthält eine maschinenlesbare ASCII-Zeile in `ImageDescription`, das JPEG zusätzlich in `UserComment`. Sie enthält die Programmversion, Filmart, Herkunft der Filmbasis, `dmin`, `dwhite`, Gamma, Schichtkorrektur `k`, Schwarzpunkt, Farbmatrix oder SW-Gewichte, Kontrast und Sättigung. Die Matrix `alignment` beschreibt die Ausrichtung einschließlich Verschiebung vor Spiegelung und Drehung. `crop_xywh` nennt linke obere Ecke, Breite und Höhe im fertigen Bild. Es folgen die wirksamen Stärken für Belichtung, Kornreduzierung und Nachschärfung, die Korrektur in Blenden (`ev`), die zusätzliche Schattenanhebung (`shadow_lift`), die Abschwächung der Kontrastkurve in Schatten und Lichtern (`shadow_protection`, `highlight_protection`), die Kodierung und bei JPEG die Qualität. `ev` bezeichnet den Wert vor der weichen Abschwächung in Schatten und Lichtern. Bei DNG stehen beide Detailstärken immer auf 0, bei abgeschalteter DNG-Kompensation auch alle Belichtungswerte. Am Ende steht die Begründung für den Zuschnitt.
12. **DNG** (`dng = true`). Das vollständige, ausgerichtete Positiv bleibt als lineares Kamera-RGB erhalten. Standard ist float16 mit verlustfreier Deflate-Kompression, Gleitkomma-Prädiktor und 256 × 256 Pixel großen Kacheln. Schatten unter 0 und Lichter über 1 bleiben innerhalb des darstellbaren Bereichs erhalten. Einzelne Programme begrenzen negative Werte beim Öffnen. Mit `dng_finder_preview = true` erhält Finder ein unkomprimiertes uint16-Bild, das auf 0 bis 1 begrenzt ist. Die erste Seite enthält die beschnittene 8-Bit-sRGB-Vorschau mit bis zu 1024 Pixeln an der langen Kante, das Hauptbild liegt im SubIFD. ColorMatrix1 ist auf D65 normiert, AsShotNeutral ist (1, 1, 1), BaselineExposure ist 0 und die Profilkurve ist linear. Der Bildausschnitt liegt als eingebettete Camera-Raw-Einstellung vor und lässt sich in Lightroom oder Camera Raw bis zum vollen Bild öffnen. Kornreduzierung und Nachschärfung bleiben für DNG und Vorschau immer aus.
13. **Details und TIFF.** Für TIFF und JPEG lässt sich zunächst das Korn in kontrastarmen 3 × 3-Feldern glätten. Ab einer örtlichen Spanne von 0,12 in einem Kanal, gemessen in sRGB-Stufen, bleibt eine Kante geschützt, auch in den Schatten. Anschließend kann die Nachschärfung feine Kontraste im lokalen Wertebereich verstärken. Beide Stärken sind unabhängig und standardmäßig 0. Das TIFF erhält den Ausschnitt in ProPhoto RGB mit 16 Bit je Kanal und eingebettetem ICC-Profil. Der Weg führt über die Kamera-Farbmatrix und eine Bradford-Anpassung von D65 auf D50. Erst im Zielfarbraum werden die Werte begrenzt, mit der ProPhoto-Kurve kodiert und verlustfrei mit Deflate und Prädiktor gespeichert.
14. **JPEG.** Das JPEG enthält den vollständigen Ausschnitt in sRGB mit 8 Bit je Kanal und eingebettetem sRGB-Profil. Die Farbauflösung bleibt vollständig erhalten (4:4:4). `jpeg_quality` legt die Qualität fest, standardmäßig 95 von 100.
15. **EXIF.** Ist exiftool vorhanden, werden die Metadaten des RAW in jede Ausgabe kopiert, und zwar in deren temporäre Datei, bevor sie ihren Namen bekommt (Schritt 16): die EXIF-Tags aus IFD0, ExifIFD und GPS an die Stelle, die der Standard ihnen gibt (`-EXIF:all<IFD0:all` usw.; viele RAW-Formate führen z. B. das Aufnahmedatum in IFD0), alles Übrige (XMP, IPTC) an seine Stelle (`-all:all --EXIF:all`). Nicht kopiert werden IFD1 (es beschreibt das Vorschaubild der Kamera, das nicht übernommen wird), InteropIFD und die IFDs der Rohdaten, außerdem MakerNotes, Orientation, ImageDescription, UserComment, ICC-Profil, Software, ImageWidth/ImageHeight, ExifImageWidth/ExifImageHeight, ColorSpace, WhitePoint, PrimaryChromaticities, Gamma und PrintIM (sie beschreiben das RAW oder das JPEG der Kamera, nicht das beschnittene Bild), Tags, deren Wert unbestimmt ist (FNumber 0/0 bei einem Objektiv ohne Kontakte), ein GPS-Block ohne Position, Camera-Raw-Einstellungen (`XMP-crs`) und den DNG-eigenen Farb-, Darstellungs- und Rohdaten-Tags (`DNG_TAGS` in `fileio/exiftool.py`), damit ein DNG als Eingabe nie seine Kameramatrix, sein Profil, seine Kalibrierung, seine Schwarz-/Weißwerte oder seinen Zuschnitt in unser DNG schreibt: DNGVersion, DNGBackwardVersion, DNGPrivateData, DNGAdobeData, UniqueCameraModel, LocalizedCameraModel, ColorMatrix1, ColorMatrix2, ColorMatrix3, CameraCalibration1, CameraCalibration2, CameraCalibration3, CameraCalibrationSig, ReductionMatrix1, ReductionMatrix2, ReductionMatrix3, ForwardMatrix1, ForwardMatrix2, ForwardMatrix3, CalibrationIlluminant1, CalibrationIlluminant2, CalibrationIlluminant3, IlluminantData1, IlluminantData2, IlluminantData3, AnalogBalance, AsShotNeutral, AsShotWhiteXY, AsShotICCProfile, AsShotPreProfileMatrix, AsShotProfileName, BaselineExposure, BaselineExposureOffset, BaselineNoise, BaselineSharpness, LinearResponseLimit, DefaultBlackRender, NoiseProfile, ProfileName, ProfileCopyright, ProfileEmbedPolicy, ProfileCalibrationSig, ProfileDynamicRange, ProfileGroupName, ProfileType, ProfileGainTableMap, ProfileGainTableMap2, ProfileHueSatMapDims, ProfileHueSatMapData1, ProfileHueSatMapData2, ProfileHueSatMapData3, ProfileHueSatMapEncoding, ProfileLookTableDims, ProfileLookTableData, ProfileLookTableEncoding, ProfileToneCurve, RawToPreviewGain, MakerNoteSafety, OpcodeList1, OpcodeList2, OpcodeList3, ActiveArea, MaskedAreas, BlackLevel, BlackLevelRepeatDim, BlackLevelDeltaH, BlackLevelDeltaV, WhiteLevel, LinearizationTable, ShadowScale, BayerGreenSplit, AntiAliasStrength, ChromaBlurRadius, BestQualityScale, DefaultScale, DefaultCropOrigin, DefaultCropSize, DefaultUserCrop, ColumnInterleaveFactor, RowInterleaveFactor, RawImageDigest, NewRawImageDigest, OriginalRawFileData, OriginalRawFileDigest, RawImageSegmentation, ColorimetricReference, CacheVersion, EnhanceParams, DepthFormat, DepthNear, DepthFar, DepthUnits, DepthMeasureType, SemanticName, SemanticInstanceID, JXLDistance, JXLEffort, JXLDecodeSpeed; Vorschaubilder des RAW werden nicht übernommen (ein Dateimanager zeigte sonst das Negativ): JPEG und TIFF tragen kein eingebettetes Vorschaubild, das DNG seine eigene Vorschau des entwickelten Bildes; Orientation wird auf 1 gesetzt, beim JPEG ColorSpace auf sRGB, beim TIFF auf „Uncalibrated“ für das eingebettete ProPhoto-Profil. Das JPEG bekommt die Tags, die sein Standard verlangt: ExifImageWidth/ExifImageHeight mit der Größe des Bildes selbst und YCbCrPositioning (zentriert). Das TIFF bekommt FlashpixVersion und kein ComponentsConfiguration (das gehört nur ins JPEG). `exiftool -validate -warning -a` kann bei TIFF die Deflate-Kompression beanstanden und bei übernommener GPS-Position das optionale GPSProcessingMethod vermissen. FilmLab ergänzt keine erfundene Angabe. Der Kameraname im DNG ist „Hersteller Modell“; nennt das Modell den Hersteller schon (Canon / Canon EOS R5), steht er nur einmal da. Scheitert exiftool, entsteht die Ausgabe mit den direkt eingebetteten Basisdaten, und das Log nennt die fehlende Übernahme. Auch beschädigte oder unlesbare Kameradaten im RAW verhindern die Entwicklung nicht; dann fehlen nur die betroffenen Angaben.
16. **Schreiben.** Jede Datei wird zuerst als `.<name>.tmp.<pid>.<zufall><endung>` neben dem Ziel angelegt, vollständig geschrieben, um die Metadaten ergänzt (Schritt 15) und auf den Datenträger gesichert (fsync). Erst dann bekommt sie in einem Schritt ihren Namen, und das Programm hält den Nachweis der fertigen Datei fest (Schritt 18); eine halb geschriebene Datei trägt nie den endgültigen Namen. Der Name wird dabei exklusiv vergeben (harter Link, sonst eine leere Platzhalterdatei, die ersetzt wird): Eine Datei, die inzwischen unter diesem Namen entstanden ist, wird nie ersetzt. In dem Fall bekommen alle aktivierten Ausgaben dieses Bildes den nächsten freien Namen (bis zu 5 Versuche).
17. **Archiv.** Original und Begleitdatei (`<name>.xmp`; ein DNG hat keine) werden als Paar nach `Archiv/` verschoben. Teilen sich mehrere RAWs mit gleichem Namensstamm eine Begleitdatei (`bild.arw`, `bild.nef`), geht sie mit dem letzten von ihnen. Archiviert wird nur das RAW, das auch entwickelt wurde: Das Programm hält vor der Analyse fest, welche Datei es ist, und vergleicht das vor dem Archivieren. Wurde sie inzwischen durch einen gleichnamigen neuen Scan ersetzt oder verändert, meldet der Lauf für sie keinen Erfolg, entfernt nur die nachweislich eigenen Ausgaben, und der neue Scan bleibt unverändert im Eingangsordner und wird beim nächsten Lauf entwickelt. Zuerst bekommen beide im Eingangsordner versteckte Namen (`.<Name>.claim.<pid>.<zufall>`): Ein neuer Scan, der während des Verschiebens unter demselben Namen ankommt oder ihn überschreibt, ist damit eine eigene Datei, bleibt liegen und wird beim nächsten Lauf entwickelt. Lässt sich eine der beiden Dateien nicht umbenennen, wird nichts verschoben. Im Archiv bekommen beide den ersten Namensstamm, unter dem für beide Platz ist (`<name>`, `<name>_2` …); ein RAW ohne Begleitdatei nimmt keinen Stamm, zu dem dort schon eine fremde `.xmp` liegt. Der Name wird exklusiv vergeben, auch wenn zwei Läufe gleichzeitig dasselbe Archiv benutzen: auf demselben Laufwerk durch einen harten Link, ohne harte Links (exFAT, manche Netzlaufwerke) durch Umbenennen auf einen Namen, der vorher mit einer leeren Datei reserviert wird. Auf ein anderes Laufwerk wird jede Datei zuerst als `.<Name>.tmp.<pid>.<zufall>` nach `Archiv/` kopiert, auf den Datenträger gesichert (macOS: `F_FULLFSYNC`, wo das Dateisystem es nicht kennt und auf den anderen Systemen `fsync`) und über den ganzen Inhalt mit dem Original verglichen (Prüfsumme); nur eine Kopie, die dem Original gleicht, bekommt den Namen und wird darunter noch einmal verglichen. Danach wird auch der Eintrag im Archivordner gesichert, soweit das Dateisystem es zulässt. Erst wenn beide Dateien nachweislich und gesichert im Archiv liegen, werden die Originale gelöscht; meldet das Sichern einen Schreibfehler, bleiben sie im Eingangsordner. Scheitert vorher etwas, bleibt das Paar im Eingangsordner und die Datei gilt als fehlgeschlagen, zum Beispiel bei einer abweichenden Kopie („Die Kopie stimmt nicht mit dem Original überein oder ließ sich nicht prüfen. …“) oder einer währenddessen veränderten Datei („Die Datei wurde während des Verschiebens verändert …“); die schon geschriebenen Ausgaben werden nach Schritt 18 entfernt. Nach jedem Fehler oder Abbruch bekommt das Paar seine Namen zurück, oder, wenn inzwischen eine andere Datei so heißt, gemeinsam den nächsten freien Stamm (`<name>_2`); die Meldung nennt dann den neuen Namen. Gelingt auch das nicht, bleiben die versteckten Namen, und der nächste Lauf oder der Dienst versucht es erneut; ebenso, wenn das Programm hart beendet wurde. Je nach Zeitpunkt eines Abbruchs liegt eine Datei danach sowohl im Archiv als auch im Eingangsordner (auch die Begleitdatei allein); gelöscht wird dabei nichts. Ist die Eingangsdatei oder ihre Begleitdatei eine symbolische Verknüpfung, wird sie nicht entwickelt und nicht verschoben: Sie bleibt im Eingangsordner, und eine Meldung bittet darum, die Datei selbst hineinzukopieren. Grenzen: Ein Programm, das die Datei schon geöffnet hält, kann sie auch unter dem versteckten Namen noch ändern, und ohne harte Links bleibt zwischen Reservieren und Umbenennen ein kurzer Moment. Erst jetzt gilt die Datei als erledigt (Log-Zeile `OK <name> - <Beschreibung>`). Nach `_Fehler/` (Schritt 18) geht das Paar auf demselben Weg.
18. **Fehler.** Scheitert etwas in den Schritten 1–17, werden die bereits geschriebenen Ausgaben dieser Datei wieder gelöscht – aber nur Dateien, die nachweislich noch die selbst geschriebenen sind. Das Programm merkt sich zu jeder Ausgabe beim Schreiben, welche Datei es war (Laufwerk, Dateinummer des Dateisystems, Größe, Änderungszeit und Zeit der letzten Statusänderung), und vergleicht das vor jedem Löschen; der Dateiname allein genügt nie. Eine Datei, die inzwischen ersetzt oder verändert wurde (auch bei gleicher Größe und gleicher Änderungszeit), eine Verknüpfung unter dem Namen und eine Datei, deren Zustand sich nicht lesen lässt, bleiben liegen; im Zweifel bleibt die Datei. Der Nachweis gilt der fertigen Datei samt Metadaten (Schritt 16): Scheitert das Archivieren, auch mehrmals nacheinander, bleibt kein zusätzlicher Satz Ausgaben in `Fotos/`. Lässt sich eine Datei nicht löschen, bleibt sie liegen; gemeldet wird weiterhin der ursprüngliche Fehler. Ist die Datei selbst schuld (RAW unlesbar oder beschädigt, JPEG lässt sich nicht kodieren, sonstiger Fehler bei Analyse oder Entwicklung), wandert das Original in den Unterordner `_Fehler/` seines Eingangsordners (auf demselben Weg und mit denselben Sicherungen wie ins Archiv, Schritt 17: exklusiv unter einem freien Namen, eine dort inzwischen abgelegte Datei wird nie ersetzt) mit einer Textdatei `<name>.txt`: „<name> konnte nicht verarbeitet werden.“, „Grund: …“ (einfaches Deutsch: RAW unlesbar oder beschädigt, RAW einer Kamera ohne Farbfilter, Bild sieht nach einem Dia aus, Bild von diesem Programm schon entwickelt, sonst „Unerwarteter Fehler.“), „Technisch: …“ (Text der Ausnahme) und „Zeitpunkt: …“. Bei einem Dia ist auch die technische Zeile deutsch und nennt die Messwerte: „sieht nach einem Dia aus (Dichteumfang in Rot 2,31, Grenze 1,70, Orangemaske 0,17); Dias werden nicht unterstützt“; dieselbe Zeile steht hinter dem Dateinamen in der Konsole und im Log. Liegt der Grund in der Umgebung – ein Fehler des Dateisystems (kein Speicherplatz, keine Berechtigung, schreibgeschützt, Lese-/Schreibfehler, Ordner oder Laufwerk nicht mehr da) oder zu wenig Arbeitsspeicher (auch in LibRaw) –, bleibt das Original unverändert im Eingangsordner; das gilt auch, wenn das RAW aus einem dieser Gründe nicht gelesen werden konnte. Eine fehlerhafte Datei hält den Lauf nie an; nur ein voller Datenträger oder ein Ordner bzw. Laufwerk, das während des Laufs verschwindet (z. B. getrenntes externes Laufwerk; vor jeder Datei wird geprüft, ob Eingangsordner, `Fotos/` und `Archiv/` noch da sind), beendet den Lauf: Die übrigen Dateien bleiben unberührt im Eingangsordner, fertige Dateien bleiben fertig; bei einem Lauf über „Negative entwickeln“ oder `rffilmlab run` wartet dann auch der andere Eingangsordner, im Dienst nach einem vollen Datenträger. Die Meldung lautet dann „Kein Speicherplatz mehr frei. Verarbeitung angehalten: …“ bzw. „Ordner oder Laufwerk nicht mehr erreichbar – ist das Laufwerk angeschlossen? Verarbeitung angehalten: …“. Ein RAW, das während des Laufs aus dem Eingangsordner gelöscht wird, wird still übersprungen (nur eine Log-Zeile `SKIPPED <name>`; kein Fehler, keine Meldung). Auch jeder andere Fehler, der auftritt, während einer dieser drei Ordner fehlt, gilt als Fehler der Umgebung; `_Fehler/` wird nie in einem verschwundenen Ordner neu angelegt. Wird das Programm mitten in einer Datei beendet (Update, Abmeldung, Stromausfall), bleibt deren RAW erhalten (während des Verschiebens unter dem versteckten Namen aus Schritt 17). Der nächste Lauf löscht von den schon geschriebenen Ausgaben dieser Datei die, die noch genau so daliegen, wie sie geschrieben wurden, und entwickelt das Bild neu (Merker je Datei in Arbeit im Programmdatenordner unter `pending/`; er nennt nur die Ausgaben, die wirklich geschrieben wurden, jede mit dem Nachweis der geschriebenen Datei, dazu die temporären Dateien, und gilt nur für genau dieses RAW: Hat das RAW inzwischen eine andere Größe oder Änderungszeit, wird nichts gelöscht). Auch hier wird nur gelöscht, was nachweislich noch die selbst geschriebene Datei direkt in `Fotos/` ist: Liegt unter dem Namen einer Ausgabe inzwischen eine andere Datei, bleibt sie, die unveränderten übrigen Ausgaben werden entfernt, und alle Formate des Bildes bekommen gemeinsam den nächsten freien Namen. Ein Merker ohne vollständigen Nachweis (nur Dateinamen, beschädigter Eintrag) löscht nichts. Lässt sich der Zustand einer Ausgabe nicht lesen oder das Löschen wird verweigert, bleibt die Datei liegen, das Log warnt, und der Merker bleibt für den nächsten Lauf, der erneut vergleicht.

Nach dem Lauf: Zusammenfassung im Log, Konsolenausgabe `N umgewandelt, M fehlgeschlagen` (beide Eingangsordner zusammen; Exit-Code 1, wenn etwas fehlschlug) und bei Dateien, die wegen der Umgebung im Eingangsordner blieben, eine Zeile mit dem Grund, z. B. „Kein Speicherplatz mehr frei. Verarbeitung angehalten: 3 Fotos fertig, die übrigen Negative bleiben im Ordner „Negative Farbe“.“ oder „Keine Berechtigung zum Schreiben/Lesen. 1 Negativ bleibt unverändert im Ordner „Negative Farbe“; 11 Fotos fertig.“ Die Meldungen nennen den Eingangsordner des Laufs beim Namen. Mitteilung „N Fotos fertig, M Fehler“, bei Fehlern mit „– Details in Negative Farbe/_Fehler“ (der Eingangsordner mit dem Fehler); blieben Dateien wegen der Umgebung liegen, steht dort stattdessen dieser Grund und danach die Zahl der Dateien in `_Fehler`. Sie erscheint, wenn `notify = true` und etwas verarbeitet wurde; der Watch-Modus zeigt denselben Grund nicht noch einmal, solange kein Bild fertig wird.

### 5. Korrektur im Detail

**Belichtung.** FilmLab vergleicht den Median der linearen Helligkeit mit 18 % Grau. Bei mindestens zwei Bildern mit gemessener Basis orientiert es sich für diese Bilder am gemeinsamen Median, um höchstens eine Drittelblende in Richtung 18 % verschoben. Von einer kleinen Abweichung gleicht FilmLab rund 40 % aus. Die Korrektur nähert sich stetig der Grenze von ±0,5 Blenden. `exposure_compensation` skaliert diesen Wert. Diese Korrektur klingt in den tiefsten Schatten und hellsten Lichtern weich aus.

**Schatten bei Gegenlicht.** Kleine Fenster können den hellsten Teil eines Bildes ausmachen und im 95. Perzentil trotzdem fehlen. FilmLab prüft daher auch, wie viele benachbarte Messpunkte gemeinsam deutlich heller als der Median sind. Jeweils vier Punkte in einem 2 × 2-Feld müssen zusammenpassen. Für größere Lichtflächen zählt zusätzlich der Abstand zwischen Median und 95. Perzentil. Die Anhebung setzt tiefe Schatten mit messbarer Zeichnung über der Filmbasis voraus. Um Filmkorn von größeren Helligkeitsunterschieden zu unterscheiden, mittelt FilmLab nur für die Messung über 4 × 4 Punkte.

Die zusätzliche Tonwertkurve kann Schatten um mehr als eine halbe Blende aufhellen. Dieselbe Kurve gilt im ganzen Bild. Sie richtet sich nach der Helligkeit des Pixels und nicht nach seinem dunkelsten Farbkanal: Ein warm oder kühl beleuchteter Raum wird vergleichbar mit einem neutral beleuchteten aufgehellt. Die Reihenfolge der Helligkeiten bleibt erhalten. Schwarz und Weiß bleiben fest, die RGB-Kanäle erhalten pro Pixel denselben Faktor. `exposure_compensation` regelt Belichtung, Schattenanhebung und den zugehörigen Kontrastschutz gemeinsam. `dng_exposure_compensation = false` schaltet alle drei für DNG und Vorschau aus.

**Kontrast und Sättigung** gelten für alle Formate.

- **Grundwert** für jedes Bild: `contrast` (0,30) und `saturation` (1,0, also keine Zugabe). Das neutrale Bild ist szenenlinear und wirkt ohne Wiedergabekurve flau; Kamera-JPEGs und Entwicklungsprogramme legen aus demselben Grund eine Kontrastkurve darüber. Die Farbe bleibt dagegen so, wie der Film sie liefert: Ein farbkräftiger Film unter Sonne ist ohne Zugabe schon satt, und ein blasses Bild bekommt die gemessene Zugabe (unten). Wer jedem Farbbild mehr Farbe geben will, setzt `saturation` höher.
- **Zugabe** für flaue oder blasse Rollen, aus den Messwerten unten.

**Eingaben der Zugabe.** Zwei Messwerte je Bild, gemessen auf dem neutralen sRGB-Vorschaubild des Zuschnitts (nach Farbübergang, Schwarzpunkt, Kameramatrix und sRGB-Kurve; Schritt 2.17 bzw. Schritt 3.3 mit neu gemessenem k) im inneren Fenster (`measure_inset`), jedes 4. Pixel (`SAMPLE_STEP`), Werte auf 0–1 begrenzt:

- **Spread** = 95-%- minus 5-%-Perzentil der Luminanz (Gewichte 0,2126, 0,7152, 0,0722).
- **Chroma** = Mittel von (größter − kleinster Kanal) je Pixel; bei SW 0.

**Rollen-Gruppe.** Spread und Chroma, aus denen die Zugabe folgt, sind der Median über alle Bilder der Gruppe (Bilder mit High-Key-Fallback zählen nicht, solange die Gruppe andere hat); ein Einzelbild nutzt seine eigenen Werte. Alle Bilder einer Gruppe bekommen damit dieselben Parameter, und eine Rolle sieht gleichmäßig aus.

**Formeln und Konstanten** (alle in `core/look.py`):

| Schritt | Formel | Konstanten |
|---------|--------|------------|
| Kontrast | s = min(`MAX_TOTAL_CONTRAST`, `contrast` + Stärke · clip(`SPREAD_TARGET` − Spread, 0, `MAX_CONTRAST`)) | `SPREAD_TARGET` = 0.70, `MAX_CONTRAST` = 0.35, `MAX_TOTAL_CONTRAST` = 0.8 |
| Stärke der Zugabe | Farbe 1.0, SW 0.5 | `COLOR_STRENGTH`, `BW_STRENGTH` |
| S-Kurve | y = (1 − s) · x + s · x² / (x² + (1 − x)²), für die sRGB-kodierte Helligkeit | – |
| Sättigung (nur Farbe) | sat = min(`MAX_TOTAL_SATURATION`, `saturation` · clip(1 + `SAT_GAIN` · (`CHROMA_TARGET` − Chroma), 1, `MAX_SATURATION`)) | `CHROMA_TARGET` = 0.10, `SAT_GAIN` = 1.5, `MAX_SATURATION` = 1.15, `MAX_TOTAL_SATURATION` = 1.6 |
| Chroma-Gewichtung | c = größter − kleinster Kanal; Faktor = 1 + (sat − 1) · (1 − clip(c / `CHROMA_FULL`, 0, 1)); y = L + (x − L) · Faktor | `CHROMA_FULL` = 0.5 |

Die S-Kurve lässt 0, 0,5 und 1 unverändert. Ohne Belichtungsausgleich beträgt ihre Steigung in der Mitte 1 + s und an beiden Enden 1 − s. Hebt FilmLab die Schatten an, schwächt es die anschließende Abdunklung durch die S-Kurve ab. Senkt es die Helligkeit, begrenzt es entsprechend die Aufhellung der hellen Tonwerte. Der Übergang läuft über 0,125 sRGB-Einheiten jenseits der Kurvenmitte weich aus. Eine gemeinsame Referenz für die Gruppe schützt die Abstufungen einer Belichtungsreihe.

Bei Farbe wirkt die Kurve auf die kodierte Helligkeit. Alle linearen RGB-Kanäle erhalten denselben Faktor, der zum hellsten Kanal hin ausläuft. Dadurch bleibt beim Kontrastschritt das Farbverhältnis erhalten. Die Sättigung wirkt nur auf blasse Pixel voll. Erst bei der Ausgabe in den jeweiligen Zielfarbraum werden die Rasterwerte begrenzt.

Der Belichtungsregler beeinflusst den Weißabgleich nicht. Ein Einzelbild ohne verlässliche Referenz lässt keine eindeutige Unterscheidung zwischen dunklem Motiv und Fehlbelichtung zu.

**Wirkung an Beispielbildern** mit den Standardwerten (beschrieben nur durch ihre Messwerte; Zahlen aus den Formeln oben):

| Beispielbild | Spread | Chroma | Kontrast s | Sättigung |
|--------------|--------|--------|------------|-----------|
| Normales Farbnegativ mit vollem Tonumfang | 0.75 | 0.15 | 0.30 (nur Grundwert) | 1.00 |
| Leicht flaues Farbnegativ | 0.60 | 0.08 | 0.40 | 1.03 |
| Flaues, blasses Farbnegativ | 0.50 | 0.04 | 0.50 | 1.09 |
| Sehr flaues, farbarmes Farbnegativ | 0.30 | 0.02 | 0.65 | 1.12 |
| Flaues SW-Negativ (halbe Zugabe) | 0.50 | – | 0.40 | – |

Bei s = 0,30 wird der Grauwert 0,25 zu 0,205 und 0,75 zu 0,795, 0,50 bleibt 0,50. Bei Sättigung 1,09 wächst der Abstand eines blassen Pixels (c = 0,05) zu seinem Grauwert L um den Faktor 1,081; ein kräftiges (c ≥ 0,5) bleibt unverändert.

### Was das Programm nicht tut

- Keine KI, keine trainierten Modelle, keine Cloud. Einziger Netzwerkzugriff ist die Frage nach einer neuen Version (`update_check`, abschaltbar).
- Keine automatische Lageerkennung: `rotate`/`mirror` gelten für alle Dateien gleich (ein Wert je Scan-Aufbau).
- Keine Erkennung von Farbe oder Schwarzweiß am Bild: Der Eingangsordner legt es fest. Ein Farbnegativ in `Negative SW/` wird grau entwickelt, ein Schwarzweiß-Negativ in `Negative Farbe/` als Farbe (es kann einen Farbstich zeigen) und kann dort als Dia abgewiesen werden; der Kontaktabzug weist nur in klaren Fällen darauf hin (Schritt 2.16).
- Keine Staub- oder Kratzerretusche. Feine Linien, Lichtreflexe und Sterne können wie Defekte aussehen.
- Kornreduzierung und Nachschärfung wirken nur auf TIFF und JPEG, wenn die jeweilige Stärke größer als 0 ist.
- Perspektivkorrektur ist standardmäßig ausgeschaltet. Fehlen belastbare Kanten, bleibt die Perspektive auch bei eingeschalteter Option unverändert.
- Keine manuellen Korrekturen je Bild außer einem vorab gesetzten Zuschnitt (Schritt 2.2a) und keine Bedienoberfläche; Feinarbeit erfolgt danach im DNG mit einem Programm nach Wahl.
- Kein Diafilm (Positive) und keine Filmprofile. Ein Scan im Eingang für Farbnegative, der nach einem Farbdia aussieht, wird nicht entwickelt und landet mit diesem Grund in `_Fehler/`; im Zweifel wird er entwickelt und gekennzeichnet (Schritt 2.16). Die Prüfung erkennt nicht jedes Dia (wenig Kontrast, nur eine Farbe, SW-Dias, Nachtaufnahmen, Silhouetten) und kann ein Farbnegativ für ein Dia halten: eines mit steiler Gradation ohne Orangemaske (als Negativ entwickelter Diafilm, Filme ohne Maske) oder eines, das um etwa drei Blenden überbelichtet ist und ein helles Motiv zeigt (`slide_reject = false`). Die Grenze `slide_range` stützt sich auf ein Modell und auf echte Negative; an echten Dias ist sie nicht erprobt. Die Reserve ist klein: Der größte an einem echten Farbnegativ gemessene Rot-Umfang liegt bei 1,32, der Zweifel beginnt bei 1,4.
- Keine RAW-Dateien von Kameras ohne Farbfilter (Monochrom-Sensor): Sie landen mit diesem Grund in `_Fehler/`.
- Zeigt ein Scan mehrere Bildfelder, wird nur das breiteste ausgegeben.
- Bei verdeckten Bildgrenzen, sehr stark abgerundeten Masken oder viel blankem Licht können Bild und Rand nicht immer sicher unterschieden werden. Die markierten Ausschnitte im Kontaktabzug prüfen. Das vollständige Bild bleibt im DNG verfügbar.
- Licht neben dem Film (Schritt 2.4) wird an den klaren geraden Linien des Films erkannt. Nicht unterscheidbar bleibt: ein Scan, in dem die Linien aus blankem Licht die des Films überstimmen (etwa ein einzelnes Bild mit Licht an zwei Seiten und nur einem sichtbaren Filmrand; das Licht gilt dann als Filmbasis, das Bild bekommt einen Farbstich oder wird zu hell); ein Motiv mit mehr klaren geraden Linien gleicher Dichte quer über das ganze Bild, als der Film von seiner Basis zeigt; Licht neben einem Film, wenn kein Halter im Bild ist und das Licht breiter ist als 2 % der langen Kante.
- Zuschnitt, bekannte Fälle:
  - Ein Steg zwischen zwei Bildern, der schmaler ist als die Unschärfe der Aufnahme (0,5 % der Bildlänge bei 3 Pixeln Unschärfe), ist im Bild nicht mehr zu sehen: Das Bildfeld kann dann mit einem Streifen des Nachbarbilds in einem falschen Format als sicher gelten (Schritt 2.8a). In einer Rolle mit mindestens vier Bildern fängt der Rollen-Kontext das ab (Schritt 3.6); ein einzeln nachkommendes Bild hat keine Rollenmehrheit.
  - Eine klare, durchgehende Linie im Motiv näher als 4 % am Bildrand (Horizont, Hauskante) sieht aus wie der Steg vor einem Streifen des Nachbarbilds. Sie gilt nur dann als Motiv, wenn das ganze Bildfeld sein Format deutlich besser trifft als das an der Linie geschnittene (Schritt 2.8a). Liegt sie näher als etwa 1 % am Rand oder trifft schon das ganze Bildfeld kein Format (etwa weil das Halterfenster es beschneidet), wird an ihr geschnitten, und das Ergebnis kann als sicher gelten.
  - Sehr dichte Bildteile am Bildrand (im Negativ: ein heller Himmel), die dichter sind als die Grenze zum Halter (`holder_delta`), gelten als Halter. Das Bild wird dort abgeschnitten und kann trotzdem als sicher gelten; als Filmbasis kann dabei blankes Licht gemessen werden (Farbstich).
  - Das Fenster eines Halters braucht ringsum etwas Abstand zum Rand der Aufnahme. Füllt es die Aufnahme fast ganz, bleibt der Zuschnitt unsicher, und die Filmbasis kann falsch gemessen werden; ragt das Bild über die Aufnahme hinaus, fehlt der Rand und das Ergebnis kann trotzdem als sicher gelten.
  - Das Format der Rolle (ab 75 % der sicheren Bilder) und der Hinweis zur Bildgröße (ab 6 %) sind gesetzte Werte; an einer echten Rolle mit gemischten Formaten sind sie nicht erprobt.
  - Das Programm geht von einem Format je Rolle aus. Ein Bild, das kleiner gemessen wird als die Rolle (meist ein kaum belichteter Bildrand), gilt als Messfehler und wird auf das Bildfeld der Rolle erweitert (Schritt 3.6); ein absichtlich kleineres Bild in einer sonst einheitlichen Rolle bekommt so den Rand dazu.
  - Ein einzelnes Bild ohne Rolle aus einem fremden Halter kann falsch zugeschnitten werden, ohne dass das Programm warnt (an zwei Einzelbildern beobachtet, deren Format ohne Rolle nicht zu entscheiden ist). Korrigiert wird im DNG, das den vollen Scan mit zurücksetzbarem Zuschnitt enthält.
- Keine Unterordner: nur Dateien direkt in den Eingangsordnern werden verarbeitet.
- XMP-Begleitdateien: Gelesen wird nur der Zuschnitt (Schritt 2.2a), geschrieben wird keine. Lightroom schreibt den Zuschnitt erst mit „Metadaten in Datei speichern“ in die Datei (DNG) oder in die Begleitdatei; ein Zuschnitt, der nur im Katalog steht, kommt nicht an. Der übernommene Zuschnitt ist an Dateien aus Lightroom nicht erprobt (Lage der Werte und Drehsinn des Winkels folgen der Beschreibung des Formats); schneidet Lightroom den Rand eines RAW anders ab als LibRaw, kann er um wenige Pixel versetzt sein.

## Ausgaben

In `Fotos/` entsteht je RAW eine Datei pro aktiviertem Format. Beispiel für `<name>` ist `Repro_2026-12-19_09-03-07_1`.

| Datei | Inhalt | Zuschnitt | Farbe | Korrektur | Größe je Megapixel |
|-------|--------|-----------|-------|-----------|--------------------|
| `<name>.dng` | linear, float16 Deflate ohne Begrenzung auf 0–1 (oder uint16 unkomprimiert, 0–1), eingebettete Vorschau | voller Scan, Zuschnitt als zurücksetzbare Einstellung | Kamera-RGB mit Farbmatrix und linearem Profil | Belichtung separat schaltbar, ohne Kornreduzierung und Nachschärfung | ca. 3,6 MB (uint16: ca. 6,1 MB) |
| `<name>.tif` | 16 Bit je Kanal, Deflate | beschnitten | ProPhoto RGB mit ICC-Profil | Abschnitt 5 und optionale Details | ca. 3,3 MB |
| `<name>.jpg` | 8 Bit je Kanal, Qualität 95, 4:4:4 | beschnitten | sRGB mit ICC-Profil | wie TIFF | ca. 0,3–0,5 MB |

Die Dateigröße hängt von Auflösung und Bildinhalt ab. Sämtliche Formate eines Scans verwenden denselben Stamm `Repro_YYYY-MM-DD_HH-MM-SS_C`. Datum und Uhrzeit stammen von der Scankamera. Der Zähler `C` beginnt für jede Sekunde bei 1. Ist eine Endung bereits belegt, wechselt der gesamte Satz auf die nächste freie Nummer. Ohne verwertbare Aufnahmezeit bleibt der ursprüngliche Dateistamm erhalten, bei Bedarf mit `_2`, `_3` usw. Die Originale in `Archiv/` behalten unabhängig davon ihren Namen, soweit er frei ist.

### Metadaten

Ist exiftool vorhanden, übernimmt jede Ausgabe (DNG, TIFF, JPEG) die Metadaten des RAW (Schritt 4.15). Dazu gehören, soweit die Kamera sie einträgt, die Seriennummern von Kamera und Objektiv, der Besitzername und die GPS-Position. Wer Bilder weitergibt und das nicht möchte, entfernt diese Angaben vorher aus der Kopie, die er weitergibt, zum Beispiel mit exiftool:

```bash
exiftool -overwrite_original -gps:all= -SerialNumber= -LensSerialNumber= -OwnerName= bild.jpg
```

Die Entwicklungsdaten und die von LibRaw gemeldeten Aufnahmedaten bleiben auch ohne exiftool oder bei einem Kopierfehler erhalten. FilmLab schreibt die Basisdaten zu Aufnahmezeit, Belichtungszeit, Blende, ISO und Brennweite. Bei RAWs im TIFF-Format liest es zusätzlich Hersteller und Modell aus dem Hauptverzeichnis, soweit verfügbar. Für weitere Angaben wie GPS ist exiftool erforderlich. `exiftool -validate` kann bei TIFF die Deflate-Kompression und bei DNG den Verweistyp des Hauptbilds melden.

### Kontaktabzug

Bei `contact_sheet = true` erzeugt jeder Lauf mit erfolgreichen Entwicklungen einen Kontaktabzug in `Fotos/`. Der manuelle Lauf zeigt die Bilder beider Eingänge zusammen. Im Automatikbetrieb bildet jede Gruppe neu eingetroffener Dateien eines Eingangs einen eigenen Lauf. Die Datei heißt `_Kontaktabzug JJJJ-MM-TT HH-MM.jpg` nach Ortszeit zum Laufende und erhält bei Bedarf einen Zähler. Jedes Bild erscheint genau einmal mit Dateinamen. Als Quelle dient in dieser Reihenfolge das JPEG, die eingebettete DNG-Vorschau oder das farbverwaltete TIFF. Der Kontaktabzug zeigt bis zu sechs Bilder pro Zeile mit je 320 × 240 Pixeln Platz. Ab 301 Bildern entstehen mehrere Teile in Namensreihenfolge.

Ein oranger Rahmen und ein mehrzeiliger deutscher Hinweis kennzeichnen Bilder zur Kontrolle, etwa „Beschnitt prüfen – linke Bildkante unsicher“. Weitere Hinweise betreffen die Herkunft der Filmbasis, abweichende Bildformate und Widersprüche zum gewählten Filmtyp. Ein aus der Datei übernommener Ausschnitt allein erscheint als sachlicher Hinweis ohne Rahmen. Fehler beim Schreiben des Kontaktabzugs stehen im Protokoll und lassen die Einzelbilder unberührt.

### Warum dieser Zuschnitt?

Jedes Bild nennt den Grund für Zuschnitt und Drehung, im Log und in den Dateien. Mit `-v` zeigt die Konsole eine Zeile pro Datei, die Log-Datei hat sie immer (INFO):

```
scan_0001.ARW: crop 6178×6178 — rotated 0.54° (frame edges); snapped to 1:1; width: left edge + right edge anchored, excess 4.3 % of the width taken from the left
```

Die Größe ist die Ausgabegröße in Pixeln. Der Grund nennt in dieser Reihenfolge nur das, was zutrifft: die Drehung (`rotated 0.54° (frame edges)`, `rotated 0.21° (film outline)`, `not rotated (abs angle 0.12° < 0.2°)`, `rotated pass uncertain, kept unrotated`), `bare light (no film) ignored for the film base`, `translucent holder strips removed (left 4.2 %, right 7.3 % of the image side)`, `patches of bare light inside the film (perforation?): …`, das Format (`snapped to 3:2` oder `no format (crop uncertain, full film area kept)`) und je Achse, welche Bildkanten verankert waren und wo der Überschuss abgenommen wurde (`height: bottom edge anchored, excess 3.2 % of the height taken from the top`). Hat der Rollen-Kontext das Bildfeld ersetzt, folgt `frame size of the roll (3:2) used instead of the frame's own (6x7)` oder `format of the roll (1:1) found in the picture and used instead of the frame's own (6x7)`; hat er es nur als unsicher eingestuft, `format (6x7) is not the roll's (1:1) and the roll's frame was not found in the picture: crop uncertain`. Ein Zuschnitt aus der Datei hat als einzigen Grund `crop taken from the file` (Schritt 2.2a). Größen im Grund sind Prozent der Bildseite entlang dieser Achse. Derselbe Text steht in der Bildbeschreibung von DNG, TIFF und JPEG nach `crop: ` (z. B. im exiftool-Feld `ImageDescription`; das Gradzeichen erscheint dort als `deg`).

Log-Datei und Dateien führen Grund und Beschreibung in diesem englischen Wortlaut. Die Konsole zeigt beides deutsch: die Zeile oben als `scan_0001.ARW: Zuschnitt 6178×6178 — um 0,54° gedreht (nach den Bildkanten); Format 1:1; Breite: Kante links und rechts verankert, Überschuss 4,3 % der Breite links abgenommen`, die Beschreibung nach „Fertig:“ als `rffilmlab 26.12.0 | Farbe | Filmbasis 0,415 / 0,437 / 0,908 | Filmbasis aus dem Bild | Zuschnitt 1:1 | Farbübergang: R ×1,102 B ×0,874 (Bild und Rolle)`.

## Befehle und Optionen

| Befehl / Option | Beschreibung |
|-----------------|--------------|
| `rffilmlab` | Ohne Befehl: beide Eingangsordner einmal verarbeiten (wie `run`) |
| `rffilmlab run` | Beide Eingangsordner einmal verarbeiten, zuerst `Negative Farbe/`, dann `Negative SW/` |
| `rffilmlab watch` | Dauerhaft laufen und neue Dateien verarbeiten (Strg+C beendet) |
| `rffilmlab service install` | Hintergrunddienst einrichten und starten |
| `rffilmlab service status` | Zeigen, ob der Dienst eingerichtet ist und läuft, die beiden Log-Dateien und welches exiftool benutzt wird |
| `service status --summary` | Für Installer und Starter: gibt nur die Zeilen `service=<absent\|installed\|running\|stopped>` (nicht eingerichtet; eingerichtet, Lauf unbekannt; läuft; läuft nicht) und `exiftool=<Pfad oder leer>` aus |
| `rffilmlab service uninstall` | Hintergrunddienst entfernen |
| `rffilmlab config init --negative PATH --photos PATH --archive PATH [--negative-bw PATH] [--off SCHALTER]… [--expert-reset]` | Vollständige Konfiguration mit diesen Ordnern schreiben (`--negative`: Eingang für Farbnegative; `--negative-bw`: Eingang für Schwarzweiß-Negative, ohne Angabe `Negative SW` neben dem Eingangsordner für Farbnegative, den die Konfiguration nennt); eine vorhandene behält Ordner und Werte und bekommt nur fehlende Schlüssel dazu. `--off` (mehrfach) setzt `dng`, `tiff`, `jpeg`, `contact_sheet`, `service` oder `update_check` auf `false`; `--expert-reset` setzt alle [Experten-Schwellen](#experten-schwellen) auf den Standard. Legt die konfigurierten Ordner an; gibt `config=`, `status=created\|completed\|kept` (neu angelegt, ergänzt, unverändert), `negative=`, `negative_bw=`, `photos=`, `archive=` und je Schalter `<schalter>=true\|false` aus |
| `--config PATH` | Pfad der Konfigurationsdatei |
| `-Q`, `--silent` | Keine Konsolenausgabe (die Log-Datei wird weiter geschrieben) |
| `-v`, `--verbose` | Mehr Ausgabe (je Datei Zuschnittsgröße und Grund des Zuschnitts) |
| `-vv`, `--debug` | Debug-Ausgabe (auch in der Log-Datei) |
| `-V`, `--version` | Version anzeigen und beenden |
| `--help` | Hilfe (auch nach jedem Befehl) |
| `run --negative PATH` | Eingangsordner der Farbnegative (überschreibt `negative_dir`) |
| `run --negative-bw PATH` | Eingangsordner der Schwarzweiß-Negative (überschreibt `negative_bw_dir`) |
| `run --archive PATH` | Archivordner (überschreibt `archive_dir`) |
| `run --photos PATH` | Ausgabeordner (überschreibt `photos_dir`) |
| `run --dng` / `--no-dng` | Überschreibt `dng` |
| `run --tiff` / `--no-tiff` | Überschreibt `tiff` |
| `run --jpeg` / `--no-jpeg` | Überschreibt `jpeg` |
| `run --dng-finder-preview` / `--no-dng-finder-preview` | Überschreibt `dng_finder_preview` |
| `run --summary` | Für Starter: gibt die Zeile `processed=<n> failed=<m> busy=<0\|1>` aus (verarbeitet, fehlgeschlagen, je für beide Eingangsordner zusammen; Ordner belegt, nur wenn deshalb nichts verarbeitet wurde), davor nur bei Bedarf je Problem der Selbstprüfung `check=<Text>` und bei einer neuen Version `update=<Version>`; keine Desktop-Mitteilung. Blieben Dateien wegen der Umgebung im Eingangsordner (z. B. Speicher voll), statt der Zeile `Error: <Grund>` mit Exit-Code 1 |

Jeder Lauf (`run`, ohne Befehl) gleicht vorher den Hintergrunddienst mit dem Schalter `service` ab, prüft sich still selbst (Probleme als eigene Zeilen, nicht mit `-Q`; ist ein Ordner nicht benutzbar, `Fehler: …` und kein Lauf; mit `--summary` beginnt die Zeile mit `Error: `, dem Kennzeichen für die Starter) und gibt bei einer neuen Version eine Zeile `Neue Version X verfügbar: https://github.com/jcmx9/real-fast-filmlab#update` aus. Globale Optionen (`--config`, `-Q`, `-v`, `-vv`) stehen vor dem Befehl, z. B. `rffilmlab -v run --photos ~/Film/Fotos --no-dng`. Exit-Codes: 0 = alles erledigt (auch wenn der Ordner belegt war), 1 = mindestens eine Datei fehlgeschlagen oder Konfigurations- bzw. Ordnerfehler. Mit `run --summary` steht das Ergebnis in der Zeile; der Exit-Code ist dann nur bei einem Fehler vor der Verarbeitung (z. B. Konfiguration, Ordner nicht erreichbar) oder bei Dateien, die wegen der Umgebung im Eingangsordner blieben, 1. Fehler des Betriebssystems erscheinen immer als eine Zeile `Fehler: …`, nie als Python-Traceback.

**Sprache.** Was die Konsole zeigt, ist deutsch: die Hilfe, die Meldungen zu einem falschen Aufruf, Fehler, Hinweise und die Meldungen eines Laufs (`cli_text.py`). Englisch bleiben mit Absicht: die Namen der Befehle, Optionen und Konfigurationsschlüssel; die Zeilen für Starter und Installer (`--summary`: `processed=…`, `check=…`, `update=…`, `Error: …`, `service=…`; `config init`: `status=created` usw.); die Log-Dateien (dieselben Meldungen auf Englisch, für Fehlerberichte); die Beschreibung der Verarbeitung und der Grund des Zuschnitts (sie stehen als ASCII-Text in den Dateien); die Zeile „Technisch:“ einer `.txt`-Begründung und Texte des Betriebssystems oder anderer Programme, die eine Meldung in Klammern zitiert; die Debug-Ausgabe (`-vv`).

## Unterstützte Kameras und Formate

Alles, was LibRaw 0.22 liest, mit den Endungen `.arw .sr2 .raf .nef .nrw .cr2 .cr3 .orf .rw2 .pef .srw .dng`. Das Sensorformat der Kamera spielt keine Rolle: Erkannt wird das Bildfeld auf dem Film.

## Fehlersuche

- **Eine Datei liegt in `_Fehler/` eines Eingangsordners (z. B. `Negative Farbe/_Fehler/`):** Die `.txt` daneben nennt den Grund. Nach Behebung der Ursache das RAW zurück in den Eingangsordner schieben.
- **„Ordner nicht erreichbar“, „Ordner oder Laufwerk nicht mehr erreichbar“, „Kein Speicherplatz mehr frei“ oder „Keine Berechtigung“:** Laufwerk anschließen, Platz schaffen oder die Berechtigung prüfen (macOS: Systemeinstellungen › Datenschutz & Sicherheit, z. B. „Festplattenvollzugriff“ oder „Wechselmedien“ für den Dienst). Die RAW-Dateien liegen unverändert im Eingangsordner; danach „Negative entwickeln“ starten. Nach „Kein Speicherplatz mehr frei“ versucht der Dienst sie automatisch erneut, sobald mindestens 1 GB mehr frei ist (spätestens nach 10 Minuten), nach „Ordner oder Laufwerk nicht mehr erreichbar“ beim nächsten Lauf, sobald die Ordner wieder erreichbar sind; sonst nimmt er sie erst wieder auf, wenn sie sich ändern oder er neu gestartet wird.
- **Es passiert nichts:** `rffilmlab service status` zeigt, ob der Dienst läuft und wo die Log-Datei liegt. Ohne Dienst: `rffilmlab run` von Hand starten.
- **Fehlermeldung zur Konfiguration:** Sie nennt den fehlenden oder falschen Schlüssel und den Pfad der Konfigurationsdatei.
- **„Der Dienst verarbeitet gerade …“:** Ein anderer Lauf arbeitet am Ordner; später erneut versuchen.
- **Bilder stehen Kopf, liegen quer oder sind gespiegelt:** `rotate` und/oder `mirror` setzen und neu verarbeiten. Die Lage-Markierung der Kamera wird nicht ausgewertet; ein Wert je Scan-Aufbau genügt.
- **Bilder wirken zu hart oder zu flau, zu bunt oder zu blass:** `contrast` und `saturation` ändern (Abschnitt 5) und neu verarbeiten.
- **Helle Bildecken.** Gleichmäßigkeit der Lichtquelle und Blende beim Scannen prüfen. FilmLab gleicht Helligkeitsunterschiede im Scan nicht räumlich aus.
- **Hinweis „Die Scans sind dunkel belichtet“ oder „… zu hell belichtet“:** die Belichtung beim Abfotografieren anpassen (Schritt 3.7); die Bilder dieses Laufs sind trotzdem entwickelt.
- **Ein Negativ liegt mit „sieht nach einem Dia aus“ in `_Fehler/`, oder der Lauf meldet „… sieht nach einem Dia aus … bitte prüfen“:** Das Bild hat einen ungewöhnlich großen Dichteumfang (Schritt 2.16). Ist es ein Schwarzweiß-Negativ: Es gehört nach `Negative SW/`, dort gibt es diese Prüfung nicht (die Begründung sagt es: „Schwarzweiß-Negative gehören in den Ordner für Schwarzweißfilm: Dort gibt es diese Prüfung nicht.“). Ist es ein Farbnegativ: `slide_reject = false` setzen (das Bild wird entwickelt und nur gekennzeichnet) oder die Prüfung mit `slide_range = 0` abschalten, die Datei aus `_Fehler/` zurück in den Eingangsordner legen. Ist es ein Dia: Dias werden nicht unterstützt.
- **Ein Schwarzweißfilm hat einen Farbstich, ein Farbfilm ist grau, oder der Kontaktabzug sagt „sieht schwarzweiß aus“ bzw. „sieht farbig aus“:** Der Film lag im falschen Eingangsordner; der Ordner legt fest, wie entwickelt wird. Die RAW-Dateien aus `Archiv/` in den richtigen Ordner schieben (`Negative SW/` für Schwarzweißfilm, `Negative Farbe/` für Farbfilm); die neuen Ergebnisse bekommen die nächste freie Nummer, die vorhandenen bleiben. Stimmt der Ordner (z. B. ein fast farbloses Motiv auf Farbfilm), ist nichts zu tun.
- **Zuschnitt falsch:** Im DNG lässt sich der Zuschnitt in Lightroom/Camera Raw zurücksetzen. `crop=uncertain` in der Beschreibung heißt: Die Erkennung war unsicher und hat den ganzen Filmstreifen verwendet, oder das Bild hat ein anderes Format als die klare Mehrheit seiner Rolle und behält seinen eigenen Zuschnitt (Schritt 3.6); der Grund nach `crop: ` nennt, welcher Fall es ist. Oder den Zuschnitt vorab von Hand setzen und das RAW neu verarbeiten (Abschnitt „Ordner und täglicher Gebrauch“).
- **Unvollständige Kameradaten.** `rffilmlab service status` zeigt den Pfad zu exiftool. Ist `exiftool_path` gesetzt, gilt nur dieser Pfad. Andernfalls sucht FilmLab zuerst im `PATH` und dann im Programmdatenordner. Bei Bedarf exiftool installieren oder `exiftool_path` berichtigen.

Log-Dateien: `rffilmlab.log` (Hintergrunddienst) und `rffilmlab-run.log` (einzelne Läufe: „Negative entwickeln“, `rffilmlab run`), getrennt, damit sich zwei gleichzeitig laufende Prozesse nicht in die Quere kommen; je bis zu 6 Dateien (die aktuelle und 5 ältere) zu je 5 MB im Wechsel. Unter macOS zusätzlich `service.out.log`/`service.err.log` des Dienstes.

| System | Ordner |
|--------|--------|
| macOS | `~/Library/Logs/real-fast-filmlab/` |
| Linux | `~/.local/state/real-fast-filmlab/log/` |
| Windows | `%LOCALAPPDATA%\real-fast-filmlab\Logs\` |

## Entwicklung

```bash
git clone git@github.com:jcmx9/real-fast-filmlab.git
```

```bash
cd real-fast-filmlab && uv sync
```

```bash
uv run ruff check --fix . && uv run ruff format . && uv run mypy src/
```

Entwicklungsläufe nutzen immer einen isolierten App-Ordner, damit eine echte Installation unberührt bleibt (Konfiguration, Logs, Daten, exiftool und Dienstdateien liegen dann darunter; Dienstbefehle wie `launchctl` werden nicht ausgeführt, nur angezeigt):

```bash
RFFILMLAB_HOME=.devhome uv run rffilmlab --help
```

Die Umgebungsvariable `RFFILMLAB_HOME` verlegt alle Programmordner nach `<RFFILMLAB_HOME>/config`, `log`, `data` und `service`. Der Ordner `.devhome/` ist von Git ausgeschlossen. Für die Entwicklung nie `uv tool install` verwenden: Das würde eine echte Installation überschreiben.

Die Testsuite wird getrennt gepflegt und nicht veröffentlicht; dieses Repository enthält nur den Quellcode.

## Versionierung

Das Projekt nutzt [CalVer](https://calver.org/) im Format `YY.M.MICRO` (z. B. `26.12.0`); Entwicklungsversionen tragen `.devN`. Die Version setzt `scripts/release.sh <Version>` mit [bump-my-version](https://github.com/callowayproject/bump-my-version) in allen Dateien und prüft sie mit `scripts/check_release.sh`.

## Mitwirken

Siehe [CONTRIBUTING.md](CONTRIBUTING.md). Kurzfassung: Branch von `main` abzweigen, mit Conventional Commits committen, Pull Request gegen `main` öffnen.

## Sicherheit

Sicherheitslücken bitte **nicht** über öffentliche Issues melden. Siehe [SECURITY.md](SECURITY.md).

## Changelog

Siehe [CHANGELOG.md](CHANGELOG.md).

## Lizenz

MIT, siehe [LICENSE](LICENSE). Die Lizenzen der verwendeten Bibliotheken, auch der in ihren Paketen mitgelieferten, stehen in [THIRD_PARTY.md](THIRD_PARTY.md).
