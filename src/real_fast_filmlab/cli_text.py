"""German wording for what the user reads on the console.

Texts that arise in German (help texts of the options, reasons, hints) stand
where they arise. This module holds the wording of everything else, in one
place each:

- what typer and click say themselves (`CLICK_TEXTS`, `CLICK_PLURALS`,
  `TYPER_TEXTS`, `METAVARS`): the help option, the titles of the help
  panels, the usage line and the messages for a wrong call. Both libraries
  fetch their texts through gettext; `install` puts the tables below in its
  place. A text that is not in a table stays as it is.
- what the program logs (`LOG_TEXTS`): the log file is written in English,
  the console shows the same messages in German (`GermanConsole`).
- the two texts a message carries as a value: the processing description
  (`DESCRIPTION_TEXTS`) and the reason of the crop (`REASON_TEXTS`). The
  files and the log keep them in English, as the README documents them.
"""

import copy
import logging
import re
from collections.abc import Callable
from difflib import get_close_matches
from typing import Any

import click
import click.core
import click.decorators
import click.exceptions
import click.formatting
import click.parser
import click.types
import typer.core
from typer import rich_utils
from typer.core import TyperCommand, TyperGroup

HELP_TEXT = "Diese Hilfe anzeigen und beenden."
USAGE_PREFIX = "Aufruf:"
# click's and typer's texts (the keys, exactly as their sources have them)
# and what is said instead. Placeholders keep their names; the German text
# may leave click's quoting (`!r`) away.
CLICK_TEXTS: dict[str, str] = {
    # usage line and help
    "Usage:": USAGE_PREFIX,
    "Options": "Optionen",
    "Commands": "Befehle",
    "Arguments": "Argumente",
    "Show this message and exit.": HELP_TEXT,
    "Show the version and exit.": "Version anzeigen und beenden.",
    "%(prog)s, version %(version)s": "%(prog)s, Version %(version)s",
    "required": "erforderlich",
    "default: {default}": "Standard: {default}",
    "env var: {var}": "Umgebungsvariable: {var}",
    "(dynamic)": "(dynamisch)",
    # a wrong call
    "Error: {message}": "Fehler: {message}",
    "Try '{command} {option}' for help.": "Hilfe dazu: '{command} {option}'",
    "Aborted!": "Abgebrochen.",
    "Missing command.": "Es fehlt ein Befehl.",
    "No such command {name!r}.": "Unbekannter Befehl: {name}.",
    "No such option: {name}": "Unbekannte Option: {name}.",
    "Option {name!r} does not take a value.": "Die Option {name} nimmt keinen Wert.",
    "Argument {name!r} takes {nargs} values.": (
        "Die Angabe {name} braucht {nargs} Werte."
    ),
    "Missing argument": "Es fehlt die Angabe",
    "Missing option": "Es fehlt die Option",
    "Missing parameter": "Es fehlt der Parameter",
    "Missing {param_type}": "Es fehlt: {param_type}",
    "Missing parameter: {param_name}": "Es fehlt der Parameter: {param_name}",
    "Invalid value: {message}": "Ungültiger Wert: {message}",
    "Invalid value for {param_hint}: {message}": (
        "Ungültiger Wert für {param_hint}: {message}"
    ),
    "Value must be an iterable.": "Der Wert muss eine Liste sein.",
    "unknown error": "unbekannter Fehler",
    "Could not open file {filename!r}: {message}": (
        "Die Datei {filename} lässt sich nicht öffnen: {message}"
    ),
    # values of the wrong kind
    "file": "Datei",
    "directory": "Ordner",
    "path": "Pfad",
    "{name} {filename!r} does not exist.": "{name} {filename} gibt es nicht.",
    "{name} {filename!r} is a file.": "{name} {filename} ist eine Datei.",
    "{name} {filename!r} is a directory.": "{name} {filename} ist ein Ordner.",
    "{name} {filename!r} is not readable.": "{name} {filename} ist nicht lesbar.",
    "{name} {filename!r} is not writable.": (
        "{name} {filename} ist nicht beschreibbar."
    ),
    "{name} {filename!r} is not executable.": (
        "{name} {filename} ist nicht ausführbar."
    ),
    "{value!r} is not a valid {number_type}.": (
        "{value} ist keine gültige Zahl ({number_type})."
    ),
    "{value} is not in the range {range}.": "{value} liegt nicht im Bereich {range}.",
    "{value!r} is not a valid boolean. Recognized values: {states}": (
        "{value} ist kein Wahrheitswert. Möglich sind: {states}"
    ),
    "Choose from:\n\t{choices}": "Zur Auswahl:\n\t{choices}",
}
# texts with a form for one and a form for several: (one, several)
CLICK_PLURALS: dict[tuple[str, str], tuple[str, str]] = {
    (
        "Got unexpected extra argument ({args})",
        "Got unexpected extra arguments ({args})",
    ): ("Unerwartete Angabe: {args}", "Unerwartete Angaben: {args}"),
    ("Did you mean {possibility}?", "(Possible options: {possibilities})"): (
        "Gemeint ist vielleicht {possibility}.",
        "Infrage kommen: {possibilities}.",
    ),
    (
        "Option {name!r} requires an argument.",
        "Option {name!r} requires {nargs} arguments.",
    ): (
        "Die Option {name} braucht einen Wert.",
        "Die Option {name} braucht {nargs} Werte.",
    ),
    ("{value!r} is not {choice}.", "{value!r} is not one of {choices}."): (
        "{value} ist nicht {choice}.",
        "{value} ist keiner der Werte {choices}.",
    ),
    (
        "Takes {nargs} values but 1 was given.",
        "Takes {nargs} values but {len} were given.",
    ): (
        "Braucht {nargs} Werte, angegeben wurde 1.",
        "Braucht {nargs} Werte, angegeben wurden {len}.",
    ),
    (
        "{len_type} values are required, but {len_value} was given.",
        "{len_type} values are required, but {len_value} were given.",
    ): (
        "Gebraucht werden {len_type} Werte, angegeben wurde {len_value}.",
        "Gebraucht werden {len_type} Werte, angegeben wurden {len_value}.",
    ),
}
# click's texts that no call of this program can bring up: prompts, the
# editor, shell completion, deprecations and kinds of values no option has
NOT_REACHABLE = frozenset(
    {
        "{text} {deprecated_message}",
        "DeprecationWarning: The command {name!r} is deprecated.{extra_message}",
        "DeprecationWarning: The {param_type} {name!r} is deprecated.{extra_message}",
        "{value!r} does not match the format {format}.",
        "{value!r} does not match the formats {formats}.",
        "{value!r} is not a valid UUID.",
    }
)
# typer's own table of texts (names in typer.rich_utils)
TYPER_TEXTS = {
    "OPTIONS_PANEL_TITLE": "Optionen",
    "COMMANDS_PANEL_TITLE": "Befehle",
    "ARGUMENTS_PANEL_TITLE": "Argumente",
    "ERRORS_PANEL_TITLE": "Fehler",
    "RICH_HELP": "Hilfe dazu: [blue]'{command_path} {help_option}'[/]",
    "DEPRECATED_STRING": "(veraltet) ",
    "DEFAULT_STRING": "[Standard: {}]",
    "ENVVAR_STRING": "[Umgebungsvariable: {}]",
    "REQUIRED_LONG_STRING": "[erforderlich]",
    "ABORTED_TEXT": "Abgebrochen.",
}
# the modules whose texts are replaced (each fetches them as `_`/`ngettext`)
TEXT_MODULES = (
    click.core,
    click.decorators,
    click.exceptions,
    click.formatting,
    click.parser,
    click.types,
    typer.core,
)
# usage line: click's placeholders and ours
OPTIONS_METAVAR = ("[OPTIONS]", "[OPTIONEN]")
COMMAND_METAVAR = ("COMMAND [ARGS]...", "BEFEHL [ARGUMENTE]...")
# the kind of value an option takes, as the help shows it (click: the name
# of the type in capitals)
METAVARS = {
    "PATH": "PFAD",
    "FILE": "DATEI",
    "DIRECTORY": "ORDNER",
    "INTEGER": "GANZZAHL",
    "FLOAT": "ZAHL",
}
COMMAND_SUGGESTION = (
    "Gemeint ist vielleicht {command}.",
    "Infrage kommen: {commands}.",
)

# What the program logs at INFO and above, and what the console shows
# instead. The keys are the messages exactly as the code logs them; the
# German text takes the same values in the same order. A message logged as
# "%s" alone is already German (reasons, hints). Values stay as they are
# (file names, the texts of the operating system and of other libraries),
# except the processing description and the crop reason (see LOG_VALUES).
LOG_TEXTS: dict[str, str] = {
    # cli
    "Another watcher is already running; this one ends": (
        "Es läuft bereits eine Überwachung; diese endet"
    ),
    "%s (config file: %s)": "%s (Konfigurationsdatei: %s)",
    "Changed folders take effect when the service restarts": (
        "Geänderte Ordner gelten erst nach einem Neustart des Dienstes"
    ),
    "Stopped.": "Beendet.",
    "Watcher lock not available (%s); continuing without": (
        "Die Sperre der Überwachung ist nicht verfügbar (%s); es geht ohne sie weiter"
    ),
    "Stop request could not be removed: %s": (
        "Die Stopp-Anforderung ließ sich nicht entfernen: %s"
    ),
    "Config is valid again; watching starts": (
        "Die Konfiguration ist wieder gültig; die Überwachung beginnt"
    ),
    "Background service not changed: %s": "Hintergrunddienst nicht geändert: %s",
    "Background service (service = %s): %s": "Hintergrunddienst (service = %s): %s",
    # config
    "Invalid TOML in %s: %s": "Ungültiges TOML in %s: %s",
    "Cannot read %s: %s": "%s ist nicht lesbar: %s",
    # core
    "Unusable camera colour matrix; using identity (colours raw)": (
        "Die Farbmatrix der Kamera ist unbrauchbar; es geht ohne sie weiter "
        "(Kamerafarben)"
    ),
    "Singular camera colour matrix; using identity (colours raw)": (
        "Die Farbmatrix der Kamera ist nicht umkehrbar; es geht ohne sie weiter "
        "(Kamerafarben)"
    ),
    "frame %d: %s": "Bild %d: %s",
    "%s: crop taken from the file": "%s: Zuschnitt aus Datei übernommen",
    "%s: the crop stored with the file is not usable; cropped automatically": (
        "%s: Der Zuschnitt aus der Datei ist unbrauchbar; es wird automatisch "
        "zugeschnitten"
    ),
    "Sidecar %s could not be moved: %s": (
        "Die Begleitdatei %s ließ sich nicht verschieben: %s"
    ),
    # fileio
    "No folder lock for %s; continuing without": (
        "Keine Ordnersperre für %s; es geht ohne sie weiter"
    ),
    "No folder lock for %s (%s); continuing without": (
        "Keine Ordnersperre für %s (%s); es geht ohne sie weiter"
    ),
    "File locks not supported here (%s)": (
        "Dateisperren werden hier nicht unterstützt (%s)"
    ),
    "Flat-field reference %s not readable: %s": (
        "Flat-Field-Referenz %s nicht lesbar: %s"
    ),
    "Flat field loaded from %s": "Flat-Field aus %s geladen",
    "Flat-field reference %s not usable: %s": (
        "Flat-Field-Referenz %s nicht verwendbar: %s"
    ),
    "Flat field not applied to %s: the reference has other proportions": (
        "Flat-Field bei %s nicht angewendet: Die Referenz hat ein anderes "
        "Seitenverhältnis"
    ),
    "exiftool could not read %s: %s": "exiftool konnte %s nicht lesen: %s",
    "exiftool failed for %s: %s": "exiftool ist bei %s gescheitert: %s",
    # service
    "Update check not possible: %s": "Die Update-Prüfung ist nicht möglich: %s",
    "Update check: no usable release tag": (
        "Update-Prüfung: keine verwertbare Versionsangabe"
    ),
    "Cannot save the update-check state %s: %s": (
        "Der Stand der Update-Prüfung %s lässt sich nicht speichern: %s"
    ),
    "New version %s available (installed %s)": (
        "Neue Version %s verfügbar (installiert ist %s)"
    ),
    "Files are still arriving; waiting until copying has finished": (
        "Es kommen noch Dateien an; es wird gewartet, bis das Kopieren fertig ist"
    ),
    "Cannot list %s: %s": "Der Inhalt von %s lässt sich nicht lesen: %s",
    "Cannot save the self-check state %s: %s": (
        "Der Stand der Selbstprüfung %s lässt sich nicht speichern: %s"
    ),
    "Self-check: %s": "Selbstprüfung: %s",
    "%s could not be processed or moved; skipped until it changes": (
        "%s ließ sich weder verarbeiten noch verschieben; übersprungen, bis sich "
        "die Datei ändert"
    ),
    "%s; retrying every %.0f s": "%s; neuer Versuch alle %.0f s",
    "Batch failed; retrying every %.0f s": (
        "Der Lauf ist gescheitert; neuer Versuch alle %.0f s"
    ),
    "Watching %s": "Überwacht wird %s",
    "Stop requested; watching ends": "Stopp angefordert; die Überwachung endet",
    "Disk-full pause over; looking for files again": (
        "Die Pause wegen vollen Speichers ist vorbei; es wird wieder nach Dateien "
        "gesucht"
    ),
    "Folder busy (another run); retrying in %.0f s": (
        "Der Ordner ist belegt (ein anderer Lauf); neuer Versuch in %.0f s"
    ),
    "Disk full: no new batch for up to %.0f s or until space is freed": (
        "Speicher voll: kein neuer Lauf für bis zu %.0f s oder bis Platz frei wird"
    ),
    "%s: crop %d\N{MULTIPLICATION SIGN}%d%s \N{EM DASH} %s": (
        "%s: Zuschnitt %d\N{MULTIPLICATION SIGN}%d%s \N{EM DASH} %s"
    ),
    "%s: EXIF metadata could not be copied": (
        "%s: Die Kameradaten (EXIF) ließen sich nicht übertragen"
    ),
    "Contact sheet: cannot read %s: %s": "Kontaktabzug: %s ist nicht lesbar: %s",
    "Contact sheet: %s (%d pictures)": "Kontaktabzug: %s (%d Bilder)",
    "[%s] would run: %s": "[%s] würde ausführen: %s",
    "%s=1: background service left as it is": (
        "%s=1: Der Hintergrunddienst bleibt, wie er ist"
    ),
    "notification failed: %s": "Die Benachrichtigung ist gescheitert: %s",
    "Removed leftover temp file %s": "Übrig gebliebene Hilfsdatei %s entfernt",
    "%s was replaced while it was copied; saving it": (
        "%s wurde beim Kopieren ersetzt; die Datei wird gesichert"
    ),
    "Saved copy %s could not be checked; kept": (
        "Gesicherte Kopie %s ließ sich nicht prüfen; sie bleibt liegen"
    ),
    "Saving %s failed: %s; what was written is kept": (
        "Sichern von %s fehlgeschlagen: %s; das bisher Geschriebene bleibt liegen"
    ),
    "Cannot remove leftover temp file %s: %s": (
        "Die übrig gebliebene Hilfsdatei %s lässt sich nicht entfernen: %s"
    ),
    "Another batch is processing %s; skipped": (
        "Ein anderer Lauf verarbeitet %s; übersprungen"
    ),
    "Contact sheet could not be written": (
        "Der Kontaktabzug ließ sich nicht schreiben"
    ),
    "exiftool not found - outputs will carry no camera metadata": (
        "exiftool nicht gefunden \N{EN DASH} die Fotos bekommen keine Kameradaten"
    ),
    "Analysing %d file(s) with %d worker(s)": (
        "%d Datei(en) werden gemessen, %d gleichzeitig"
    ),
    "Measuring %d file(s) again in the roll's frame": (
        "%d Datei(en) werden im Bildfeld der Rolle neu gemessen"
    ),
    "%s: output name taken meanwhile; another one": (
        "%s: Der Ausgabename ist inzwischen vergeben; es wird ein anderer genommen"
    ),
    "OK %s - %s": "Fertig: %s \N{EN DASH} %s",
    "Batch stopped: %s": "Lauf angehalten: %s",
    "CHECK %s - %s": "Bitte prüfen: %s \N{EN DASH} %s",
    "Batch finished: %d developed, %d failed": (
        "Lauf beendet: %d entwickelt, %d fehlgeschlagen"
    ),
    "SKIPPED %s - no longer in %s": "Übersprungen: %s \N{EN DASH} nicht mehr in %s",
    "FAILED %s - %s (left in %s)": ("Fehlgeschlagen: %s \N{EN DASH} %s (bleibt in %s)"),
    "FAILED %s - %s": "Fehlgeschlagen: %s \N{EN DASH} %s",
    "could not move %s to %s": "%s ließ sich nicht nach %s verschieben",
    "Removed %s of an interrupted run; %s is developed again": (
        "%s eines unterbrochenen Laufs entfernt; %s wird neu entwickelt"
    ),
    "Cannot clean up after an interrupted run: %s": (
        "Nach einem unterbrochenen Lauf lässt sich nicht aufräumen: %s"
    ),
}
ALREADY_GERMAN = "%s"  # a message that is nothing but a German text
# name of a log record's attribute: the values the console shows where they
# differ from the log file's (the plain German reason instead of the
# technical one)
CONSOLE_ARGS = "console_args"


NUMBER = r"-?\d+(?:\.\d+)?"
FORMAT = r"\d+:\d+|\d+x\d+(?:\.\d+)?"
SIDES = {"left": "links", "right": "rechts", "top": "oben", "bottom": "unten"}
AXES = {"width": "Breite", "height": "Höhe"}
SOURCES = {
    "frame edges": "nach den Bildkanten",
    "film outline": "nach dem Umriss des Films",
    "frame+roll": "Bild und Rolle",
    "frame only": "nur Bild",
    "roll only": "nur Rolle",
}
WORDS = {**SIDES, **AXES, **SOURCES, "no format": "kein Format", "free": "frei"}
# The parts of the crop reason (FrameGeometry.reason, joined with "; ") as
# the code words them, and their German wording. "{n}" takes the n-th
# value: numbers get a decimal comma, formats a multiplication sign, the
# words of WORDS their translation.
REASON_TEXTS: tuple[tuple[str, str], ...] = (
    (
        rf"rotated ({NUMBER})° \((frame edges|film outline)\)",
        "um {0}° gedreht ({1})",
    ),
    (
        rf"not rotated \(abs angle ({NUMBER})° ([<>]) ({NUMBER})°\)",
        "nicht gedreht (Winkel {0}° {1} {2}°)",
    ),
    (
        r"rotated pass uncertain, kept unrotated",
        "gedreht unsicher, ungedreht belassen",
    ),
    (
        r"bare light \(no film\) ignored for the film base",
        "freies Licht (kein Film) zählt nicht zur Filmbasis",
    ),
    (
        r"patches of bare light inside the film \(perforation\?\): "
        r"the film base may be measured on them",
        "Flecken freien Lichts im Film (Perforation?): "
        "die Filmbasis ist vielleicht darauf gemessen",
    ),
    (
        r"translucent holder strips removed \((.+) of the image side\)",
        "durchscheinende Halterstreifen entfernt ({0} der Bildseite)",
    ),
    (rf"snapped to ({FORMAT})", "Format {0}"),
    (
        r"no format \(crop uncertain, full film area kept\)",
        "kein Format (Zuschnitt unsicher, ganze Filmfläche behalten)",
    ),
    (
        r"(width|height): (.+), excess (.+) of the (?:width|height) (.+)",
        "{0}: {1}, Überschuss {2} der {0} {3}",
    ),
    (
        r"narrow bar to the neighbouring frame",
        "schmaler Steg zum Nachbarbild",
    ),
    (
        r"line across the frame taken for picture, not for a bar",
        "Linie quer durchs Bild gilt als Motiv, nicht als Steg",
    ),
    (
        r"bar inside the frame, undecided between one frame and two",
        "Steg im Bildfeld, unentschieden zwischen einem Bild und zweien",
    ),
    (
        r"faint line across the frame, a bar lost in blur or picture",
        "schwache Linie quer durchs Bild, ein Steg in Unschärfe oder Motiv",
    ),
    (
        rf"crop taken from the file \(turned ({NUMBER})°\)",
        "Zuschnitt aus Datei übernommen (um {0}° gedreht)",
    ),
    (r"crop taken from the file", "Zuschnitt aus Datei übernommen"),
    (
        rf"format \(({FORMAT})\) is not the roll's \(({FORMAT})\) and the "
        r"roll's frame was not found in the picture: crop uncertain",
        "Format ({0}) ist nicht das der Rolle ({1}), und das Bildfeld der "
        "Rolle fand sich im Bild nicht: Zuschnitt unsicher",
    ),
    (
        rf"format of the roll \(({FORMAT})\) found in the picture and used "
        rf"instead of the frame's own \(({FORMAT})\)",
        "Format der Rolle ({0}) im Bild gefunden und statt des eigenen ({1}) verwendet",
    ),
    (
        rf"frame size of the roll \(({FORMAT})\) used instead of the frame's "
        rf"own \(({FORMAT}|no format)\)",
        "Bildgröße der Rolle ({0}) statt der eigenen ({1}) verwendet",
    ),
)
# smaller parts inside the values of REASON_TEXTS
REASON_DETAILS: tuple[tuple[str, str], ...] = (
    (r"no edge anchored", "keine Kante verankert"),
    (r"(\w+) edge \+ (\w+) edge anchored", "Kante {0} und {1} verankert"),
    (r"(\w+) edge anchored", "Kante {0} verankert"),
    (r"taken from the (\w+)", "{0} abgenommen"),
    (
        rf"split, ({NUMBER}) % from the (\w+) and ({NUMBER}) % from the (\w+)",
        "geteilt, {0} % {1} und {2} % {3}",
    ),
    (r"(.+) \(lower density\)", "{0} (geringere Dichte)"),
    (rf"({NUMBER}) %", "{0} %"),
    (rf"(\w+) ({NUMBER}) %", "{0} {1} %"),
)
# The parts of the processing description (core.metadata.describe, joined
# with " | ") in front of the crop reason.
DESCRIPTION_TEXTS: tuple[tuple[str, str], ...] = (
    (r"color", "Farbe"),
    (r"bw", "Schwarzweiß"),
    (rf"dmin=({NUMBER}),({NUMBER}),({NUMBER})", "Filmbasis {0} / {1} / {2}"),
    (r"fallback=yes", "Filmbasis aus der Rolle"),
    (r"fallback=no", "Filmbasis aus dem Bild"),
    (r"crop=uncertain", "Zuschnitt unsicher"),
    (rf"crop=({FORMAT}|free)", "Zuschnitt {0}"),
    (r"crossover: none", "Farbübergang: keine Korrektur"),
    (
        rf"crossover: R x({NUMBER}) B x({NUMBER}) \((.+)\)",
        "Farbübergang: R \N{MULTIPLICATION SIGN}{0} B \N{MULTIPLICATION SIGN}{1} ({2})",
    ),
)


def _german_value(value: str) -> str:
    """A value of a text in German: a word, a number, a format, a detail."""
    if value in WORDS:
        return WORDS[value]
    if re.fullmatch(NUMBER, value):
        return value.replace(".", ",")
    if re.fullmatch(FORMAT, value):
        return value.replace("x", "\N{MULTIPLICATION SIGN}").replace(".", ",")
    detail = _german_part(value, REASON_DETAILS)
    if detail is None and ", " in value:
        return ", ".join(_german_value(part) for part in value.split(", "))
    return detail or value


def _german_part(part: str, texts: tuple[tuple[str, str], ...]) -> str | None:
    """`part` in the wording of `texts`; None if none of them fits."""
    for pattern, text in texts:
        match = re.fullmatch(pattern, part)
        if match:
            return text.format(*(_german_value(value) for value in match.groups()))
    return None


def german_crop_reason(reason: str) -> str:
    """The reason of a crop in German; a part without a wording stays."""
    parts = reason.split("; ")
    return "; ".join(_german_part(part, REASON_TEXTS) or part for part in parts)


def german_description(description: str) -> str:
    """The processing description in German; unknown parts stay."""
    parts = description.split(" | ")
    return " | ".join(_german_part(part, DESCRIPTION_TEXTS) or part for part in parts)


def german_crossover(note: str) -> str:
    """The crossover part of the crop line (", crossover ...") in German."""
    text = _german_part(note.replace(", crossover ", "crossover: "), DESCRIPTION_TEXTS)
    return f", {text}" if text else note


# The values of a message that the console shows in German too: position
# in the message's values -> how it is worded.
LOG_VALUES: dict[str, dict[int, Callable[[str], str]]] = {
    "OK %s - %s": {1: german_description},
    "CHECK %s - %s": {1: german_description},
    "%s: crop %d\N{MULTIPLICATION SIGN}%d%s \N{EM DASH} %s": {
        3: german_crossover,
        4: german_crop_reason,
    },
    "frame %d: %s": {1: german_crop_reason},
}


def german(message: str) -> str:
    """The German wording of one of click's texts; unknown ones unchanged."""
    return CLICK_TEXTS.get(message, message)


def german_plural(singular: str, plural: str, count: int) -> str:
    """As `german`, for a text with a form for one and a form for several."""
    one, several = CLICK_PLURALS.get((singular, plural), (singular, plural))
    return one if count == 1 else several


def install() -> None:
    """Make click and typer fetch their texts from the tables above."""
    for module in TEXT_MODULES:
        for name, replacement in (("_", german), ("ngettext", german_plural)):
            if hasattr(module, name):  # a module without it has no such texts
                setattr(module, name, replacement)
    for name, text in TYPER_TEXTS.items():
        if hasattr(rich_utils, name):  # an unknown name would change nothing
            setattr(rich_utils, name, text)
    usage = rf"(?P<usage>{USAGE_PREFIX} )"  # coloured like click's "Usage: "
    if usage not in rich_utils.OptionHighlighter.highlights:
        rich_utils.OptionHighlighter.highlights.append(usage)


def _german_metavars(command: click.Command) -> None:
    """Name the kind of value of every option in German."""
    if command.options_metavar == OPTIONS_METAVAR[0]:
        command.options_metavar = OPTIONS_METAVAR[1]
    for param in command.params:
        kind = METAVARS.get(param.type.name.upper())
        if param.metavar is None and kind is not None:
            param.metavar = kind


class GermanCommand(TyperCommand):
    """A command whose usage line and option values are named in German."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        _german_metavars(self)


class GermanGroup(TyperGroup):
    """A group of commands: as GermanCommand, and with German suggestions."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        _german_metavars(self)
        if self.subcommand_metavar == COMMAND_METAVAR[0]:
            self.subcommand_metavar = COMMAND_METAVAR[1]

    def resolve_command(self, ctx: click.Context, args: list[str]) -> Any:
        # not typer's own: it adds "Did you mean ...?" as a fixed English text
        try:
            return click.Group.resolve_command(self, ctx, args)
        except click.UsageError as error:
            matches = get_close_matches(args[0], list(self.commands)) if args else []
            if matches:
                one, several = COMMAND_SUGGESTION
                suggestion = (one if len(matches) == 1 else several).format(
                    command=matches[0], commands=", ".join(matches)
                )
                error.message = f"{error.message} {suggestion}"
            raise


class GermanConsole(logging.Formatter):
    """Shows the messages of the log in German (see LOG_TEXTS).

    The record itself stays as it is: the log file gets the English message.
    A message without a German text is shown as logged.
    """

    def format(self, record: logging.LogRecord) -> str:
        text = LOG_TEXTS.get(record.msg) if isinstance(record.msg, str) else None
        if text is None:
            return super().format(record)
        shown = copy.copy(record)
        shown.msg = text
        args = getattr(record, CONSOLE_ARGS, record.args)
        worded = LOG_VALUES.get(record.msg)
        if worded and isinstance(args, tuple):
            args = tuple(
                worded[n](value) if n in worded and isinstance(value, str) else value
                for n, value in enumerate(args)
            )
        shown.args = args
        return super().format(shown)
