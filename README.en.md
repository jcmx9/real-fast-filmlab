# real-fast-filmlab

**Version 26.12.0** · [Deutsch](README.md)

> Automatically converts camera RAW scans of film negatives (colour and black and white) into DNG, TIFF and JPEG positives.

[![CI](https://github.com/jcmx9/real-fast-filmlab/actions/workflows/ci.yml/badge.svg)](https://github.com/jcmx9/real-fast-filmlab/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

## Quick start

1. **Install.** One command sets everything up, including the folders `Negative Farbe`, `Negative SW`, `Fotos` and `Archiv` under `Pictures/rffilmlab` (details: [Installation](#installation)). macOS and Linux (Terminal):

   ```bash
   curl -LsSf https://raw.githubusercontent.com/jcmx9/real-fast-filmlab/main/install.sh | sh
   ```

   Windows (PowerShell):

   ```powershell
   powershell -ExecutionPolicy ByPass -c "irm https://raw.githubusercontent.com/jcmx9/real-fast-filmlab/main/install.ps1 -OutFile install.ps1; .\install.ps1"
   ```

   The command downloads the installer as the file `install.ps1` into the current folder and starts it; the file can be deleted afterwards.

2. **First run.** Put the RAW files of one film into the matching folder (shortcuts on the desktop), best all at once: colour negatives into `Negative Farbe`, black-and-white negatives into `Negative SW`. The folder decides how they are developed; nothing is guessed from the picture. The background service starts by itself as soon as copying has finished; if you do not want to wait, start the program „Negative entwickeln“.
3. **Results.** `Fotos` holds `<name>.jpg`, `<name>.tif` and `<name>.dng` per picture, plus a contact sheet of the run. The originals are in `Archiv` afterwards. A notification says „N Fotos fertig“.
4. **If something does not work.** A file that cannot be developed is in the subfolder `_Fehler` of its input folder (e.g. `Negative Farbe/_Fehler`); next to it is a text file with the reason. If the cause is not the file (disk full, drive disconnected), it stays in the input folder, and the notification names the reason. Pictures worth a look have an orange frame on the contact sheet. More under [Troubleshooting](#troubleshooting).

Everything else on this page is reference: [Folders and daily use](#folders-and-daily-use), [Configuration](#configuration), [Processing step by step](#processing-step-by-step), [what the program does not do](#what-the-program-does-not-do).

## Update

To get the latest version, run the same command as for the installation. macOS and Linux (Terminal):

```bash
curl -LsSf https://raw.githubusercontent.com/jcmx9/real-fast-filmlab/main/install.sh | sh
```

Windows (PowerShell):

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://raw.githubusercontent.com/jcmx9/real-fast-filmlab/main/install.ps1 -OutFile install.ps1; .\install.ps1"
```

Settings, folders and images are kept; the switches in the configuration stay as they are (an update without an option switches nothing, see [Installer options](#installer-options)). The configuration only gets the keys it lacks. The program never updates itself; with `update_check = true` it points out a new version (see [Notice of new versions](#notice-of-new-versions)). Manually with uv: see [For advanced users](#for-advanced-users-manually-with-uv).

While the program is replaced, the background service is stopped; afterwards it runs again, also when the update fails or is interrupted (then with the previous version). If the program is converting outside the service (for example via „Negative entwickeln“ or `rffilmlab` in a terminal), the update stops with the hint „Gerade läuft eine Verarbeitung (zum Beispiel „Negative entwickeln“). Sie wird nicht unterbrochen – bitte warten, bis sie fertig ist, und das Update dann erneut starten.“ (a conversion is running, for example „Negative entwickeln“; it is not interrupted – please wait until it has finished, then start the update again) and changes nothing.

### Installing a specific version

Every installer installs exactly the version it belongs to, with the library versions fixed for it. For a specific version – for example back to the previous one if a new one causes trouble – run the installer of that version: replace `main` in the address by `v` and the version number (here `vX.Y.Z`; all versions are listed under [Releases](https://github.com/jcmx9/real-fast-filmlab/releases)). macOS and Linux (Terminal):

```bash
curl -LsSf https://raw.githubusercontent.com/jcmx9/real-fast-filmlab/vX.Y.Z/install.sh | sh
```

Windows (PowerShell):

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://raw.githubusercontent.com/jcmx9/real-fast-filmlab/vX.Y.Z/install.ps1 -OutFile install.ps1; .\install.ps1"
```

Settings, folders and images are kept. If the older version does not know a key of the configuration yet, it reports it as an invalid setting; then delete the line it names from the configuration file (location: see [Configuration](#location-of-the-configuration-file)). Manually with uv:

```bash
uv tool install --force git+https://github.com/jcmx9/real-fast-filmlab.git@vX.Y.Z
```

## Principles

- **Fully automatic.** Drop RAW files into a folder, get finished pictures. No user interface, and no settings are needed for daily use; the configuration is written once (four folders, optionally orientation).
- **Traceable and transparent.** Every decision follows fixed, documented rules and thresholds; all of them are described below, with the names of the constants in the code. Every output file carries a line saying how it was processed (colour/BW, film base, roll fallback, crop).
- **Deterministic.** The same RAW files in the same batch, the same configuration and the same program version give bit-identical DNG, TIFF and JPEG files on the same operating system (checked on real files, including the EXIF copy). For every program version the installer installs exactly the library versions from `constraints.txt` (generated from `uv.lock`, e.g. LibRaw 0.22 via rawpy). Note: within a batch, frames of the same film influence each other (roll context), so the result of a frame also depends on which frames were processed together with it.
- **White and black point per frame.** Every frame is normalised to its own white point (99.5th percentile of the density in the inner window) and black point (0.5th percentile of the luminance there). This is a deliberate normalisation that only the program can do, because it measures every frame: the bright and dark detail of a frame then spans the whole tonal range. A deliberately dark or low-contrast subject (night, fog) is stretched to the full range as well. The frames of a film do not share white and black point. Beyond that there is no exposure correction.
- **No AI.** No neural networks, no trained models, no machine learning, no cloud. Only classical image processing (logarithms, percentiles, morphology, contours, rotation) with fixed numbers.
- **Safe for originals.** RAW files are only read and then moved to the archive. Existing outputs are never overwritten. Every file is written to a temporary file first and only renamed when complete; this also applies to moving into the archive on another drive. If a folder is unreachable, full or not writable, the RAW files stay unchanged in the input folder.

## Requirements

- macOS, Windows 10/11 or Linux and an internet connection for the installation. No administrator rights needed.
- The installer sets up everything else (see below). Only for the manual installation: [uv](https://docs.astral.sh/uv/) (installs a suitable Python ≥ 3.12 on its own), git and [exiftool](https://exiftool.org/) (recommended, copies camera metadata): `brew install exiftool` (macOS), `winget install OliverBetz.ExifTool` (Windows) or your distribution's package manager (Linux). Without exiftool everything works, the outputs just carry no camera data.
- Linux only: Perl for exiftool (usually present) and, for notifications, `notify-send` (e.g. package `libnotify-bin` on Debian/Ubuntu)

## Installation

One command sets up everything. macOS and Linux (Terminal):

```bash
curl -LsSf https://raw.githubusercontent.com/jcmx9/real-fast-filmlab/main/install.sh | sh
```

Windows (PowerShell):

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://raw.githubusercontent.com/jcmx9/real-fast-filmlab/main/install.ps1 -OutFile install.ps1; .\install.ps1"
```

**Update:** run the same command again (see [Update](#update)).

The installer

1. sets up [uv](https://docs.astral.sh/uv/) if it is missing (uv brings its own Python),
2. installs real-fast-filmlab in the version that belongs to the installer, with the library versions fixed for it (`constraints.txt` of that version),
3. creates the folders `rffilmlab/Negative Farbe`, `Negative SW`, `Fotos` and `Archiv` in the user's Pictures folder (macOS and Linux `~/Pictures`, Windows „Bilder“) and writes the complete configuration: every key with its value and a short comment, all switches `true`. If a configuration exists already, its folders and values apply; it only gets missing keys, each with the value that applied so far (a missing `service` with the current state: service set up – `true`, otherwise `false`; a missing `negative_bw_dir` with the folder `Negative SW` beside the input folder for colour negatives it names, which may have any name – the folder is created along with it). Switches given as options are set to `false` (see [Installer options](#installer-options)),
4. sets up the background service according to the switch `service`: `true` sets it up and starts it, `false` removes an existing one,
5. puts the shortcuts „Negative Farbe“, „Negative SW“ and „Fotos“ on the desktop (your own shortcuts of the same name are left alone),
6. creates the program „Negative entwickeln“ (develop negatives): macOS in the user's Applications folder (`~/Applications`), Windows in the Start menu, Linux in the application menu (`~/.local/share/applications`); your own program of the same name is left alone,
7. sets up exiftool last if it is missing (macOS with Homebrew via `brew`, otherwise the official package from exiftool.org with a verified checksum in the app data folder; on Linux only if Perl is present). This usually takes at most about a minute. If the server is unreachable, the installer gives up after about 20 seconds (connecting takes at most 10 seconds, with one retry; a refused connection fails at once). With curl a download takes at most about 2 minutes including a retry, the exiftool package at most about 10 minutes; if that fails, it is loaded once from the mirror (again at most about 10 minutes). On Windows a download stops when the server does not answer for 30 seconds (no retry); the exiftool package has at most 10 minutes and is loaded once from the mirror if that fails. Without curl, with wget, there is no overall limit: a download stops as soon as no data arrives for 10 seconds and is retried once. The installation via Homebrew has no time limit. If it fails, a hint appears and everything else is set up anyway,
8. shows the version, the service status and where the folders are. If the settings could not be set up or the service could not be started, a line „Nicht fertig: …“ (not finished) with what is missing appears there instead of „Fertig!“, and the installer ends with an error (exit code 1); the program itself is installed then. If `rffilmlab` is not found in the terminal afterwards, open a new terminal window.

An update only stops the background service and starts it again afterwards; if a run via „Negative entwickeln“ is in progress, it is not interrupted, the update stops with a hint instead, changes nothing and can be repeated afterwards.

After that it is enough to put scans into the folder „Negative Farbe“ or „Negative SW“ (the folder decides how they are developed: colour film or black-and-white film); the pictures appear in „Fotos“ automatically. If you do not want to wait, start „Negative entwickeln“.

### Installer options

Each option sets a switch in the configuration to `false`:

| macOS, Linux | Windows | Switch | Effect |
|--------------|---------|--------|--------|
| `--ohne-dng` | `-OhneDng` | `dng = false` | no DNG files |
| `--ohne-tiff` | `-OhneTiff` | `tiff = false` | no TIFF files |
| `--ohne-kontaktabzug` | `-OhneKontaktabzug` | `contact_sheet = false` | no contact sheet after a run |
| `--ohne-dienst` | `-OhneDienst` | `service = false` | no background service (an existing one is removed); processing then starts only via „Negative entwickeln“ |

Precisely:

- A run of the installer changes only the switches given as options. All others keep the value in the configuration – also on an update without an option.
- An option only switches off. A switch is switched on by replacing `false` with `true` in the configuration file (location see [Configuration](#location-of-the-configuration-file)). For `service` the next run („Negative entwickeln“, `rffilmlab run` or the installer) then sets up the service again.
- Options can be combined. JPEG is always written.

Example without service and without TIFF, macOS and Linux:

```bash
curl -LsSf https://raw.githubusercontent.com/jcmx9/real-fast-filmlab/main/install.sh | sh -s -- --ohne-dienst --ohne-tiff
```

Windows (PowerShell):

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://raw.githubusercontent.com/jcmx9/real-fast-filmlab/main/install.ps1 -OutFile install.ps1; .\install.ps1 -OhneDienst -OhneTiff"
```

### For advanced users: manually with uv

Install uv (once), macOS and Linux:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Windows (PowerShell):

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

Install real-fast-filmlab (needs git):

```bash
uv tool install git+https://github.com/jcmx9/real-fast-filmlab.git
```

Without `--constraints` uv resolves the newest matching libraries; the same versions as the installer are obtained with `--constraints constraints.txt` using the file from the repository.

Update to the latest version (the configuration is kept; `config init` afterwards adds missing keys):

```bash
uv tool install --force git+https://github.com/jcmx9/real-fast-filmlab.git
```

Create the folders and the complete configuration (an existing one only gets missing keys; `--off SWITCH` sets a switch to `false`; the folder `Negative SW` is put beside the one for colour negatives, elsewhere with `--negative-bw PATH`) and start the service:

```bash
rffilmlab config init --negative ~/Pictures/rffilmlab/"Negative Farbe" --photos ~/Pictures/rffilmlab/Fotos --archive ~/Pictures/rffilmlab/Archiv
```

```bash
rffilmlab service install
```

## Uninstall

macOS and Linux:

```bash
curl -LsSf https://raw.githubusercontent.com/jcmx9/real-fast-filmlab/main/install.sh | sh -s -- --uninstall
```

Windows (PowerShell):

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://raw.githubusercontent.com/jcmx9/real-fast-filmlab/main/install.ps1 -OutFile install.ps1; .\install.ps1 -Uninstall"
```

This removes the background service, the program, „Negative entwickeln“ and the desktop shortcuts the installer created (only if they still point to the folders); exiftool and uv only if the installer set them up itself (recorded in the file `installer-state` in the app data folder). uv's managed Python and uv's tool folder are removed only if the installer set up uv itself and `uv tool list` succeeds and reports that no other uv tools remain. **The folders, the images, the configuration and the log files are never deleted.** If the installer set up uv, uv's download cache is also cleared. Manually: `rffilmlab service uninstall`, then `uv tool uninstall real-fast-filmlab`.

## Folders and daily use

The program works with four folders that you choose once in the configuration (the names are up to you; here: `Negative Farbe`, `Negative SW`, `Fotos`, `Archiv`). There are two inputs, and the folder decides how the scans in it are developed; nothing is guessed from the picture:

| Folder | Key | Purpose |
|--------|-----|---------|
| `Negative Farbe/` | `negative_dir` | Input for colour negatives: put RAW files here; always developed as colour |
| `Negative SW/` | `negative_bw_dir` | Input for black-and-white negatives: put RAW files here; always developed as black and white |
| `Fotos/` | `photos_dir` | Results of both inputs: `<name>.dng`, `<name>.tif`, `<name>.jpg` |
| `Archiv/` | `archive_dir` | Originals of both inputs after successful processing |

Daily use:

1. Copy the RAW files of a film into the matching input folder (`Negative Farbe/` or `Negative SW/`) – ideally the whole film at once, because frames of the same film are matched to each other.
2. Start processing (program „Negative entwickeln“, `rffilmlab run`, or nothing at all when the background service runs).
3. The pictures appear in `Fotos/`, the originals move to `Archiv/`.
4. If a file itself is faulty (unreadable or damaged RAW, analysis failed), it moves to the subfolder `_Fehler/` of its input folder; next to it is a `.txt` file with the reason in plain words. Existing text and sidecar files are never overwritten; if the name is taken, the new file gets `_2`, `_3` … in its name. If the cause lies elsewhere (storage full, no permission, drive disconnected, not enough memory), the file stays in the input folder and a message gives the reason.
5. To create a picture again (e.g. after changing the configuration), move the RAW from `Archiv/` back into the input folder. Existing results are kept; the new ones are called `<name>_2` and so on.

**Colour or black and white.** Whatever is in `Negative Farbe/` is always developed as colour, whatever is in `Negative SW/` always as black and white (TIFF and JPEG with one grey channel, the DNG with three equal channels), whatever the picture looks like. `Fotos/` and `Archiv/` are the same for both inputs; each input folder has its own subfolder `_Fehler/`, and its frames are matched only to each other. If a picture visibly does not fit its folder, it carries the hint „sieht farbig aus“ (looks coloured; in `Negative SW/`) or „sieht schwarzweiß aus“ (looks black and white; in `Negative Farbe/`) on the contact sheet; it is developed as the folder says all the same (step 2.16). If a film is in the wrong folder: move the RAW files from `Archiv/` into the right one. If `negative_bw_dir` is missing in the configuration, only the input for colour negatives exists.

**Setting the crop by hand.** As a rule the program finds the frame itself. For badly photographed material the crop can be set beforehand in Lightroom or Camera Raw; the program takes it over, rotation included, instead of its own frame search (step 2.2a). For a DNG it is in the file, for every other RAW in the sidecar `<name>.xmp`, which belongs into the input folder together with the RAW. Lightroom writes the crop into the file or the sidecar only with „Save Metadata to File“; before that it is in the catalogue only. The sidecar moves to `Archiv/` with the RAW (to `_Fehler/` after a failure). Contact sheet and log name such pictures „Zuschnitt aus Datei übernommen“ (crop taken from the file); the contact sheet does not mark such a picture in orange.

### Program „Negative entwickeln“

Where to find it: on macOS in the „Programme“ (Applications) folder inside your own home folder (in the Finder: Go › Home › Applications), and via Launchpad or Spotlight (type „Negative entwickeln“); on Windows in the Start menu, on Linux in the application menu.

One click processes both input folders once, first `Negative Farbe/`, then `Negative SW/`. At the start a short notice „Negative werden entwickelt …“ (developing negatives) appears and disappears by itself; then a small window with „OK“ reports the result:

| Message | Meaning |
|---------|---------|
| „12 Fotos fertig.“ | Everything converted (12 pictures done) |
| „12 Fotos fertig, 1 Fehler – Details im Unterordner „_Fehler“ des Eingangsordners.“ | One file failed; the reason is in the subfolder `_Fehler/` of the input folder it was in |
| „Keine neuen Negative gefunden.“ | The input folders contained no RAW files (no new negatives found) |
| „Wird gerade im Hintergrund verarbeitet.“ | The service (or another run) is working right now; it takes care of the files (being processed in the background) |
| „Die Negative konnten nicht entwickelt werden.“ | With the reason below, e.g. „Ordner nicht erreichbar: … – ist das Laufwerk angeschlossen?“ (folder not reachable – is the drive connected?), „Kein Speicherplatz mehr frei. Verarbeitung angehalten: …“ (no space left, processing stopped) or a faulty configuration (the negatives could not be developed) |

Further lines appear below only when needed: one per problem of the [self-check](#self-check) (e.g. „Wenig Speicherplatz frei: 1,5 GB …“, little free space) and, if there is a new version, „Neue Version X verfügbar – siehe Update-Abschnitt auf der Projektseite.“ (new version X available – see the Update section on the project page). The window then has a second button „Projektseite öffnen“ (open project page) that opens the section [Update](#update) of this page in the browser (Windows: buttons „Ja“/„Nein“ (yes/no) to the question „Projektseite öffnen?“; Linux without zenity and kdialog: the address is in the message).

Processing a whole film can take a few minutes; the result message appears only afterwards. There is no second program or button for the check. The program runs `rffilmlab -Q run --summary` (the path to `rffilmlab` and, on macOS and Linux, the `PATH` are filled in at installation). Implementation: macOS `~/Applications/Negative entwickeln.app` with a shell script and an AppleScript dialog; Windows `Negative entwickeln.lnk` in the Start menu, which starts `negative-entwickeln.vbs` in the app data folder with `wscript.exe`; Linux `negative-entwickeln.desktop`, which starts `negative-entwickeln.sh` in the app data folder and shows the result with zenity, kdialog or notify-send (whichever is present; the notice at the start only with notify-send).

### Without a terminal: double-click starters

`scripts/rffilmlab.command` (macOS) and `scripts/rffilmlab.bat` (Windows) process both input folders once and keep the window open until you press Enter (macOS) or any key (Windows); after an error it says „Es gab ein Problem – siehe oben.“ (there was a problem, see above). Copy the file from the repository to the desktop, for example. Starting it while the background service is working is harmless: a lock on each input folder prevents double processing, and the starter reports „Der Dienst verarbeitet gerade – bitte später erneut versuchen.“ (the service is busy, try again later).

### Background service

The service watches both input folders (`Negative Farbe/` and `Negative SW/`), waits until copying has finished and then processes the files on its own, each folder in batches of its own. It starts at every login. At the end of each batch a desktop notification shows „N Fotos fertig, M Fehler“ (N pictures done, M errors), with the place of the reasons after errors („… – Details in Negative Farbe/_Fehler“, the input folder of the batch) and with the reason for a folder problem. If a folder is unreachable (e.g. external drive disconnected), the service reports this once (log and notification) and keeps retrying quietly until the folder is back. If a batch fails for an unforeseen reason, it reports that once as well („Unerwarteter Fehler bei der automatischen Verarbeitung – die Negative bleiben liegen, der nächste Versuch folgt von selbst. Bleibt es dabei, hilft das Protokoll weiter.“: unexpected error, the negatives stay where they are, the next attempt follows by itself, the log tells more), writes the details to the log and keeps trying. If a full disk stopped a batch, the service starts no new batch until the drive of `Fotos/` has at least 1 GB more free than when it stopped or 10 minutes have passed (new files in both input folders wait until then). Then it retries the remaining negatives automatically; the notification says so („Sobald wieder Platz frei ist, geht es von selbst weiter.“). Before each batch it checks itself quietly ([self-check](#self-check)); each problem appears as one notification, and again only when it has changed or has gone and come back. It reports a new version once with „Neue Version X verfügbar – siehe Update-Abschnitt auf der Projektseite“. Only one service runs per user; a second start ends at once. When the system ends the service (logout, update on macOS and Linux), it finishes the files in work and starts no further one; the system gives it up to 5 minutes for that (`ExitTimeOut` with launchd, `TimeoutStopSec` with systemd).

**The service follows the switch `service`.** Every run („Negative entwickeln“, `rffilmlab run`) and every run of the installer reconciles it: `service = true` and no service set up – set it up and start it; `service = false` and a service set up – remove it. If it already is as the switch says, nothing is touched. This applies only to runs with the normal configuration file (the service always uses that one); a run with `--config OTHER.toml` neither changes nor checks the service. The service itself re-reads the configuration before each of its batches: changed switches apply from its next batch; changed folders only after the service restarts (e.g. at the next login), which it reports once („Die geänderten Ordner gelten erst nach einem Neustart des Dienstes – bis dahin arbeitet er mit den bisherigen Ordnern weiter.“); if the file is faulty, it keeps working with the last valid settings and reports this once; if it is already faulty when the service starts, the service reports this once („Konfiguration fehlerhaft – die automatische Verarbeitung wartet auf die Korrektur: …“) and begins as soon as the file is corrected. On Windows a running service ends after its current batch once `service = false` is set. The commands below act at once; at the next run, however, the switch applies again. To switch it off for good: set `service = false` or install with `--ohne-dienst`.

```bash
rffilmlab service install
```

```bash
rffilmlab service status
```

```bash
rffilmlab service uninstall
```

Implementation: macOS LaunchAgent `~/Library/LaunchAgents/io.github.jcmx9.rffilmlab.plist` (restarted after a crash), Windows `rffilmlab.vbs` in the startup folder (no admin rights needed), Linux systemd user unit `~/.config/systemd/user/rffilmlab.service` (`Restart=on-failure`). The service runs `rffilmlab -Q watch`; the `PATH` at installation time is taken over so that exiftool is found.

### Self-check

Before every run („Negative entwickeln“, `rffilmlab run`) and before every batch of the service the program checks quietly:

| Check | Message only for a problem |
|-------|----------------------------|
| The four folders are reachable and writable | „Ordner nicht erreichbar – ist das Laufwerk angeschlossen? (…)“ (folder not reachable, is the drive connected?) or „Keine Berechtigung für den Ordner: …“ (no permission); a run then does not start (the service reports folder problems itself, see above) |
| Free space on the drives of the input folders and of `Fotos/` at least 2 GiB (about 2.1 GB; the message gives GB like Finder and Explorer) | „Wenig Speicherplatz frei: 1,5 GB auf dem Laufwerk mit dem Ordner „Fotos“.“ (little free space) |
| exiftool is found | „exiftool wurde nicht gefunden – die Fotos bekommen keine Kameradaten.“ (exiftool not found, no camera data) |
| The flat-field reference (`flatfield`, if set) is usable | „Die Flat-Field-Referenz „leer.arw“ ist übersteuert – bitte die Leeraufnahme kürzer belichten, bis nichts mehr überstrahlt. Die Bilder werden ohne sie entwickelt.“ (the reference is overexposed, expose the blank shot shorter; the pictures are developed without it; likewise: „ist nicht lesbar …“ unreadable, „ist keine lesbare RAW-Datei“ no readable RAW, „zeigt kein Licht“ shows no light) |
| New files in `_Fehler/` of an input folder since the last check | „1 neue Datei in Negative SW/_Fehler – der Grund steht jeweils in der .txt-Datei daneben.“ (1 new file, the reason is in the .txt file next to it; one message per input folder) |
| The background service matches the switch `service` | „Der Hintergrunddienst ist nicht eingerichtet, obwohl „service = true“ eingestellt ist.“ (service not set up although `service = true`; or the other way round) |

If everything is fine, nothing appears. Problems appear as additional lines in the result window of „Negative entwickeln“, on the console for `rffilmlab run`, for the service as one notification each (not repeated at every batch while nothing changes), and always in the log. Which files in `_Fehler/` have been reported, the program remembers once for all runs and the service together (file `selfcheck.json` in the app data folder): a file is reported only once – in the result of the run that put it there, or by the next self-check – and not again by the service or by „Negative entwickeln“. If a `_Fehler/` cannot be read, this record stays unchanged.

### Notice of new versions

With `update_check = true` the program asks GitHub for the latest version at most once in 7 days (before a run or a batch of the service). Exactly one HTTPS request is sent, to `https://api.github.com/repos/jcmx9/real-fast-filmlab/releases/latest` (with the identifier `real-fast-filmlab/<version>`), nothing else – no file names, pictures or settings. As with any web page, GitHub sees the IP address. It waits at most 5 seconds; without internet or on an error nothing happens (the next attempt after 7 days). If the version on GitHub is newer than the installed one, it reports this once per new version:

- „Negative entwickeln“: a line in the result window and the button „Projektseite öffnen“ (open project page), which opens the section [Update](#update) in the browser,
- service: a notification „Neue Version X verfügbar – siehe Update-Abschnitt auf der Projektseite“,
- `rffilmlab run`: a line with the address.

The program never updates itself; the update is started with the command under [Update](#update). `update_check = false` switches the request off completely. A version counts as reported only once the notice was shown: a silent run (`-Q` without `--summary`) and a service with `notify = false` do not use it up. The time of the last request and the reported versions are in `update-check.json` in the app data folder.

## Configuration

### Location of the configuration file

| System | Path |
|--------|------|
| macOS | `~/Library/Application Support/real-fast-filmlab/config.toml` |
| Linux | `~/.config/real-fast-filmlab/config.toml` |
| Windows | `%LOCALAPPDATA%\real-fast-filmlab\config.toml` |

A different file can be given with `--config PATH`. If the file is missing or a folder is not set, the program says which key is missing and where it expects the file. Unknown keys are an error (protection against typos), and so are values of the wrong kind: switches are `true` or `false` (not `"no"` or `1`), numbers stand without quotation marks and are finite (no `inf`), folders and files are full paths (from `/` or `~`, on Windows from `C:\`), because the background service has no folder of its own to count from. The message names the key and what is allowed.

### Example

`rffilmlab config init` (and so the installer) writes every key with its value and a short comment (in German, for the end user), grouped as below; to change something, replace just a value, e.g. `true` with `false`. An excerpt:

```toml
# Ordner
negative_dir = "~/Film/Negative Farbe"  # Eingang Farbnegative: hier RAW-Dateien hineinlegen
negative_bw_dir = "~/Film/Negative SW"  # Eingang Schwarzweiß-Negative
photos_dir = "~/Film/Fotos"             # fertige Bilder
archive_dir = "~/Film/Archiv"           # Originale nach der Verarbeitung

# Ausgaben (JPEG wird immer geschrieben)
dng = true                  # DNG schreiben
tiff = true                 # TIFF schreiben
contact_sheet = true        # nach jedem Lauf ein Kontaktabzug in „Fotos“

# Bildwirkung
contrast = 0.3              # Kontrast, 0 = keiner, üblich 0.2 bis 0.5
saturation = 1.0            # Farbsättigung, 1 = unverändert, kräftiger 1.1 bis 1.3

# Ausrichtung
rotate = 0                  # 0, 90, 180 oder 270 (im Uhrzeigersinn)
mirror = false              # true: von der Schichtseite fotografiert

# Dienst und Betrieb
service = true              # Hintergrunddienst: neue Negative automatisch umwandeln
update_check = true         # höchstens einmal pro Woche nach neuer Version sehen
```

A configuration that lacks keys is completed by `rffilmlab config init` (also on every run of the installer): these keys are added at the end of the file, each with the value that applied so far (default or derived from other keys, e.g. `holder_min` from `holder_delta`; a missing `service` with the current state of the service, so that an update never brings back a removed service; a missing `negative_bw_dir` with the folder `Negative SW` beside the input folder for colour negatives the file names, or with the path given with `--negative-bw`); existing lines and values stay unchanged. A faulty configuration is not touched.

`~` stands for the home folder. The four folders must be different („negative_dir, negative_bw_dir, archive_dir und photos_dir müssen verschiedene Ordner sein“). A missing folder is created during processing only if the folder above it exists; otherwise (e.g. drive not connected) the program reports „Ordner nicht erreichbar“ (folder not reachable) instead of creating the folders on the system disk. `rffilmlab config init` creates the folders including missing parent folders.

### All keys

Every key is optional except `negative_dir`, `photos_dir` and `archive_dir` (a missing one applies with its default; without `negative_bw_dir` only the input for colour negatives exists). The switches `dng`, `tiff`, `contact_sheet`, `service` and `update_check` are all `true` in a new configuration. Types: `path` = text in quotes, `bool` = `true`/`false`, `int`/`float` = number.

#### Folders

| Key | Type | Default | Allowed | Effect |
|-----|------|---------|---------|--------|
| `negative_dir` | path | – (required) | existing folder or one whose parent folder exists | Input for colour negatives: every RAW file in it is developed as colour (gradation `gamma_color`); only files directly in it are processed |
| `negative_bw_dir` | path | empty (no input for black and white) | like `negative_dir`; different from the other three | Input for black-and-white negatives: every RAW file in it is developed as black and white (gradation `gamma_bw`), without the slide check; only files directly in it are processed. `config init` enters the key and creates the folder |
| `photos_dir` | path | – (required) | different from the other folders | Output folder for DNG, TIFF, JPEG of both inputs |
| `archive_dir` | path | – (required) | different from the other folders | Originals of both inputs are moved here after success |

#### Outputs

| Key | Type | Default | Allowed | Effect |
|-----|------|---------|---------|--------|
| `dng` | bool | `true` | `true`, `false` | Write the DNG |
| `tiff` | bool | `true` | `true`, `false` | Write the TIFF (the JPEG is always written) |
| `contact_sheet` | bool | `true` | `true`, `false` | After a run with new pictures, write a [contact sheet](#contact-sheet) into `Fotos/` |
| `dng_finder_preview` | bool | `false` | `true`, `false` | `false`: float16 DNG with Deflate (smaller), not limited: keeps values above the white point and below the black point. `true`: uncompressed uint16 DNG that macOS Finder and Quick Look display (larger), limited to 0–1. Both contain the correction (section 5) |
| `jpeg_quality` | int | `95` | 1–100 | JPEG quality |
| `jpeg_sharpen` | bool | `false` | `true`, `false` | `true`: sharpen the JPEG slightly (step 4.14); TIFF and DNG stay unsharpened |

#### Look

| Key | Type | Default | Allowed | Effect |
|-----|------|---------|---------|--------|
| `contrast` | float | `0.30` | 0–0.8 | Base contrast of every picture (section 5): mid-tone slope 1 + value; `0` = no base contrast |
| `saturation` | float | `1.0` | 1–1.6 | Base saturation of every colour picture (section 5); `1` = unchanged, `1.15` gives every colour picture visibly more colour |
| `flatfield` | path | empty | RAW file | Empty: off. Set: a RAW of the empty holder (without film) on the same light; the light fall-off of lamp and lens is then taken out of every scan (step 2.1). The reference is valid for exactly one setup: the same lens, the same aperture, the same reproduction scale (distance) and the same focus setting as for the scans, the camera the same way round; another setup (another format, another holder) needs a shot of its own. Exposure: so short that nothing clips (the light without film is much brighter than through the film), so do not take over the exposure of the scans. The shot may show the black frame of a holder around the light window. It does not belong in an input folder |

#### Orientation

| Key | Type | Default | Allowed | Effect |
|-----|------|---------|---------|--------|
| `rotate` | int | `0` | `0`, `90`, `180`, `270` | Rotate clockwise (per scanning setup, applies to all files). The starting point is the picture as the sensor recorded it; the camera's orientation flag is not used (step 2.1) |
| `mirror` | bool | `false` | `true`, `false` | Mirror horizontally, before rotating (film shot from the emulsion side) |

#### Correction

All three outputs contain the same correction (section 5); within 0–1 the DNG gives the same values as the TIFF (BW exactly, colour except for pixels with a camera channel outside 0–1). The float16 DNG additionally keeps the values outside 0–1, not limited (step 4.12). The DNG carries a profile with a linear tone curve and without automatic black subtraction, so that Lightroom and Camera Raw show it like the TIFF instead of with their own default curve.

#### Service and operation

| Key | Type | Default | Allowed | Effect |
|-----|------|---------|---------|--------|
| `service` | bool | `true` | `true`, `false` | Background service: `true` = set up, `false` = not set up; every run and the installer reconcile it |
| `update_check` | bool | `true` | `true`, `false` | Look for a new version at most once in 7 days ([Notice of new versions](#notice-of-new-versions)) |
| `notify` | bool | `true` | `true`, `false` | Desktop notification with the result of each run (not for „Negative entwickeln“, which shows its own window); for the service also self-check problems and a new version |
| `slide_reject` | bool | `true` | `true`, `false` | A scan in the input for colour negatives that looks like a slide is not developed and ends up in `_Fehler/`; `false`: it is developed as a negative and only marked (contact sheet „Dia?“, hint of the run; step 2.16) |
| `parallel_jobs` | int | `0` | ≥ 0 | Files processed at the same time; `0` = automatic: min(CPU cores, ⌊half the RAM / 4 GiB⌋, number of files), at least 1. The comment in the file names the automatic value of the computer on which `config init` wrote it |
| `settle_seconds` | float | `5.0` | > 0 | Files must be unchanged this long before a batch starts (a single run waits only while files are still being copied); in watch mode also the retry wait (limited to 5–60 s) |
| `exiftool_path` | path | empty | path to the program | Set: only this program (if the file does not exist, without exiftool). Empty: `exiftool` on the `PATH`, otherwise the installer's copy in the app data folder |

The amount of output is chosen only on the command line (`-Q`, `-v`, `-vv`); a key `verbosity` in the file is ignored.

#### Expert thresholds

Only needed if detection fails on unusual material. Names as in the code (`AnalyzerSettings`, `RollSettings`); the steps are explained in [Processing step by step](#processing-step-by-step).

An update keeps changed values. `rffilmlab config init --negative … --photos … --archive … --expert-reset` sets every expert threshold back to its default; all other keys stay unchanged.

| Key | Type | Default | Allowed | Effect |
|-----|------|---------|---------|--------|
| `crop_inset` | float | `0.01` | 0–0.1 | Largest safety margin of the crop: share of each side of the frame by which the crop moves inwards at one of its ends at most (0.01 = 1 %). Only as much is cut as clear film stands in the frame there (step 2.12); the proportions are kept. `0` switches the margin off |
| `measure_inset` | float | `0.10` | 0–0.25 | Inner measurement window: share of the crop's height/width left out on each side (0.10 = inner 80 %) |
| `holder_delta` | float | `1.8` | > 0 | Film mask: density above the clearest base up to which a pixel counts as film |
| `holder_min` | float | `1.0` | ≥ 0.3 | Translucent holder: minimum density above the clearest base from which a border strip can count as holder (step 4). Effective is max(0.3, min(`holder_min`, `holder_delta`)): lowering `holder_delta` needs no change of `holder_min` |
| `gap_delta` | float | `0.10` | > 0 | Strict base pixel (gap between frames): density limit above the base |
| `gap_std` | float | `0.03` | > 0 | Strict base pixel: limit of the local standard deviation |
| `loose_delta` | float | `0.15` | > 0 | Loose base pixel (edge trimming): density limit above the base |
| `loose_std` | float | `0.08` | > 0 | Loose base pixel: limit of the local standard deviation |
| `aspect_tol` | float | `0.08` | > 0 and < 1 | Snap to a film format if the aspect ratio deviates by less than this (relative) |
| `min_skew_deg` | float | `0.2` | 0–45 | Smallest skew angle that is corrected (degrees) |
| `max_skew_deg` | float | `5.0` | 0–45 | Largest skew angle that is corrected (degrees) |
| `dmin_percentile` | float | `0.2` | 0–100 | Percentile (in %) of the density over the film mask that counts as film base |
| `white_percentile` | float | `99.5` | > 0 and ≤ 100 | Percentile (in %) of the density in the inner window that counts as white point |
| `edge_white` | float | `0.10` | 0–0.5 | White point: bright picture parts near the border may raise it by at most this much density (step 2.15); `0` = only the inner window counts |
| `bw_threshold` | float | `0.03` | > 0 | Limit of the contact-sheet hints „sieht farbig aus“ and „sieht schwarzweiß aus“: channel deviation (99.9th percentile; step 2.16). A picture in the input for colour negatives that stays below it is also never taken for a slide. How a picture is developed is decided by the input folder alone |
| `slide_range` | float | `1.7` | 0–5 | Slide check: a colour picture whose density range in red reaches this value counts as a slide; `0` switches the check off (step 2.16) |
| `slide_mask` | float | `0.25` | 0–2 | Slide check: down to 0.3 below `slide_range` a picture is in doubt if its film base is denser in blue than in red by less than this value (no orange mask); `0`: never in doubt (step 2.16) |
| `gamma_color` | float | `0.6` | > 0 | Gradation of colour film in the conversion to linear light |
| `gamma_bw` | float | `0.65` | > 0 | Gradation of black-and-white film |
| `hue_tol` | float | `0.06` | > 0 | Roll grouping: largest distance of the film-base hue |
| `highkey_delta` | float | `0.10` | ≥ 0 | High-key fallback: minimum lift of the film base in every channel |
| `uniform_ratio` | float | `2.0` | ≥ 1 | High-key fallback: largest lift at most this times the smallest |
| `crossover_limit` | float | `0.10` | 0–0.5 | Colour crossover correction: a frame may deviate from the value of its roll by at most this much; `0` switches the correction off (step 3.4) |
| `crossover_roll_limit` | float | `0.30` | 0–0.5 | Colour crossover correction: the value of the roll is at most this far from 1 (step 3.4) |
| `white_limit` | float | `0.10` | 0–0.5 | Colour of the white point: a frame may deviate from the roll by at most this much (step 3.5); `0` = every frame keeps its own white point |

### Fixed values (not configurable)

| Constant | Value | Module | Meaning |
|----------|-------|--------|---------|
| `PREVIEW_EDGE` | 1000 | `core/analyzer.py` | Analysis preview: step n = max(1, ⌊long edge / 1000⌋) |
| `EDGE_BAND_FRACTION` | 0.6 | `core/analyzer.py` | Trimming: remove column/row while > 60 % loose base pixels |
| `GAP_FRACTION` | 0.9 | `core/analyzer.py` | Gap: column/row with > 90 % strict base pixels; rebate behind a soft film edge: > 90 % loose base pixels |
| `BAR_SPAN`, `BAR_FLOOR`, `BAR_SHARE` | 0.04, 0.30, 0.3 | `core/analyzer.py` | Narrow bar: valley at most 4 % of the longer side of the film box wide (also the nearness to an end), bottom at most 0.30 above the base, valley on > 30 % of the lines across |
| `BAR_FIT`, `BAR_FAINT_DEPTH` | 0.5, 2.0 | `core/analyzer.py` | Bar inside the frame: a reading wins with at most half the deviation of the other; faint bar: valley ≥ 2 × `gap_delta` deep |
| `BAR_EXACT`, `BAR_SOLID` | 0.01, 0.95 | `core/analyzer.py` | Bar near an end: a frame cut there that meets its format to 1 % stands; above that it is checked whether the bar is a line in the picture. Picture before the bar: lines that are film to > 95 % |
| `GIVEN_MIN_SIDE`, `GIVEN_MAX_ANGLE`, `GIVEN_SLACK` | 0.02, 45°, 0.002 | `core/geometry.py` | Crop from the file: usable from 2 % of the picture side per direction, up to 45° of rotation, at most 0.2 % outside the picture |
| `OUTSIDE_FRACTION` | 0.5 | `core/analyzer.py` | Soft film edge: a column/row of the film box with > 50 % outside the film mask does not count as edge |
| `EDGE_FACTOR` | 2.5 | `core/analyzer.py` | Anchored edge: edge score ≥ 2.5 × typical score |
| `EDGE_WINDOW` | 0.06 | `core/analyzer.py` | Search window around an end: ±6 % of the axis length |
| `EDGE_BAND` | 0.04 | `core/analyzer.py` | Skew: band per edge, 4 % of the longer side of the rough rectangle inwards and outwards |
| `COARSE_STEP`, `FINE_STEP` | 0.25°, 0.02° | `core/analyzer.py` | Skew: step of the coarse and of the fine search |
| `MIN_GAIN` | 0.01 | `core/analyzer.py` | Skew: less than 1 % gain over 0° = no edge, the film mask outline applies |
| `HOLDER_P10` | 0.8 | `core/analyzer.py` | Translucent holder: 10th percentile ≥ 0.8 × `holder_min` |
| `HOLDER_STEP` | 0.005 | `core/analyzer.py` | Translucent holder: base-like line within max(2, 0.5 % of the long edge) |
| `STRIP_FRAME_SHARE`, `STRIP_AREA_SLACK` | 0.005, 0.03 | `core/analyzer.py` | Translucent holder: a confident frame is detected again if more than 0.5 % of its area are holder strips; beyond that the new one may be at most 3 % smaller |
| `BORDER_MARGIN` | 0.02 | `core/analyzer.py` | Bare light: border of 2 % of the long edge per side left out for the first base estimate |
| `BARE_GAP` | 0.2 | `core/analyzer.py` | Bare light: more than 0.2 below the first base estimate |
| `RIM_COVERAGE` | 0.8 | `core/analyzer.py` | Bare light: clear pixels along at least 80 % of each of the four image sides are the rebate of a frame, not light |
| `BOX_PERCENTILE`, `LINE_FLAT`, `LINE_RANGE`, `LINE_SURE` | 0.05 %, 0.05, 1.0, 2 | `core/analyzer.py` | Light beside the film: clearest pixels for the film box (0.05th percentile); pixels of a clear line deviate from its median by at most 0.05; a line more than 1.0 above the clearest pixels is no film base; a line with picture on both sides counts twice |
| `PATCH_DECILE`, `PATCH_BIN`, `PATCH_VALLEY` | 10 %, 0.02, 0.1 | `core/analyzer.py` | Bare light in patches: clearest 10 % of the pixels, density grid 0.02, valley = cells with at most 10 % of the highest cell below |
| `PATCH_MIN_COUNT`, `PATCH_AREA_RATIO`, `PATCH_SPAN`, `PATCH_MIN_PIXELS` | 4, 4, 0.25, 9 | `core/analyzer.py` | Bare light in patches: at least 4 patches, the largest at most 4 × the smallest, none longer than 25 % of the long edge, ones smaller than 9 pixels do not count |
| `BW_PERCENTILE`, `BW_BLOCK`, `COLOUR_BLOCK`, `COLOUR_CLEAR` | 99.9, 4, 16, 2.0 | `core/analyzer.py` | Does the picture show colour: percentile of the block deviation; block size in preview pixels for „sieht schwarzweiß aus“ and for „sieht farbig aus“; „sieht farbig aus“ from 2 × `bw_threshold` |
| `SLIDE_DOUBT` | 0.3 | `core/analyzer.py` | Slide check: width of the range of doubt below `slide_range` |
| `SLIDE_HINT_NAMES` | 3 | `service/batch.py` | Slide hint: it names this many files and counts the rest |
| `HOLDER_MIN_FLOOR` | 0.3 | `config.py` | Lower bound of `holder_min` |
| `ASPECTS` | 1:1 = 1.00, 6x7 = 1.24, 6x4.5 = 1.35, 3:2 = 1.50 | `core/analyzer.py` | Film formats for snapping |
| `CROP_INSET` | 0.01 | `core/geometry.py` | Default of `crop_inset` |
| `RIM_LINES`, `RIM_SHADOW` | 2, 2 | `core/analyzer.py` | Safety margin: two rows of the preview behind the clear rim are cut as well (with one, a seam of about 6 pixels of the full resolution stayed on real scans); clear film that reaches further than 2 × `crop_inset` into the frame is a shadow of the picture and no rim |
| `MEASURE_INSET` | 0.10 | `core/geometry.py` | Default of `measure_inset` |
| `EDGE_INSET` | 0.03 | `core/geometry.py` | White point: window for bright picture parts at the border, 3 % smaller than the crop on every side |
| `PICTURE_INTERPOLATION` | Lanczos (8 × 8) | `core/geometry.py` | Deskew of the picture at full resolution |
| `MAX_BALANCE_GAIN` | 16 | `fileio/raw_loader.py` | largest lift of a channel for the demosaicing |
| `EDGE_TOLERANCE`, `FIT_EDGE_FACTOR` | 2 px, 2.5 | `core/geometry.py` | Frame size of the roll: an edge may lie 2 preview pixels beside the expected place; clear edge = 2.5 × typical edge value |
| `FORMAT_EDGE_FACTOR` | 25 | `core/geometry.py` | Format of the roll: a frame of the roll that cuts into a confident frame of another format needs a strong edge (25 × typical edge value) or unexposed film at each end. In real pictures the strongest 1 % of the edges in the picture content mostly reach 3 to 23 times the typical value, the edge of a frame border at the gap 100 times |
| `MIN_SPREAD` | 0.05 | `core/converter.py` | Smallest density range per channel |
| `black_point(percentile)` | 0.5 | `core/converter.py` | Black point: 0.5th percentile of the luminance |
| `EPS` | 1/65535 | `core/converter.py` | Smallest value before the logarithm |
| `BASE_CONTRAST`, `BASE_SATURATION` | 0.30, 1.0 | `core/look.py` | Defaults of `contrast` and `saturation` |
| `MAX_TOTAL_CONTRAST`, `MAX_TOTAL_SATURATION` | 0.8, 1.6 | `core/look.py` | Upper limits for base value plus top-up |
| `COLOR_STRENGTH`, `BW_STRENGTH` | 1.0, 0.5 | `core/look.py` | Strength of the top-up for colour and BW |
| `SPREAD_TARGET`, `MAX_CONTRAST` | 0.70, 0.35 | `core/look.py` | Contrast top-up (group) |
| `CHROMA_TARGET`, `SAT_GAIN`, `MAX_SATURATION`, `CHROMA_FULL` | 0.10, 1.5, 1.15, 0.5 | `core/look.py` | Saturation top-up and chroma weighting |
| `SAMPLE_STEP` | 4 | `core/look.py` | Look statistics on every 4th pixel |
| `MID_BAND`, `MIN_MID_PIXELS` | 0.05, 200 | `core/crossover.py` | Crossover: mid-grey pixels with \|x_G − 0.5\| < 0.05; fewer than 200 in the inner window: no measurement |
| `MID_CLIP` | 0.05–0.95 | `core/crossover.py` | Crossover: mids are clipped to this range before the logarithm |
| `ROLL_MIN_FRAMES`, `ROLL_AGREEMENT` | 3, 0.8 | `core/crossover.py` | Crossover per roll: at least 3 measured colour frames, ≥ 80 % of them on the same side of the green median for R and for B |
| `ROLL_LIMIT` | 0.30 | `core/crossover.py` | Default of `crossover_roll_limit` |
| `ROLL_MIN_FRAMES`, `SIZE_TOLERANCE` | 3, 0.03 | `core/rolls.py` | Roll values for white colour and frame size: at least 3 frames; frame sizes within 3 % count as equal |
| `FORMAT_MAJORITY`, `SIZE_NOTE_TOLERANCE` | 0.75, 0.06 | `core/rolls.py` | Format of the roll: the format of at least 75 % of a group's confident frames (smallest case: 3 of 4). Same format, but more than 6 % larger or smaller: note „Bildgröße anders als die Rolle“ (correctly cropped frames of real rolls differ from the median by up to 4.4 %; the smallest step between two formats is 8.9 %) |
| `BASE_TOO_DARK`, `BASE_CLIPPED` | 0.125, 0.98 | `core/rolls.py` | Hint about the scan exposure: film base below one eighth of, or at the limit of, the sensor range |
| `KEYSTONE_TOLERANCE` | 0.4° | `core/rolls.py` | Hint when opposite frame edges differ by more in the median of the run |
| `MAP_EDGE`, `BLUR_FRACTION`, `CENTRE_FRACTION` | 256 px, 0.05, 0.1 | `fileio/flatfield.py` | Flat field: size of the fall-off map, blur (5 % of its long edge), central region taken as "full light" |
| `MIN_GAIN`, `MAX_GAIN`, `ASPECT_TOLERANCE` | 0.2, 1.5, 0.02 | `fileio/flatfield.py` | Flat field: limits of the fall-off; reference and scan must have the same proportions (± 2 %) |
| `LIT_FRACTION`, `LIT_MARGIN`, `MIN_WEIGHT` | 0.25, 2 px, 0.001 | `fileio/flatfield.py` | Flat field: lit is what lies above 25 % of the reference's peak in its brightest channel; 2 map pixels at the border of that area (the soft window edge) do not count; where less than 0.1 % of the blur kernel is lit, the value of the nearest pixel with a measurement applies |
| `CLIP_LEVEL`, `CLIP_SHARE`, `DARK_LEVEL` | 0.98, 0.01, 0.01 | `fileio/flatfield.py` | Flat field: the reference is overexposed if more than 1 % of the lit area reaches 98 % of the sensor range; without light if its peak is below 1 % |
| `SHARPEN_SIGMA`, `SHARPEN_AMOUNT` | 1.0 px, 0.5 | `service/render.py` | JPEG sharpening (`jpeg_sharpen`) |
| `SAMPLE_MAX_PIXELS` | 87,381 | `core/crossover.py` | Density sample of the inner window per frame (at most 1 MiB) |
| `PREVIEW_LONG_EDGE` | 1024 | `service/render.py` | Long edge of the preview embedded in the DNG |
| `MEMORY_PER_WORKER` | 4 GiB | `system.py` | RAM budget per parallel job |
| `STALE_TEMP_SECONDS` | 3600 | `service/batch.py` | From this age on step 1.5 cleans up leftover temporary files |
| `NAME_ATTEMPTS` | 5 | `service/batch.py` | Outputs: this many names are tried when a name was taken in the meantime |
| `STALE_TEMP_NAMES`, `ARCHIVE_TEMP_NAME` | `.<name>.tmp.<pid>.<random>`, `<name>_exiftool_tmp` | `service/batch.py` | Name form of these temporary files (`Fotos/`, `Archiv/`) |
| `TIMEOUT_SECONDS` | 300 | `fileio/exiftool.py` | Longest run time of one exiftool call |
| `RESCAN_SECONDS` | 60 | `service/watcher.py` | Watch mode: rescan the folder at least once a minute |
| `COPY_WAIT_SECONDS` | 600 | `service/settle.py` | Settle gate: for this long a file that is still being copied holds the others back |
| `STOP_TIMEOUT_SECONDS` | 300 | `service/daemon.py` | Service: time the system gives the service to end (macOS, Linux) |
| `MIN_BACKOFF`, `MAX_BACKOFF` | 5 s, 60 s | `service/watcher.py` | Watch mode: limits of the wait before a retry |
| `DISK_FULL_PAUSE` | 600 s | `service/watcher.py` | Watch mode: longest pause after a full disk while not enough space becomes free |
| `DISK_FULL_RESUME_BYTES` | 1 GiB | `service/watcher.py` | Watch mode: this much more free space than at the stop ends the pause early |
| `FINDER_BUSY_DAY` | 1984-01-24 (±12 h) | `service/settle.py` | macOS: creation date the Finder gives a file while copying it |
| `LOW_SPACE_BYTES` | 2 GiB | `service/selfcheck.py` | Self-check: below this, warning „Wenig Speicherplatz frei“ (little free space) |
| `CHECK_INTERVAL_SECONDS` | 7 days | `service/update.py` | At most one request for a new version in this interval |
| `TIMEOUT_SECONDS` | 5 s | `service/update.py` | Longest wait for GitHub's answer |
| `COLUMNS`, `THUMB_SIZE`, `LABEL_HEIGHT` | 6, 320 × 240 px, 28 px | `service/contact_sheet.py` | Contact sheet: columns, box per thumbnail, room for the file name |
| `NOTE_HEIGHT`, `NOTE_FRAME` | 20 px, 3 px | `service/contact_sheet.py` | Contact sheet: line for the review note, width of the frame around a marked picture |
| `SHEET_MAX_PICTURES` | 300 | `service/contact_sheet.py` | Contact sheet: at most this many pictures per file, beyond that „Teil 1“, „Teil 2“ … (part 1, part 2) |
| `GAP`, `MARGIN`, `FONT_SIZE`, `QUALITY` | 16 px, 24 px, 14 px, 85 | `service/contact_sheet.py` | Contact sheet: gap, margin, font size (Pillow's default font), JPEG quality |

## Processing step by step

### Overview

Each run processes the files of each input folder as a batch of its own, in two passes: **pass 1** analyses every file on a small preview, then the **roll context** compares the files with each other, and **pass 2** develops every file at full resolution and writes the outputs. Whether a picture is developed as colour or as BW is decided by the input folder (`Negative Farbe/` or `Negative SW/`); it is not determined from the picture. Three regions of the scan are distinguished, and they are determined in this order:

1. **Film mask** – the whole film strip in the picture (frames, gaps between frames, rebate), without the holder. The film base `d_min` is measured here.
2. **Crop** – the detected frame (or the crop the file brings along, step 2.2a), determined first and completely (deskew, edges, gaps, format snapping, safety margin inwards). TIFF and JPEG are cut to it; the DNG carries it as a resettable crop setting. Whether the picture shows colour is measured here (step 2.16).
3. **Inner window** – the frame with its full safety margin (`crop_inset` at each end) without `measure_inset` (10 %) of its height/width on every side (inner 80 % × 80 %), always placed relative to the *final* frame. White point, black point, crossover and all look statistics are measured here, so that a sliver of rebate or holder at the edge cannot shift them. White and black point apply to this one frame only (normalisation per frame, see Principles).

### 1. Trigger and batch start

1. **Trigger.** `rffilmlab run` (or `rffilmlab` without a command, the program „Negative entwickeln“ or a double-click starter) processes both input folders once, each in a batch of its own: first `Negative Farbe/`, then `Negative SW/`. If a full disk or a vanished drive stops a batch, the other folder waits too. In watch mode (`rffilmlab watch`, background service) a file system event or, at the latest, a rescan every 60 s wakes the program; files already waiting are processed at start. There, too, each input folder has its own batches (colour first), each with its own settle phase.
2. **Settle gate.** In watch mode: every 0.5 s the size and modification time (`mtime_ns`) of all candidate files are read; a file that cannot be opened for reading yet (Windows while copying) or that the macOS Finder is still copying (creation date 1984-01-24, `FINDER_BUSY_DAY`) counts as "being copied". The batch starts once sizes and times have not changed for `settle_seconds` (5 s) and no file is being copied any more: the frames of a film belong into one batch, so that the roll context can compare them all. If a copy does not end for 10 minutes (a file that is locked for good), the rest goes on without that file. Failed files that stayed in the input folder are skipped until their size or time changes (a run via „Negative entwickeln“ or `rffilmlab run` tries them again). A single run takes files that have been unchanged for `settle_seconds` and are not recognisably being copied at once; if a file was changed more recently or is still being copied, it waits for the same settle gate, that is also for the end of the copying (at most 10 minutes; after that it leaves out files that are still being copied). The sidecars of the RAW files (`<name>.xmp`) are candidates too: a run does not start while one of them is still being written.
3. **Folders.** `negative_dir`, `photos_dir` and `archive_dir` must be set, and all four folders must be different („negative_dir, negative_bw_dir, archive_dir und photos_dir müssen verschiedene Ordner sein“; the folder itself is compared, not its spelling: a link to a folder, or another upper/lower case on a file system that does not tell them apart, is the same folder). A missing folder is created only if the folder above it exists. If a folder is unreachable or not writable (also when creating the lock file or reading the input folder), the run ends with a clear message, e.g. `Error: Ordner nicht erreichbar – ist das Laufwerk angeschlossen? (<path>)` (folder not reachable, is the drive connected?), `Keine Berechtigung für den Ordner: …` (permission denied), `Der Ordner ist schreibgeschützt: …` (read-only) or `Kein Speicherplatz mehr frei: …` (disk full) (exit code 1). Watch mode reports this once in the log and as a notification, retries quietly every min(60, max(5, `settle_seconds`)) s (if an input folder itself is unreadable, at the latest at the rescan every 60 s) and reports again only on a change.
4. **Lock.** Exclusive, non-blocking lock per input folder, on `.rffilmlab.lock` in it (e.g. `Negative Farbe/.rffilmlab.lock`). If another run holds it, this run ends immediately without touching anything („Der Dienst verarbeitet gerade – bitte später erneut versuchen.“, exit code 0; the message appears only if nothing was processed in the other input folder either); watch mode retries after min(60, max(5, `settle_seconds`)) s. File systems without lock support (some network drives): the lock then lies in the program data of this computer (`locks/<id of the folder>.lock`) and still guards against a second run on the same computer; if that cannot be created either: warning, run without lock.
5. **Cleanup.** Temporary files of interrupted runs that are older than 1 h are deleted. In `Fotos/` only regular files count whose whole name has exactly the program's own form: `.<name>.tmp.<pid>.<random>` with at most one extension (`<pid>` digits only, `<random>` eight hex digits) and `<name>_exiftool_tmp` of an interrupted exiftool. `Archiv/` holds originals, so there the content decides: a copy `.<name>.tmp.<pid>.<random>` is only deleted while `<name>` still waits in an input folder and begins with exactly its bytes. Otherwise it stays (hidden, it takes up space and can be deleted by hand); the cleanup never deletes a file with a RAW extension in `Archiv/`. A file that only has a similar name (for example `.film.tmp.scan.arw`) and a link stay: it might be an original.
6. **Input list.** Per input folder the files directly in it (no subfolders, so `_Fehler/` is ignored) whose extension is a known RAW format (case does not matter), excluding names starting with `.` (hidden files, macOS `._` AppleDouble files). Sorted by name.
7. **exiftool and parallelism.** exiftool is looked up: if `exiftool_path` is set, only there; otherwise on the `PATH`, then the installer's copy in the app data folder (if missing: one warning). Number of parallel jobs: see `parallel_jobs`. Parallel jobs are threads; they do not change the result.

### 2. Pass 1: analysis of every file

On a preview of the half-resolution RAW. A file that fails here goes to `_Fehler/` immediately; only with too little memory or a file system error does it stay in the input folder (step 4.18).

1. **Loading.** LibRaw (via rawpy) decodes the RAW at half resolution with 16 bit, linear (gamma 1), without white balance (all multipliers 1), without auto brightness, in the camera's own RGB colour space; demosaicing is LibRaw's default. The picture is decoded as the sensor recorded it (`user_flip = 0`): the camera's orientation flag is arbitrary when the camera points straight down at the film, so `rotate` and `mirror` alone set the orientation; all outputs carry `Orientation = 1`. The values keep the sensor's scale (`adjust_maximum_thr = 0`; LibRaw would otherwise rescale a file to its own brightest pixel, which shifts the densities from frame to frame) and are divided by 65535 (0–1). The camera colour matrix (XYZ → camera) is read along; if it is missing, the identity matrix is used. The *scan exposure* is read from the shooting data: log10(shutter time · ISO / aperture²); without a time or ISO value it counts as unknown, a missing aperture (manual lens) counts as 1. *Flat field:* if `flatfield` is set, the reference is decoded once at half resolution, reduced to a map with a long edge of 256 pixels, blurred (sigma 5 % of the long edge; dust on the reference therefore leaves no marks) and normalised per channel to the mean of its central tenth (fall-off, limited to 0.2–1.5). The blur runs over the lit area only (brightest channel above 25 % of the peak, without 2 pixels at its border): if the reference shows the light window of a holder in a black frame, the frame thus does not run into the map; outside the lit area the map carries on the value at its border. Every scan is divided per channel by the map brought to its size. A reference that cannot show the fall-off is not used, and the scans are developed without it: unreadable, without light (peak below 1 % of the sensor range) or overexposed (more than 1 % of the lit area at 98 % of the sensor range – clipped light is equally bright everywhere, however strong the fall-off). The [self-check](#self-check) reports that. If the reference has other proportions than a scan (± 2 %), that scan is developed without it; this appears as a hint in the result of the run (step 3.7).
2. **Preview.** Every n-th pixel in both directions, n = max(1, ⌊long edge / 1000⌋), so the long edge of the preview is 1000–1999 pixels.
2a. **Crop from the file.** If the file brings a Camera Raw crop along (`crs:HasCrop = True` with `CropTop`, `CropLeft`, `CropBottom`, `CropRight` and `CropAngle`; for a DNG in the embedded XMP, for every other RAW in the sidecar `<name>.xmp` or `<name>.XMP` next to it), it replaces the frame search of steps 4–11. The values are fractions of the picture as the sensor recorded it (before any orientation; the program decodes in that position too). With an angle, left/top and right/bottom are the two opposite corners of the turned rectangle: the picture is turned counter-clockwise by `CropAngle` around the middle between the two corners, then the crop stands upright in the same place. It is used exactly as it is (no safety margin, no snapping) and counts as confident; the nearest format is named if it lies within `aspect_tol`, otherwise `free`. The film mask is the crop itself: white point and all further measurements run inside it. *Film base:* a crop set to the picture or to a part of it shows no unexposed film. So the exposed picture around the crop is followed to its end, and the clear film next to it counts for `d_min` as well. (a) A *clear patch* is even (largest minus smallest value in the window of the film mask of step 4 ≤ `loose_delta`) and at most `loose_delta` denser than the clearest part of the picture (0.5th percentile of `lum` inside the crop): unexposed film, bare light, or a deep even shadow. (b) The *picture* is everything that can be reached from the crop without crossing a clear patch or anything that is `holder_min` (1.0) denser than the clearest part (a holder); it ends at the clear film around it. (c) Film base is what of a clear patch lies at most one window away from the picture and is no denser than its clearest part. Beside a picture lies film; bare light shows only beyond the film's edge or beyond a holder, that is further away. If nothing is found (holder right at the picture), the clearest part of the picture counts as the film base; in a roll the high-key fallback may then apply (step 3.2). If a crop ends exactly on the edge of a film with bare light next to it, this cannot be told from a crop that ends on the picture with clear film next to it; the light is then measured as the film base. An orientation stored in the file is not evaluated, as for every picture; `rotate` and `mirror` then act on the cropped picture as on any other. Other settings (exposure, white balance and so on) are not read. Reason of the crop: `crop taken from the file`, with an angle `crop taken from the file (turned -1.50°)`; the log reports „<file>: Zuschnitt aus Datei übernommen“ (in the log file `crop taken from the file`). *Unusable crop:* if values are missing or no numbers, if a side lies more than 0.2 % outside the picture (`GIVEN_SLACK`; less is limited), if the angle is larger than 45° (`GIVEN_MAX_ANGLE`), if the crop is shorter than 2 % of the picture side in one direction (`GIVEN_MIN_SIDE`; empty or upside down) or if it does not fit the picture once upright, the log warns „<file>: Der Zuschnitt aus der Datei ist unbrauchbar; es wird automatisch zugeschnitten“, the picture runs as without a crop, and the run names the number as a hint. *No crop:* `HasCrop = False`, `AlreadyApplied = True`, a sidecar without a crop, one that cannot be read, one above 16 MiB or one with a document type declaration (`<!DOCTYPE`, which XMP does not have) change nothing; the result is the same to the byte as without a sidecar. *Own DNG:* a DNG this program wrote (profile name `rffilmlab linear` or software `real-fast-filmlab …`) is a developed picture and no scan; it goes to `_Fehler/` with that reason.
3. **Density.** Per channel D = −log10(max(T, 1/65535)), T = linear value. On a negative the film base has the lowest density, the brightest parts of the scene the highest. For detection the channel mean `lum` is used.
4. **Film mask** (region 1). Reference `d_ref` = 0.5th percentile of `lum` (the clearest film base), measured without *bare light*: pixels more than 0.2 below the 0.5th percentile of the image interior (without a 2 % of the long edge border on each side) are a strip of light at the image border (no film) and count neither for `d_ref`, nor for the film mask, nor for `d_min`. This works only while the part of the strip inside the interior is below 0.5 % of the interior pixels; above that the strip itself sets the percentile, and only the second rule finds it (*light beside the film*, below). *Rebate all around:* if a frame fills the scan, its clear rebate lies in that border as well, and if no shadow in the picture is as clear as the film base, it would look like bare light. Light beside the film or through a gap in the holder, however, lies along one side or two opposite ones, and perforation shows in patches; only the rebate of a frame runs along all four sides. If the clear pixels within the border cover at least 80 % of the length of each of the four image sides, nothing counts as bare light by this rule. *Light beside the film:* a strip of film that is shorter or narrower than the holder's window leaves light beside it, of any width and anywhere in the image. That light is the clearest part of the scan, as the film base is in a scan without it; the density alone does not tell the two apart. The film itself does: its unexposed parts are straight lines that cross it from edge to edge (bars between the pictures, rebate), and all have the same density, the film base. The search runs in the *film box*, the bounding rectangle of whatever is at most `holder_delta` denser than the clearest pixels of the image (0.05th percentile of `lum`, `BOX_PERCENTILE`). A *line* is at least 2 neighbouring columns (or rows) of the film box in each of which more than 90 % of the pixels deviate from the column's median by at most 0.05 (`LINE_FLAT`), and whose median lies at most 1.0 (`LINE_RANGE`) above the clearest pixels. Lines whose densities differ by less than 0.2 (`BARE_GAP`) form a level. Every line gives its level one vote; a line with picture on both sides gives two (`LINE_SURE`), for it is a bar between two pictures and therefore film for certain. Picture on a side means: within 4 % of the longer side of the film box there are at least max(3, longer side / 100) columns whose median lies more than 0.10 above the line and whose 10th percentile lies less than 1.0 above it (a holder is dense from end to end, a picture is not). The level with the most votes is the film base, the clearer one in a tie. Bare light is every connected area that is more than 0.2 clearer than that level and reaches an edge of the film box to within max(3, long edge / 100) pixels: the light lies between the film and the window's edge, a clear spot in the middle of the film does not. A strip of light behind the film end is a line itself, but one against several of the film; a wedge of light or a slit is none at all. The rule needs the holder: if the film box is the whole image (a scan cut to the picture, without holder and rebate), nothing is searched, for the straight lines of such a scan are areas of the picture (an even sky, a wall), and what is clearer than they are is its shadows. Without any line nothing is found either. Pixels with `lum < d_ref + holder_delta` (1.8) are film, denser pixels are holder. Then morphological opening and closing with a square kernel of max(3, long edge / 100) pixels (odd), and only the largest connected region is kept. If there is none, the whole picture counts as film. *Translucent holder:* border strips are searched that are less dense than `holder_delta` but clearly denser than the base. Per image side, the columns (left/right) or rows (top/bottom) from the image border inwards count whose density above `d_ref` has, over the whole side length, a median ≥ `holder_min` (1.0) and a 10th percentile ≥ 0.8 × `holder_min` (uniformly dense along ≥ 90 % of the side). Such a strip only counts as holder if a base-like line (median ≤ `d_ref` + `loose_delta`, the rebate) follows within max(2, 0.5 % of the long edge) lines; the strip then reaches up to that line. A bright motif area at the border (sky) has no such line after it and stays film. The strips are taken out of the film mask, steps 6–11 run again, and the result is used only if it is confident; otherwise everything stays as with the fixed threshold. After deskewing, the rotated preview is treated the same way: if the holder lies askew in the image together with the film (a turned camera), its strips run along the image borders only then. This happens when the detection with the fixed threshold is not confident (step 11) or when its frame reaches into such a strip (more than 0.5 % of its area); whether the first run happened to be confident therefore does not decide whether a translucent holder stays in the crop. A frame that was confident may only lose what the strips took from it (area ≥ (1 − strip share)² × 0.97 of the previous one); if a wide "strip" cuts deeper into it, it is picture and not holder, and the first result stays. With dense film holders the strips lie outside the film mask and thus outside any frame; a confident detection then stays unchanged. *Bare light in patches* (e.g. visible perforation) is recognised but not corrected: among the clearest 10 % of the pixels of the image interior there is a second cluster, at least 0.2 clearer than the rest (with a valley of density cells of 0.02 holding at most 10 % of the highest cell below in between), spread over at least 4 patches of similar size (the largest at most 4 × the smallest, from 9 pixels on), none of which is longer than 25 % of the long edge. The reason of the crop then says `patches of bare light inside the film (perforation?): the film base may be measured on them`: the film base may have been measured on these patches, and the picture then keeps the colour of the film mask.
5. **Skew** (from the outer edges of the frame). Steps 6–11 first run without rotation and give a rough frame rectangle: the edges of the segment found *before* format snapping and shortening (steps 9–10), or the bounding box of the film mask if the detection is not confident. So the angle does not depend on which end is shortened. Edge map = magnitude of the gradient of `lum`, only on film pixels (film mask shrunk by max(3, long edge / 100) pixels, odd; the film/holder edge does not count) and only in four bands around the outer edges of this rectangle: per edge 4 % of its longer side inwards and outwards. The interior of the frame does not count, so lines in the motif do not influence the angle. The band pixels are rotated by a trial angle θ (counter-clockwise, around the image centre, as in deskewing); score = sum of the squared row profiles of the top and bottom bands plus sum of the squared column profiles of the left and right bands (profile step 1 pixel, linear split onto the two neighbouring cells after a fixed random offset of ±0.5 pixel per pixel, so that the pixel grid does not favour 0°). θ runs from −`max_skew_deg` to +`max_skew_deg` (5°) in steps of 0.25°, then in steps of 0.02° within ±0.25° around the best coarse result (13 steps per side); on a tie the smaller |θ| wins, for ±θ the negative one. If the best score is less than 1 % above the one at θ = 0 (no noticeable edge), `cv2.minAreaRect` around the outline of the film mask gives the angle instead, normalised to −45° to +45°. Only if `min_skew_deg` (0.2°) ≤ abs angle ≤ `max_skew_deg` (5°) are preview and mask rotated around the centre by this angle and steps 6–11 run again on the rotated image; otherwise the angle is 0 and the result of the first run applies. If the first run was confident but the second (rotated) one is not, the unrotated result of the first run applies as well (angle 0). *Parallel edges:* if the edges give an angle, each of the four bands is also scored on its own over the coarse angles (peak refined by a parabola; a band without a clear edge does not count), and the difference top − bottom and left − right is kept. A single frame is unreliable here; only the median over the whole run is used (step 3.7).
6. **Base pixels.** Local standard deviation of `lum` in a window of max(3, long edge / 100) pixels (odd: `max(3, edge // 100) | 1`), over film pixels only (the holder cannot raise it at the film edge). *Strict* base pixel: `lum < d_ref + gap_delta` (0.10) and standard deviation < `gap_std` (0.03). *Loose* base pixel: `lum < d_ref + loose_delta` (0.15) and standard deviation < `loose_std` (0.08), or outside the film mask. The following steps work inside the bounding box of the film mask; its longer side is the long axis of the strip.
7. **Trimming the edges.** For every column (and row) the share of loose base pixels is computed; from both ends, columns/rows are removed while the share is > 60 % (rebate, gap fringe, holder edge). If less than 10 % of the axis would remain, nothing is trimmed. *Soft film edge:* if the edge between film and holder is not pixel-sharp (blur, a film lying askew or deskewed), the outermost lines of the film are a mix of both and no loose base; the rebate behind them would then not be removed, and the frame with its rebate may fit a wider format. So the trimming is done a second time, in which a band is removed also when it only begins within 1 % of the long edge behind the end (together with the lines before it). The count starts at the first line that does not lie mostly outside the film (> 50 % outside the film mask): if the film is not exactly parallel to the image, the box around it has a few such lines at each end, and they are no rebate. Because such a band does not touch the end, it must be clear along nearly its whole length (> 90 % loose base, like a gap); a band that is only mostly base-like may as well be a dark part of the motif and stays. This result counts only if it leads to another format in step 9 than the first one; if both lead to the same format, the first one stays.
8. **Splitting at gaps** (long axis only). Within the trimmed range, runs of columns with > 90 % strict base pixels that are at least max(2, long side of the box / 100) wide are gaps between frames. The widest segment between them is the frame. Deep shadows in the scene practically never meet the strict criteria.
8a. **Narrow bars and edges** (both axes). Whether a base pixel is "quiet" is measured in a square window (step 6); of a bar only those columns survive that lie half a window from either picture, and step 8 asks for a minimum width. A bar below about 2 % of the long edge is therefore no gap: the frame reaches over it into the neighbouring picture and snaps to the next wider format. The rebate behind a soft film edge is lost the same way. Such a bar is a feature of its own: a valley in the density, picture (or holder) on either side, the film base at its bottom. Per line across the film a pixel belongs to a bar if it lies in a valley at most 4 % (`BAR_SPAN`) of the longer side of the film box wide and deeper than `gap_delta` (morphological black top-hat along the film) whose bottom lies at most 0.30 (`BAR_FLOOR`) above the base (blur fills a thin bar that far), or if it is base-like (density < `d_ref + loose_delta`). A column is a bar if > 90 % of its pixels belong to one and > 30 % (`BAR_SHARE`) show the valley (otherwise it is a dark part of the motif). The gaps of step 8 count as well, here also searched along the shorter side (6×4.5 with a sliver of the neighbouring picture is longer across the film than the piece of film in the scan). *Bar near an end* (within 4 % of the longer side, at least 2 columns wide, `BAR_MIN`): if no picture lies before it, it is clear film, and the frame ends before it (fringe of a gap, rebate beside the holder edge). That holds if it begins at the end itself or at most max(2, long side / 100) lines before it (behind a soft film edge lie a few lines of film and holder mixed), or if fewer than 90 % of the lines between the end and the bar are film from end to end; a line is, if > 95 % (`BAR_SOLID`) of its pixels lie below the holder limit `holder_delta`. Otherwise the film edge, the clips of a holder or the rim of its window lie there. If picture lies between the end and the bar, it is the bar before a sliver of the neighbouring picture or a clear line in the picture (a horizon, the edge of a house). Cutting there is the first reading. If the frame that comes of it fits a format (deviation below `aspect_tol`) but not exactly (deviation from 1 %, `BAR_EXACT`), the reading with the end left in place is tried as well: it wins if it gives a frame too and that frame deviates from its format by at most half as much (`BAR_FIT`); the line then counts as picture („line across the frame taken for picture“). A bar lies where the format ends, a line in the picture hardly ever does. If the cut frame fits no format, it stays as it is: the detection is uncertain then anyway, and no line makes it confident. *Bar further inside:* it is the bar between two pictures or a thin clear line in one picture; locally both look alike, so both readings are judged against each other. The whole segment can only be a picture if clear film lies beyond both ends (at least max(2, long side / 100) of the 3 times as many lines behind it are > 60 % base-like film); an end at the holder window or the image border may cut the picture anywhere. Its deviation is that from the nearest format as in step 9. The widest part between the bars is a picture with the film running across the bar: its deviation is measured against length/height 1.00 (6×6), 1.24 (6×7), 1/1.35 (6×4.5) and 1.50 (6×9, 35 mm). The reading wins whose deviation is below `aspect_tol` and at most half (`BAR_FIT`) that of the other: the part ("narrow bar to the neighbouring frame") or the whole ("line across the frame taken for picture"). If neither is that much better, the picture alone leaves the question open, and the detection is uncertain. *Faint bar:* if inside the frame (more than 4 % from both ends) a column lies to > 90 % in a valley at least 2 × `gap_delta` (`BAR_FAINT_DEPTH`) deep, however high its bottom, it may be a bar filled by blur or a straight dark line in the motif: uncertain. Limit: a bar narrower than the blur (0.5 % of the picture length at 3 pixels of blur) no longer shows at all. If only the deskewed pass finds a bar, its result holds even when it is uncertain (step 5).
9. **Format snapping.** The ratio long/short side is compared with 1:1 (1.00), 6×7 (1.24), 6×4.5 (1.35) and 3:2 (1.50); the format with the smallest relative deviation wins if that deviation is < `aspect_tol` (8 %). The side that is too long is shortened to the exact ratio. Otherwise the format stays "free".
10. **Which end is shortened** (only after snapping; first along the columns, then along the rows). Edge score of a column = median over the frame's rows of the absolute density difference to the next column. An end is *anchored* (a sharp frame border) if the highest edge score within ±6 % of the axis length around it reaches 2.5 × (`EDGE_FACTOR`) the median edge score inside the segment. Both ends anchored: the edge is the position of the highest edge score in the window; whatever lies between the segment end and the edge is an outer band (fog, rebate). The excess is removed half from each end, unless an outer band would remain: then the split is shifted just far enough to remove it. If both outer bands together are wider than the excess, the crop is centred between the two edges (at most the whole excess at one end); if the frame is shorter than the format, the crop may then extend a few rows past one edge. Known failure mode: the steepest step within the ±6 % window may be a straight motif edge instead of the frame border; the damage is bounded by the excess. One end anchored: the whole excess is removed at the other end. No end anchored: of all possible splits, the one is taken whose removed bands have the lowest summed median density (close to film base: fog, rebate, gap fringe); ties go to the symmetric split.
11. **Confidence and fallback.** The detection is *confident* if the format snapped, at least one edge was trimmed or one gap was found, and the frame covers 25–98 % of the film mask, and if no bar inside the frame is left open (step 8a). Otherwise the bounding box of the film mask is used as the frame (`crop=uncertain` in the description).
11a. **Edge profiles.** For the frame found, two profiles are kept over the bounding rectangle of the film mask, per column and per row of the preview: the median of the density step to the next column or row (clearly different from 0 only where a straight edge runs across most of the film; positive where unexposed film turns into picture, i.e. at the beginning of a frame, negative at its end) and whether the column or row is unexposed film (along the film the gaps of step 8, across it the border rows of step 7). The roll context needs them to place a frame of known size (step 3.6).
12. **Crop** (region 2). The frame is found to about a pixel of the preview, and a film edge or a bar that is not pixel-sharp leaves a few lines of clear film inside it: a dark rim in the picture. The crop therefore moves inwards at each of the four ends as far as clear film reaches there (*safety margin*), by at most `crop_inset` (1 %) of the side in question. It is measured on the confident frame on the deskewed preview: a row (or column) of the frame is clear film if more than 60 % of its pixels lie less than `loose_delta` above the film base (mean of `d_min`); the rim ends behind the innermost such row within the reach of `crop_inset`, and two more rows are cut for the blur of its edge (`RIM_LINES`). If the clear rows go on further than twice that reach (`RIM_SHADOW`), they are no rim but a deep shadow along the border of the picture, and nothing is cut for them; a shadow that ends before looks like a rim and is cut. *Proportions:* the direction that loses less is then cut further until width and height lose the same share, first at the end that loses less; the crop thus keeps the proportions of the frame (3:2 stays 3:2), and no end loses more than the largest of the four. An uncertain frame and a frame the roll gives without a new measurement lose `crop_inset` at every end. An extremely narrow frame is pulled in only as far as every side leaves a pixel. On the real scans the rule was measured on (60 confident frames) a picture loses a median of 0.47 % of the side at its most heavily cut end, and 6 reach the limit of 1 %.
13. **Inner window** (region 3). The frame, made smaller at each end by the full safety margin `crop_inset`, without `measure_inset` (10 %) of its height and width on each side. The measurements are thus always taken at the same place of the frame, however much margin the crop of a picture loses in the end; that also holds for the black point in pass 2 and for the measurement whether the picture shows colour (step 16).
14. **Film base `d_min`** (region 1). Per channel the `dmin_percentile` (0.2 %) percentile of the density over the whole deskewed film mask (frames, gaps, rebate; no holder). Signature = (d_min_R − d_min_G, d_min_B − d_min_G): the hue of the film base, used for roll grouping.
15. **White point `d_white`** (region 3). Per channel the `white_percentile` (99.5 %) percentile of the density in the inner window. *Bright picture borders:* skies and bright foregrounds often lie in the outer ring of a picture and, measured in the inner window only, would lie above the white point and clip. With a confident crop the same percentile is therefore also measured on nearly the whole crop (3 % left out on every side, pixels of the film mask only); it may raise the white point per channel by at most `edge_white` (0.10) and never lowers it. More than that is more likely a holder fringe or a dense rim than picture; such a rim then darkens the picture by no more than that amount. `edge_white = 0` switches this off.
16. **Does the picture show colour? A slide?** (region 2). Whether a picture is developed as colour or as BW is decided by the input folder alone (`negative_dir`: colour, `negative_bw_dir`: BW); the measurement here only serves a hint on the contact sheet. The density of the crop is normalised as in pass 2, step 3 (with this frame's own `d_min` and `d_white`) and averaged over blocks; per block the mean absolute deviation of the three channels from their mean, and of these the 99.9th percentile (so even a small share of clearly coloured details counts). *No colour:* over blocks of 4 × 4 preview pixels this value stays below `bw_threshold` (0.03); such a picture in the input for colour negatives carries the hint „sieht schwarzweiß aus“ (looks black and white). *Clear colour:* the value reaches `bw_threshold` over blocks of 4 × 4 pixels and 2 × `bw_threshold` over blocks of 16 × 16 preview pixels; such a picture in the input for BW negatives carries the hint „sieht farbig aus“ (looks coloured). In between nothing is said: the noise of dense BW negatives at the sensor's limit differs from channel to channel and reads as colour in small blocks (only in large blocks does it average out), and a colour picture of a nearly colourless subject lies there as well. In every case the picture is developed as the folder says. *A slide?* (only in the input for colour negatives) Whether a scan shows a negative or a slide (a positive) cannot be proven from a single picture, and the colour of the film base alone does not decide it: the lamp of the scan shifts it by as much as the orange mask does (cold light takes the mask from a colour negative, warm light gives one to a slide). What does not depend on the lamp is the density range. A slide is made to be looked at: about three times the gradation of a negative, the same in all three layers, from clear highlights to a black of density 3 and more. A colour negative is flat, and flattest in red as a camera sees it. So the *density range in red* is measured: the `white_percentile` percentile of the red density in the inner window (region 3) minus the film base `d_min` in red (step 14). Only pixels inside the outline of the film count (convex hull of the film mask of step 4): the dark parts of a slide lie in it, the holder next to a film that the crop did not separate does not. For 28 real colour negatives from six cameras this range lay between 0.5 and 1.3. Three outcomes: (a) range ≥ `slide_range` (1.7): *slide*. The file is not developed and ends up in `_Fehler/` with that reason (step 4.18; the reason ends with „Schwarzweiß-Negative gehören in den Ordner für Schwarzweißfilm: Dort gibt es diese Prüfung nicht.“: black-and-white negatives belong into the folder for black-and-white film, where this check does not exist); with `slide_reject = false` it is developed instead and marked as under (b). (b) range ≥ `slide_range` − 0.3 (`SLIDE_DOUBT`) and no orange mask – the film base, taken against what the camera sees as neutral (D65 through the camera matrix), is denser in blue than in red by less than `slide_mask` (0.25): *in doubt*. The picture is developed as a negative, carries „Dia?“ on the contact sheet and is named in the hint of the run (step 3.7). A very contrasty negative can lie in this range as well; a mask speaks for the negative, its absence proves nothing. (c) Otherwise: a negative. In the input for BW negatives the check does not exist, and a picture in the input for colour negatives that shows no colour anywhere (above: no colour) never counts as a slide (the gradation of BW negatives depends too much on development); without a usable camera matrix nothing is in doubt. Not recognised and developed as negatives are slides with little contrast (fog, flat light), slides of one colour only or of no colour (they count as pictures without colour: snow, a red evening sky, BW slides), night shots with a few lights and slides whose picture is almost black below a bright sky. Wrongly taken for a slide can be colour negatives with a steep gradation and no mask (cross-processed slide film, colour negative films without a mask) and negatives next to which bare light is measured as the film base; `slide_reject = false` is there for these. `slide_range = 0` switches the check off.
17. **Look statistics** (region 3). The crop of the preview is developed exactly as in pass 2, steps 3, 4 and 7–10 (this frame's own `d_min`, `d_white`, gamma by the film of the input folder, black point on the inner window, camera → sRGB or weighted grey value for BW, sRGB curve). The film base is always the frame's own value from pass 1, even if the roll context changes it later (high-key fallback); the group median damps this difference. On the inner window, every 4th pixel in both directions: **spread** = 95th minus 5th percentile of the luminance (Rec. 709 weights 0.2126, 0.7152, 0.0722), **chroma** = mean of (largest − smallest channel) per pixel (0 for BW). All values are clipped to 0–1 beforehand.
18. **Samples for the crossover and the look** (region 3). The density of the inner window is thinned in raster order to every s-th pixel, s = ⌈pixel count / 87,381⌉ (at most 1 MiB per frame), together with the density of the look grid from step 17 (inner window, every 4th pixel). Both are kept until the roll context (steps 3.3 and 3.4) and dropped afterwards. Until then the run needs about 1.3–2.3 MiB extra per file in the folder (100 files ≈ 130–230 MiB).

### 3. Roll context

Applies to the files of one batch that passed pass 1, in name order. Each input folder has its own batches: only frames of the same input folder are compared, so colour negatives never with BW negatives.

1. **Grouping by film base.** Two frames are neighbours if their signatures (step 2.14) are closer than `hue_tol` (0.06, Euclidean distance). Groups are formed by chaining (single linkage): if A–B and B–C are neighbours, A, B and C form one group. Frames of the same film under the same light end up in one group.
2. **High-key fallback** (groups with ≥ 2 frames). The `d_min` values are compared on a common scale: a scan exposed longer measures every density lower by the logarithm of the factor; if the scan exposure (step 2.1) is known for all frames of the group, it is therefore added to `d_min` (and subtracted again when the baseline is taken over). If one frame lacks it, the measured values are compared. Baseline = 25 % quantile per channel of these values of the group. A frame uses the baseline instead of its own `d_min` only if all of these hold: in every channel its `d_min` lies more than `highkey_delta` (0.10) above the baseline; the lift is even (largest ≤ `uniform_ratio` (2.0) × smallest); its signature is closer than `hue_tol` to the median signature of the group. It is never corrected downwards. Reason: in a very bright frame (snow, sky) even the clearest pixels are not film base; the roll knows the real base. The description then says `fallback=yes`.
3. **Look parameters.** They are based on the look statistics of the preview corrected for the crossover (step 3.4, determined first): with k ≠ 1 they are measured again with k on the look grid (step 2.18), otherwise those of step 2.17 apply. No exposure correction; every picture gets the base contrast `contrast` and the base saturation `saturation`, plus a top-up per group from the median spread and median chroma of its frames (frames with high-key fallback are left out as long as the group has others); single frames use their own values. Formulas: [Correction in detail](#5-correction-in-detail).
4. **Colour crossover (layer steepness).** The three dye layers of a colour negative have slightly different gradation curves: film base and white point are neutral after the channel normalisation, the mid-tones are not (typically: the whole image a little too warm). *Per colour frame:* on the sample (step 2.18), x_c = (D_c − d_min_used_c) / max(d_white_c − d_min_used_c, 0.05), i.e. measured with the film base actually used (also after the high-key fallback) and the white point actually used (step 3.5). Mid-grey are the pixels with |x_G − 0.5| < 0.05; if there are fewer than 200 (scaled to the whole inner window), nothing is measured (k_frame = 1). Otherwise mid_c is the median of x_c of these pixels and k_frame_c = ln(mid_G) / ln(mid_c) for R and B (both mids clipped to 0.05–0.95); G keeps 1. The reference is the measured green median and not 0.5: where in the band the tones of a motif pile up says nothing about the layers, and a neutral frame gives exactly k = 1 this way. *Per roll group:* a roll value is valid only with ≥ 3 measured colour frames of which, for R and for B, ≥ 80 % lie on the same side of their green median as the group median does of its own; then k_roll from the group medians of the mids (same formula), else k_roll = 1. *Result:* k_c = clip(k_roll_c, 1 ± `crossover_roll_limit` (0.30)) · clip(sqrt(k_frame_c / k_roll_c), 1 ± `crossover_limit` (0.10)). Without the limits this is sqrt(k_frame_c · k_roll_c); the two parts are limited separately: the value of the roll widely (it rests on many frames), the deviation of the single frame narrowly (it may be motif colour: snow, warm evening light). A frame without a valid roll value (k_roll = 1) gets half the correction (in the logarithm), at most ± `crossover_limit`. BW frames: k = 1. `crossover_limit = 0` switches the correction off.

5. **Colour of the white point.** The white point of a frame is the density of its brightest part, per channel. Its level (mean of the three channels above the film base) belongs to the frame, but the ratio of the channels belongs to the film – unless the brightest part is coloured (blue sky, a lamp): then the frame's own ratio would turn exactly that colour into white. In a group with ≥ 3 colour frames, per frame: ratio r_c = d_hi_c / mean(d_hi) with d_hi = max(d_white − d_min_used, 0.05); roll value = median of r_c over the colour frames of the group (normalised to mean 1); used is roll value · clip(sqrt(r_frame / r_roll), 1 ± `white_limit` (0.10)), normalised to mean 1 again, times the frame's own level. BW frames, smaller groups and `white_limit = 0` keep the frame's own white point.
6. **Frame size and format of the roll.** All frames of a roll have the same size and format, unless the roll is mixed (a camera with a format mask, two cameras with the same film). A dark picture border (night sky, a black wall) looks like unexposed film, so a single frame is cut there, snaps to a smaller format or finds no frame at all; a gap that is not detected takes a strip of the neighbouring frame into the picture, which then snaps to a wider format. *Frame size of a format:* if a group has ≥ 3 confident frames of the same format and orientation (landscape/portrait) whose sizes lie within 3 % of their median, that median is the frame size of this format. *Format of the roll:* if at least 75 % of the group's confident frames have a format with a frame size, it is the format of the roll. Without such a majority (a mixed roll, a tie, a roll of two or three frames) the roll has none, and no frame is made like another format or rated uncertain because of it. Per frame: (a) a confident frame whose format has a frame size is compared to that size only (so the second format of a mixed roll stays untouched as soon as three frames show it). If it is smaller by more than 3 % in one direction and larger in none, it was cut and gets the frame size; the frame must contain the detected one completely. Otherwise it stays as it is; if it differs by more than 6 % in one direction, it carries the note „Bildgröße anders als die Rolle“ on the contact sheet (same format, other size: not a format error). (b) A confident frame with a format without a frame size is an outlier in a roll with a format. If it is smaller by more than 3 % in one direction and larger in none, it gets the roll's frame as in (a); that only adds picture. Otherwise the roll's frame would cut picture away and therefore has to show itself in the picture: a frame with the proportions of the roll is searched whose long side differs from the frame size by at most 3 % (every length in whole preview pixels) and whose four ends each lie on a strong edge (≥ 25 × typical edge value, ± 2 preview pixels) or right at unexposed film (rebate or gap, ± 2 preview pixels); among several the one with the strongest edges exactly at its ends wins, then the one with the strongest edges nearby, then the one nearest to the frame size. If it is found, it replaces the crop (note „Beschnitt aus der Rolle: 1:1 statt 6x7“). If it is not found, the frame's own crop stays but counts as uncertain (`crop=uncertain`, note „Beschnitt unsicher: 6x7 erkannt, Rolle hat 1:1“): whether the frame has another format or was detected wrongly cannot be told apart then. (c) An uncertain frame (whole film strip) gets the roll's frame if that lies on a clear edge at both ends in both directions inside it (≥ 2.5 × typical edge value). It is placed per axis with the edge profiles (step 2.11a): where a rising edge at the beginning and a falling edge at the end are strongest (± 2 preview pixels), without unexposed lines in the middle (that would be the gap to the neighbouring frame); the frame contains the detected one if that is shorter, and lies inside it if it is longer. A frame that cannot be placed in (a) or (c) stays as it is. The reason of the crop says `frame size of the roll (<format>) used instead of the frame's own (<format>)`, `format of the roll (<format>) found in the picture and used instead of the frame's own (<format>)` or `format (<format>) is not the roll's (<format>) and the roll's frame was not found in the picture: crop uncertain`. The roll is what one run develops together: frames that arrive later alone or in a small number have no majority and are not compared to the roll. This step is determined first: every frame that gets another frame this way goes through pass 1 once more with that frame (the film base stays the same), so that white point, crossover and look statistics come from the final crop and its inner window; only then do steps 1–5 follow. A crop from the file (step 2.2a) is a choice of the picture and no measurement: it counts neither for the frame size nor for the format of the roll, and the roll never changes it. Film base, white point and crossover of the picture take part in the roll context as for any other.
7. **Hints about the whole run.** *Scan exposure:* the film base is the brightest part of a negative. If its brightest channel lies, in the median of a group, below one eighth of the sensor range (10^−min(d_min) < 0.125), the run reports „Die Scans sind dunkel belichtet (der Filmrand nutzt weniger als ein Achtel des Sensorbereichs): länger belichten verringert das Bildrauschen.“ (the scans are exposed dark: a longer exposure lowers the noise); if it reaches 0.98, „Die Scans sind zu hell belichtet (der Filmrand ist übersteuert): kürzer belichten, sonst stimmen die Farben nicht.“ (the scans are exposed too bright: expose shorter, otherwise the colours are wrong). *Camera not square:* if the median of the edge differences (step 2.5) over at least 3 frames of the run differs from 0 by more than 0.4°, „Gegenüberliegende Bildkanten sind nicht parallel (um etwa X°): Die Kamera steht nicht genau senkrecht über dem Film.“ (opposite frame edges are not parallel: the camera does not stand exactly square above the film). *Flat field does not fit:* if the reference has other proportions than scans of the run, „Die Flat-Field-Referenz hat ein anderes Seitenverhältnis als N der Scans (andere Kamera oder Kamera gedreht): Diese Bilder wurden ohne sie entwickelt.“ (the reference has other proportions than N of the scans, another camera or the camera turned: these pictures were developed without it). *Crop uncertain:* if pictures were written with a crop that does not count as confident (step 2.11 or 3.6), „Bei N Bildern ist der Beschnitt unsicher: bitte prüfen (im Kontaktabzug orange markiert).“ (the crop of N pictures is uncertain: please check, marked orange on the contact sheet); in the log such a picture has `CHECK <file>` instead of `OK <file>`. *A slide?* If a picture was developed that the slide check (step 2.16) holds in doubt or – with `slide_reject = false` – takes for a slide, „<Dateinamen> sieht nach einem Dia aus (großer Dichteumfang) und wurde trotzdem als Negativ entwickelt: bitte prüfen. Dias werden nicht unterstützt.“ (the named files look like a slide, large density range, and were developed as negatives all the same: please check; slides are not supported; for several pictures „sehen … wurden“; at most 3 names are given, then „und N weitere“). The hints appear in the log (WARNING), in the console and, for „Negative entwickeln“, as additional lines in the result window; they change nothing in the pictures.

### 4. Pass 2: development and output of every file

At full resolution, in parallel; the steps of one file run in this order.

1. **Loading.** As in pass 1, step 1 (flat field included), but at full resolution and with balanced channels: for the demosaicing every channel is raised to the level of the strongest one (factor = transmission of the film base `d_min_used` in the strongest channel divided by that in the channel, at most 16) and scaled back afterwards. The values stay the same; but next to strong channels the demosaicing reconstructs a weak one with errors as large as its signal, which show as single wrong pixels after the inversion. Values up to the film base are untouched; brighter ones (bare light beside the film) may be limited in the raised channels.
2. **Density and deskew.** D = −log10(max(T, 1/65535)) per channel. The density image is rotated by the angle from pass 1 around the centre (for a crop from the file around the centre of that crop, step 2.2a) (Lanczos over 8 × 8 pixels, edges continued): grain and fine detail stay as sharp as in frames that need no rotation. The densities are rotated and not the positive, because dust and the holder are only a few density units from the picture there, but thousands of times brighter in the unclipped positive; every result is also limited to the range of the 3 × 3 source pixels around its place, so the sharp filter puts no fringes or patterns around such spots.
3. **Neutralisation and channel normalisation.** `d_min_used` = film base from the roll context, `d_white` = white point from the roll context (step 3.5), else the one from pass 1. Per channel d_hi = max(d_white − d_min_used, 0.05), D_target = mean of the three d_hi, D_norm = max(D − d_min_used, 0) · D_target / d_hi. Subtracting the film base removes the orange mask; the scaling gives all three channels the same density range, so film base and white point become neutral.
4. **Crossover and linear light.** x = D_norm / D_target per channel, x' = x^k_c with k from step 3.4 (film base 0 and white point 1 stay fixed, only the mid-tones move), then Y = 10^((x' · D_target − D_target) / γ) with γ = `gamma_color` (0.6) or `gamma_bw` (0.65) depending on the input folder (colour or BW). The white point becomes 1.0, the film base the darkest value. The correction is part of the inversion, not of the look: DNG, TIFF and JPEG all contain it.
5. **Frame.** The frame is the one from the roll context (step 3.6), else the one from pass 1.
6. **Orientation.** First mirror horizontally (`mirror`), then rotate clockwise by `rotate`; the crop rectangle follows.
7. **Black point** (region 3). b = 0.5th percentile of the luminance (mean of the channels, every 4th pixel) in the inner window of the oriented crop. If 0 < b < 0.99: Y = (Y − b) / (1 − b), the same offset for all channels. The values are not limited here: what lies above the white point stays above 1, what lies below the black point below 0 (for the DNG).
8. **BW.** For BW frames the three channels are combined into one, weighted by the transmission of the film base per channel: weight_c = 10^−d_min_used_c, normalised to sum 1. The three channels of a silver image show the same picture, but a channel that gets less light through film base, lamp and sensor is noisier.
9. **Colour space** (crop only, for TIFF and JPEG). Colour: the values are limited to 0–1, then camera RGB → linear sRGB with the camera matrix (dcraw method: (XYZ → camera) · (sRGB → XYZ, D65), rows normalised so that neutral stays neutral, inverted; unusable matrix → identity matrix and a warning). Negative values become 0. BW: the grey value of step 8 (weighted sum of the unlimited channels) goes on without matrix; it is limited only in step 10.
10. **sRGB curve** (crop only). Values limited to 0–1, then the standard sRGB transfer function (IEC 61966-2-1). The result is the sRGB picture before the correction.
11. **Description.** One line, e.g. `rffilmlab 26.12.0 | color | dmin=0.415,0.437,0.908 | fallback=no | crop=1:1 | crossover: R x1.102 B x0.874 (frame+roll) | crop: …` (colour/BW, film base used, roll fallback, snapped format or `uncertain`; crossover with k for R and B and its source `frame+roll`, `frame only`, `roll only` or `none` (no correction), left out with `crossover_limit = 0`; at the end `| crop: …` with the reason for the crop). The log line from `-v` reads `<file>: crop <W>×<H>, crossover R x… B x… (…) — <reason>`. It is written into all three files (`ImageDescription`) and into the log.
12. **DNG** (if `dng = true`). The *whole* deskewed and oriented picture after steps 3–8 (linear, camera RGB, black point 0, white point 1; BW as three identical channels) with the correction (section 5), not cut. **Correction in the DNG:** per pixel the value is converted to linear sRGB with the camera matrix of step 9 (BW: the grey value, without matrix), the part within 0–1 is encoded with the sRGB curve, corrected exactly like the TIFF and linearised again, the part outside 0–1 is added back unchanged (slope 1), and the result is brought back to camera RGB with the inverse matrix. Converted to sRGB with ColorMatrix1 and encoded, the DNG gives the TIFF's values within 0–1: exactly for BW (up to float16 rounding), likewise for colour, except for pixels in which a camera channel lies outside 0–1 – the TIFF limits the camera values before the colour matrix, the DNG keeps them. On real frames the mean difference within 0–1 is below 0.0001 on the 0–1 scale. Outside 0–1 the curve continues with slope 1, not limited: highlights above the white point and shadows below the black point stay unchanged and available for later editing. At the ends 0 and 1 the curve is continuous, its slope there is 1 − contrast. **Formats:** `dng_finder_preview = false` (default): float16, not limited, Deflate with floating-point predictor, tiles 256 × 256 (only NaN/infinity are replaced and values limited to the float16 range ±65504; editors may set values below 0 to 0 when opening). `true`: uint16 uncompressed, limited to 0–1 (0–65535, BlackLevel 0, WhiteLevel 65535), so that Finder and Quick Look display it. The first image of the file is an 8-bit sRGB preview of the corrected, cropped picture (the same picture as the TIFF, long edge ≤ 1024 px), the main image follows as a SubIFD. Tags: DNGVersion 1.4.0.0, UniqueCameraModel (make and model via exiftool, otherwise `real-fast-filmlab`), ColorMatrix1 = camera matrix, scaled row by row so that D65 white gives the camera values (1, 1, 1) (the developed data are neutral at equal camera values; a program following the DNG rules derives D65 as the white point from this and gets the colours of the TIFF), CalibrationIlluminant1 = D65, AsShotNeutral = (1, 1, 1), BaselineExposure = 0, Orientation = 1, plus an embedded profile for data that are already developed: ProfileName `rffilmlab linear`, ProfileToneCurve linear (0,0 – 1,1), DefaultBlackRender = none, BaselineExposureOffset = 0, ProfileEmbedPolicy without restrictions. The crop travels as embedded Camera Raw XMP (`crs:ProcessVersion 11.0`, `HasCrop`, `CropTop/Left/Bottom/Right` relative 0–1, `CropAngle 0`, `AlreadyApplied False`): in Lightroom or Camera Raw it can be reset or widened up to the full scan.
13. **TIFF.** The cropped sRGB picture with the correction (section 5). 16 bit, Deflate with predictor (TIFF 6.0 does not list Deflate, so `exiftool -validate` reports „Invalid value for IFD0 tag 0x0103 Compression“ for the TIFF; this is known and stays: every common program reads Deflate, and LZW, which is part of TIFF 6.0, makes 16-bit pictures larger than uncompressed); colour as RGB with embedded sRGB profile, BW as one grey channel with an embedded grey profile (sRGB curve, D50): without a profile, colour-managed programs assume their own grey space and show BW pictures darker or lighter than the colour files.
14. **JPEG.** The same corrected picture as the TIFF, only compressed (no second computation). 8 bit, quality `jpeg_quality` (95); colour with sRGB profile and colour at full resolution (4:4:4; the usual halving of the colour channels smears colour grain and fine coloured detail), BW as greyscale with the grey profile. With `jpeg_sharpen = true` only the JPEG is sharpened slightly beforehand: y = x + 0.5 · (x − Gaussian blur(x, sigma 1 pixel)), limited to 0–1.
15. **EXIF.** If exiftool is available, the metadata of the RAW is copied into every output: the EXIF tags from IFD0, ExifIFD and GPS to the place the standard gives them (`-EXIF:all<IFD0:all` etc.; many RAW formats keep e.g. the date of the picture in IFD0), everything else (XMP, IPTC) to its own place (`-all:all --EXIF:all`). Not copied are IFD1 (it describes the camera's thumbnail, which is not taken over), InteropIFD and the IFDs of the raw data, as well as MakerNotes, Orientation, ImageDescription, Software, ImageWidth/ImageHeight, ExifImageWidth/ExifImageHeight, ColorSpace, WhitePoint, PrimaryChromaticities, Gamma and PrintIM (they describe the RAW or the camera's JPEG, not the cropped picture), tags whose value is undefined (FNumber 0/0 for a lens without contacts), a GPS block without a position, Camera Raw settings (`XMP-crs`) and the DNG-specific colour, rendering and raw-data tags (`DNG_TAGS` in `fileio/exiftool.py`), so that a DNG used as input never writes its camera matrix, profile, calibration, black/white levels or crop into our DNG: DNGVersion, DNGBackwardVersion, DNGPrivateData, DNGAdobeData, UniqueCameraModel, LocalizedCameraModel, ColorMatrix1, ColorMatrix2, ColorMatrix3, CameraCalibration1, CameraCalibration2, CameraCalibration3, CameraCalibrationSig, ReductionMatrix1, ReductionMatrix2, ReductionMatrix3, ForwardMatrix1, ForwardMatrix2, ForwardMatrix3, CalibrationIlluminant1, CalibrationIlluminant2, CalibrationIlluminant3, IlluminantData1, IlluminantData2, IlluminantData3, AnalogBalance, AsShotNeutral, AsShotWhiteXY, AsShotICCProfile, AsShotPreProfileMatrix, AsShotProfileName, BaselineExposure, BaselineExposureOffset, BaselineNoise, BaselineSharpness, LinearResponseLimit, DefaultBlackRender, NoiseProfile, ProfileName, ProfileCopyright, ProfileEmbedPolicy, ProfileCalibrationSig, ProfileDynamicRange, ProfileGroupName, ProfileType, ProfileGainTableMap, ProfileGainTableMap2, ProfileHueSatMapDims, ProfileHueSatMapData1, ProfileHueSatMapData2, ProfileHueSatMapData3, ProfileHueSatMapEncoding, ProfileLookTableDims, ProfileLookTableData, ProfileLookTableEncoding, ProfileToneCurve, RawToPreviewGain, MakerNoteSafety, OpcodeList1, OpcodeList2, OpcodeList3, ActiveArea, MaskedAreas, BlackLevel, BlackLevelRepeatDim, BlackLevelDeltaH, BlackLevelDeltaV, WhiteLevel, LinearizationTable, ShadowScale, BayerGreenSplit, AntiAliasStrength, ChromaBlurRadius, BestQualityScale, DefaultScale, DefaultCropOrigin, DefaultCropSize, DefaultUserCrop, ColumnInterleaveFactor, RowInterleaveFactor, RawImageDigest, NewRawImageDigest, OriginalRawFileData, OriginalRawFileDigest, RawImageSegmentation, ColorimetricReference, CacheVersion, EnhanceParams, DepthFormat, DepthNear, DepthFar, DepthUnits, DepthMeasureType, SemanticName, SemanticInstanceID, JXLDistance, JXLEffort, JXLDecodeSpeed; thumbnails and previews of the RAW are not copied (a file manager would otherwise show the negative): JPEG and TIFF carry no embedded thumbnail, the DNG its own preview of the developed picture; Orientation is set to 1, and ColorSpace to sRGB for TIFF and JPEG. The JPEG gets the tags its standard requires: ExifImageWidth/ExifImageHeight with the size of the picture itself and YCbCrPositioning (centred). The TIFF gets FlashpixVersion and no ComponentsConfiguration (that belongs into a JPEG only). `exiftool -validate -warning -a` reports nothing for JPEG, TIFF and DNG; the one exception is a TIFF with a GPS position, of which exiftool demands GPSProcessingMethod, optional in EXIF (it is not made up). The camera name in the DNG is "maker model"; if the model names the maker already (Canon / Canon EOS R5), it appears only once. A failure here only gives a warning.
16. **Writing.** Every file is first written as `.<name>.tmp.<pid>.<random><extension>` next to the target flushed to the disk (fsync) and then gets its name in one step; a half-written file never has the final name. The name is given exclusively (hard link, otherwise an empty placeholder file that is replaced): a file that has appeared under this name in the meantime is never replaced. In that case all three outputs of this picture get the next free name (up to 5 attempts).
17. **Archive.** The original is moved to `Archiv/` (`<name>_2.<ext>` etc. if the name is taken). The name is given exclusively, also when two runs use the same archive at once: on the same drive the file gets a second name there (hard link) and loses the old one; without hard links (exFAT, some network drives) the name is reserved with an empty file, which the renamed original replaces. To another drive the file is first copied as `.<name>.<ext>.tmp.<pid>.<random>` into `Archiv/`, flushed to the disk (fsync) and compared with the original byte for byte (a checksum over the whole content; the original stays open during the copy for that). Only a copy that equals the original gets a free name, exclusively. Under that name it is compared a second time, and only then is the original deleted at its old place; if it is missing, has been replaced or cannot be checked, the original stays in the input folder. If the original loses its name to another file while it is still being copied, it is saved from the file still held open under a free, visible RAW name in `Archiv/`. This saved copy is never deleted; if writing it breaks off, an incomplete file stays there. The message then says that the file could not be saved completely and that nothing there should be deleted before the original has been fetched again. So a half-copied or corrupted working copy never gets the final name: it is discarded, the original stays in the input folder, and the file counts as failed („Die Kopie stimmt nicht mit dem Original überein oder ließ sich nicht prüfen. Das Original bleibt im Eingangsordner.“ – the copy does not match the original or could not be checked; the original stays in the input folder). For all three ways: the original loses its old name only while that name still stands for exactly the file that was secured. If another file has the name by then (for example a new scan of the same name, also with the same size and modification time) or the file was changed, it stays untouched in the input folder, the original secured before stays in `Archiv/`, and the file counts as failed („Die Datei wurde während des Verschiebens verändert oder durch eine andere ersetzt. …“ – the file was changed or replaced by another one while it was moved); the outputs already written are removed as in step 18, and the next run develops what is in the input folder then. If deleting at the old place fails, the new name is given back – but only while the original still has its old name. If the program is interrupted right after the deletion or the rename, the file therefore stays in `Archiv/`. A reservation that somebody else has replaced by a file of their own in the meantime is neither overwritten nor deleted; the original gets the next free name. Only now does the file count as done (log line `OK <name> - <description>`). The sidecar of a RAW (`<name>.xmp`) follows it under the name the RAW got (`<name>_2.xmp` beside `<name>_2.<ext>`), also to `_Fehler/` (step 18). If it cannot be moved, the log says so; the picture is not affected. A DNG has no sidecar.
18. **Errors.** If something in steps 1–17 fails, the outputs of this file already written are deleted again – but only files that provably still are the ones the program wrote. For every output the program notes while writing which file it was (drive, the file system's file number, size, modification time and time of the last status change) and compares that before every deletion; the file name alone is never enough. A file that was replaced or changed in the meantime (also with the same size and the same modification time), a link under the name and a file whose state cannot be read stay; in doubt the file stays. This also applies to outputs exiftool has already written the metadata into (step 15 rewrites the file): if archiving fails after that, they stay in `Fotos/`, and the next run develops the picture under the next free name (`<name>_2`). If a file cannot be deleted, it stays; the error reported remains the original one. If the file itself is at fault (unreadable or damaged RAW, a JPEG that cannot be encoded, any other error in analysis or development), the original moves to the subfolder `_Fehler/` of its input folder (the same way and with the same safeguards as into the archive, step 17: exclusively under a free name, a file put there in the meantime is never replaced) with a text file `<name>.txt`: „<name> konnte nicht verarbeitet werden.“, „Grund: …“ (plain German: unreadable or damaged RAW, RAW of a camera without colour filters, picture looks like a slide, picture already developed by this program, otherwise „Unerwarteter Fehler.“), „Technisch: …“ (exception text) and „Zeitpunkt: …“. For a slide the technical line is German as well and names the measured values: „sieht nach einem Dia aus (Dichteumfang in Rot 2,31, Grenze 1,70, Orangemaske 0,17); Dias werden nicht unterstützt“ (looks like a slide: density range in red, limit, orange mask; slides are not supported); the same line follows the file name in the console and in the log. If the cause lies in the environment – a file system error (no space left, no permission, read-only, read/write error, folder or drive gone) or too little memory (also in LibRaw) –, the original stays unchanged in the input folder; this also applies when the RAW could not be read for one of these reasons. One faulty file never stops the batch; only a full disk or a folder or drive that disappears during the batch (e.g. a disconnected external drive; before each file the batch checks that the input folder, `Fotos/` and `Archiv/` are still there) ends the batch: the remaining files stay untouched in the input folder, finished files stay finished; in a run via „Negative entwickeln“ or `rffilmlab run` the other input folder then waits as well, in the service after a full disk. The message is then „Kein Speicherplatz mehr frei. Verarbeitung angehalten: …“ (no space left, processing stopped) or „Ordner oder Laufwerk nicht mehr erreichbar – ist das Laufwerk angeschlossen? Verarbeitung angehalten: …“ (folder or drive no longer reachable – is the drive connected? processing stopped). A RAW deleted from the input folder during the batch is skipped quietly (only a log line `SKIPPED <name>`; no error, no notice). Any other error that occurs while one of these three folders is missing also counts as an error of the environment; `_Fehler/` is never re-created in a folder that has disappeared. If the program is ended in the middle of a file (update, logout, power loss), its RAW stays in the input folder; the next run deletes the outputs already written for this file and develops it again under the same name (one marker per file in work in the app data folder under `pending/`; it names only the outputs that were really written, each with the proof of the file written, and applies to exactly this RAW: if the RAW has another size or modification time by now, nothing is deleted). Here too only what provably still is the file the program wrote, directly in `Fotos/`, is deleted: if another file has the name of an output by now, it stays, the unchanged other outputs are removed, and all formats of the picture together get the next free name (`<name>_2`). A marker without a complete proof (file names only, a damaged entry) deletes nothing. If the state of an output cannot be read or the deletion is refused, the file stays, the log warns, and the marker stays for the next run, which compares again.

After the batch: log summary, console output `N umgewandelt, M fehlgeschlagen` (converted, failed; both input folders together) (exit code 1 if anything failed) and, for files that stayed in the input folder because of the environment, a line with the reason, e.g. „Kein Speicherplatz mehr frei. Verarbeitung angehalten: 3 Fotos fertig, die übrigen Negative bleiben im Ordner „Negative Farbe“.“ (no space left; processing stopped, 3 pictures done, the other negatives stay in the folder „Negative Farbe“) or „Keine Berechtigung zum Schreiben/Lesen. 1 Negativ bleibt unverändert im Ordner „Negative Farbe“; 11 Fotos fertig.“ (no permission; 1 negative stays unchanged, 11 pictures done). The messages call the input folder of the batch by its name. Notification „N Fotos fertig, M Fehler“, after errors with „– Details in Negative Farbe/_Fehler“ (the input folder with the failure); if files stayed because of the environment, it shows that reason instead, followed by the number of files in `_Fehler`. It appears if `notify = true` and something was processed; watch mode does not show the same reason again as long as no picture gets done.

### 5. Correction in detail

Contained in TIFF and JPEG, identically in both (a picture is corrected once and written twice), and in the DNG (step 4.12: the same correction on the linear data, values outside 0–1 are kept). In the code it is called "look" (`core/look.py`). It never changes the brightness: no brightening or darkening, no exposure correction. It has two parts:

- **Base value** for every picture: `contrast` (0.30) and `saturation` (1.0, that is no addition). The neutral picture is scene-linear and looks flat without a rendering curve; camera JPEGs and raw developers put a contrast curve on top for the same reason. The colour, however, stays as the film gives it: a colourful film in sunlight is saturated without any addition, and a pale picture gets the measured top-up (below). To give every colour picture more colour, set `saturation` higher.
- **Top-up** for flat or pale rolls, from the measurements below.

**Inputs of the top-up.** Two measurements per picture, taken on the neutral sRGB preview of the crop (after crossover, black point, camera matrix and sRGB curve; step 2.17, or step 3.3 with a re-measured k) in the inner window (`measure_inset`), every 4th pixel (`SAMPLE_STEP`), values clipped to 0–1:

- **Spread** = 95 % minus 5 % percentile of the luminance (weights 0.2126, 0.7152, 0.0722).
- **Chroma** = mean of (largest − smallest channel) per pixel; 0 for BW.

**Roll group.** The spread and chroma the top-up is derived from are the median over all pictures of the group (pictures with a high-key fallback do not count as long as the group has others); a single picture uses its own values. All pictures of a group therefore get the same parameters, and a roll looks consistent.

**Formulas and constants** (all in `core/look.py`):

| Step | Formula | Constants |
|------|---------|-----------|
| Contrast | s = min(`MAX_TOTAL_CONTRAST`, `contrast` + strength · clip(`SPREAD_TARGET` − spread, 0, `MAX_CONTRAST`)) | `SPREAD_TARGET` = 0.70, `MAX_CONTRAST` = 0.35, `MAX_TOTAL_CONTRAST` = 0.8 |
| Strength of the top-up | colour 1.0, BW 0.5 | `COLOR_STRENGTH`, `BW_STRENGTH` |
| S-curve | y = (1 − s) · x + s · x² / (x² + (1 − x)²), per channel | – |
| Saturation (colour only) | sat = min(`MAX_TOTAL_SATURATION`, `saturation` · clip(1 + `SAT_GAIN` · (`CHROMA_TARGET` − chroma), 1, `MAX_SATURATION`)) | `CHROMA_TARGET` = 0.10, `SAT_GAIN` = 1.5, `MAX_SATURATION` = 1.15, `MAX_TOTAL_SATURATION` = 1.6 |
| Chroma weighting | c = largest − smallest channel; factor = 1 + (sat − 1) · (1 − clip(c / `CHROMA_FULL`, 0, 1)); y = L + (x − L) · factor | `CHROMA_FULL` = 0.5 |

Finally all values are clipped to 0–1. The S-curve leaves 0, 0.5 and 1 unchanged; its slope is 1 + s in the middle and 1 − s at both ends (never 0: shadows and highlights keep their detail). The saturation acts fully only on pale pixels (small c); vivid ones keep their colour.

**What it never does:** no exposure change, no brightening of dark or darkening of bright shots, no hue change and no dependency on the output format (TIFF, JPEG and DNG get the same correction). The normalisation to the white and black point per frame (steps 4.4 and 4.7) is not part of the correction but of the inversion; it applies to the DNG as well. `contrast = 0` and `saturation = 1` leave only the top-up.

**Effect on example pictures** with the default values (described only by their measurements; numbers from the formulas above):

| Example picture | Spread | Chroma | Contrast s | Saturation |
|-----------------|--------|--------|------------|------------|
| Normal colour negative with full tonal range | 0.75 | 0.15 | 0.30 (base value only) | 1.00 |
| Slightly flat colour negative | 0.60 | 0.08 | 0.40 | 1.03 |
| Flat, pale colour negative | 0.50 | 0.04 | 0.50 | 1.09 |
| Very flat, low-colour negative | 0.30 | 0.02 | 0.65 | 1.12 |
| Flat BW negative (half top-up) | 0.50 | – | 0.40 | – |

With s = 0.30 the grey value 0.25 becomes 0.205 and 0.75 becomes 0.795, 0.50 stays 0.50. With saturation 1.09 the distance of a pale pixel (c = 0.05) from its grey value L grows by a factor of 1.081; a vivid one (c ≥ 0.5) is unchanged.

### What the program does not do

- No AI, no trained models, no cloud. The only network access is the question for a new version (`update_check`, can be switched off).
- No automatic upright detection: `rotate`/`mirror` apply to all files alike (one value per scanning setup).
- No detection of colour or black and white from the picture: the input folder decides. A colour negative in `Negative SW/` is developed grey, a black-and-white negative in `Negative Farbe/` as colour (it can show a colour cast) and can be rejected there as a slide; the contact sheet points this out only in clear cases (step 2.16).
- No dust, scratch or noise removal. Without an infrared channel (as on flatbed scanners with ICE), dust cannot be told apart reliably from picture details such as light reflections or stars, and grain is part of the film. Image editors in which the result can be checked are suited for this. Tip: dust off the negatives before photographing them and expose the scan so that the film base does not get too dark (underexposed scans show noticeably more noise after inversion).
- No sharpening of TIFF and DNG; the JPEG only on request (`jpeg_sharpen`).
- No correction of a tilted camera (frame edges that are not parallel): it is only reported (step 3.7).
- No per-picture manual adjustments except a crop set beforehand (step 2.2a) and no user interface; fine-tuning is done afterwards in the DNG with an editor of your choice.
- No slide film (positives) and no film-stock profiles. A scan in the input for colour negatives that looks like a colour slide is not developed and ends up in `_Fehler/` with that reason; in doubt it is developed and marked (step 2.16). The check does not recognise every slide (little contrast, one colour only, BW slides, night shots, silhouettes) and can take a colour negative for a slide: one with a steep gradation and no orange mask (slide film developed as a negative, films without a mask) or one that is overexposed by about three stops and shows a bright subject (`slide_reject = false`). The limit `slide_range` rests on a model and on real negatives; it has not been tried on real slides. The reserve is small: the largest red range measured on a real colour negative is 1.32, the doubt begins at 1.4.
- No RAW files from cameras without colour filters (monochrome sensor): they end up in `_Fehler/` with that reason.
- If one scan shows several frames, only the widest frame is output.
- 35 mm film with visible perforation and masks with a rounded opening are not cropped reliably; the DNG contains the full picture. Large areas of bare light inside the film (perforation) may also be measured as the film base; the reason of the crop says so (step 2.4). The recommended setup for 35 mm film is therefore a film holder whose window covers the perforation and shows only the picture with the gaps to its neighbours: this limitation does not apply then.
- Light beside the film (step 2.4) is recognised by the clear straight lines of the film. What cannot be told apart: a scan in which the lines of bare light outvote those of the film (a single picture with light on two sides and only one visible rebate, say; the light then counts as the film base, and the picture gets a colour cast or comes out too bright); a picture with more clear straight lines of one density across the whole frame than the film shows of its base; light beside a film when no holder is in the image and the light is wider than 2 % of the long edge.
- Crop, known cases:
  - A bar between two pictures that is narrower than the blur of the scan (0.5 % of the picture length at 3 pixels of blur) no longer shows in the picture: the frame can then count as confident in a wrong format, with a strip of the neighbouring picture (step 2.8a). In a roll of at least four pictures the roll context catches that (step 3.6); a single picture that comes later has no roll majority.
  - A clear line straight across the picture closer than 4 % to its border (a horizon, the edge of a house) looks like the bar before a sliver of the neighbouring picture. It counts as picture only if the whole frame meets its format clearly better than the frame cut at the line (step 2.8a). If it lies closer than about 1 % to the border, or if the whole frame meets no format either (cut by the holder's window, say), the picture is cut at the line, and the result can count as confident.
  - Very dense picture parts at the picture's border (in the negative: a bright sky) that are denser than the limit to the holder (`holder_delta`) count as holder. The picture is cut there and can count as confident all the same; bare light may then be measured as the film base (colour cast).
  - The window of a holder needs some distance to the border of the scan all around. If it fills the scan almost completely, the crop stays uncertain and the film base may be measured wrongly; if the picture reaches beyond the scan, its border is missing and the result can count as confident all the same.
  - The format of the roll (from 75 % of the confident pictures) and the note on the picture size (from 6 %) are set values; they have not been tried on a real roll of mixed formats.
  - The program assumes one format per roll. A picture that is measured smaller than the roll (mostly a barely exposed picture edge) counts as a measuring error and is widened to the roll's frame (step 3.6); a picture that is smaller on purpose in an otherwise uniform roll gets the border added that way.
  - A single picture without a roll from a holder of another make can be cropped wrongly without the program warning (observed on two single pictures whose format cannot be decided without a roll). The correction is made in the DNG, which holds the full scan with a resettable crop.
- No subfolders: only files directly in the input folders are processed.
- XMP sidecars: only the crop is read (step 2.2a), none is written. Lightroom writes the crop into the file (DNG) or into the sidecar only with „Save Metadata to File“; a crop that is in the catalogue only does not arrive. The crop taken over has not been tried on files from Lightroom (the position of the values and the direction of the angle follow the description of the format); if Lightroom trims the border of a RAW differently from LibRaw, it can be off by a few pixels.

## Outputs

Per RAW `<name>.<ext>` three files appear in `Fotos/` (without DNG with `dng = false`, without TIFF with `tiff = false`; the JPEG always):

| File | Content | Crop | Colour | Correction | Size per megapixel |
|------|---------|------|--------|------------|--------------------|
| `<name>.dng` | linear, float16 Deflate not limited to 0–1 (or uint16 uncompressed, 0–1), embedded preview | full scan, crop as resettable setting | camera RGB with colour matrix and linear profile | like the TIFF; float16: values outside 0–1 kept, not limited | about 3.6 MB (uint16: about 6.1 MB) |
| `<name>.tif` | 16 bit, sRGB curve, Deflate | cut | sRGB (BW: grey with profile) | section 5 | about 3.3 MB |
| `<name>.jpg` | 8 bit, quality 95, colour 4:4:4 | cut | sRGB (BW: grey with profile) | same as the TIFF | about 0.3–0.5 MB |

Sizes grow with the pixel count and depend on the picture content (grain and noise enlarge TIFF and JPEG); the table gives rough values per megapixel. The three files of a RAW always share the same name. If `<name>.dng`, `.tif` or `.jpg` already exists in `Fotos/` (or two RAWs in a batch have the same name), `<name>_2`, `<name>_3` … is used for all three. Nothing is overwritten, also not when two runs write into the same folder at once or a file of the same name is put there during a run.

### Metadata

If exiftool is available, every output (DNG, TIFF, JPEG) takes over the metadata of the RAW (step 4.15). This includes, as far as the camera records them, the serial numbers of camera and lens, the owner name and the GPS position. If you pass pictures on and do not want that, remove these entries from the copy you pass on beforehand, for example with exiftool:

```bash
exiftool -overwrite_original -gps:all= -SerialNumber= -LensSerialNumber= -OwnerName= picture.jpg
```

Without exiftool the outputs carry only what the program writes itself (description, software, colour profile). JPEG and TIFF pass `exiftool -validate` then as well; in the DNG exiftool objects to the way the reference to the main image is noted (as "IFD" instead of "LONG", which the DNG specification allows).

### Contact sheet

With `contact_sheet = true` every run that produced new pictures (also a batch of the service; each input folder is a batch of its own and gets its own contact sheet) writes an overview into `Fotos/`: `_Kontaktabzug JJJJ-MM-TT HH-MM.jpg` (YYYY-MM-DD HH-MM, local time at the end of the run; if the name exists, `_2`, `_3` …). It shows all JPEGs of this run as thumbnails with their file name below: fixed grid with 6 columns, sorted by file name, each picture fitted into a box of 320 × 240 pixels, the font is Pillow's built-in default font (the same on every system; it has no umlauts, so the program draws them as the base letter with two dots above, „ß“ as „ss“ and other accents not at all), long names are shortened with „…“. Pictures worth a look get an orange frame and, below the name, the reason: „Beschnitt unsicher“ (crop uncertain: no frame found, whole film strip), „Beschnitt unsicher: 6x7 erkannt, Rolle hat 1:1“ (crop uncertain, 6x7 detected, the roll has 1:1: another format than the roll, whose frame is not found in the picture; the frame's own crop stays; step 3.6), „Beschnitt aus der Rolle“ (crop from the roll: the roll's frame size; step 3.6), „Beschnitt aus der Rolle: 1:1 statt 6x7“ (crop from the roll, 1:1 instead of 6x7: a frame in the roll's format found in the picture; step 3.6), „Bildgröße anders als die Rolle“ (frame size differs from the roll: the roll's format, but more than 6 % larger or smaller; step 3.6), „Filmbasis aus der Rolle“ (film base from the roll: high-key fallback, step 3.2), „Zuschnitt aus Datei übernommen“ (crop taken from the file, step 2.2a; if this note stands alone there is nothing to check: it is written in the colour of the name and without a frame), „Dia?“ (a slide?: the slide check is in doubt or takes the picture for a slide that was developed all the same with `slide_reject = false`; step 2.16), „sieht farbig aus“ (looks coloured: a picture in the input for black-and-white negatives shows clear colour; step 2.16), „sieht schwarzweiß aus“ (looks black and white: a picture in the input for colour negatives shows no colour anywhere; step 2.16; both are developed as their folder says); a contact sheet without such pictures looks as it always did. The file is first written under a temporary name and renamed only when complete. If a run has more than 300 pictures, several contact sheets of at most 300 pictures each are written in name order: `_Kontaktabzug JJJJ-MM-TT HH-MM Teil 1.jpg` (part 1), `… Teil 2.jpg` and so on. A contact sheet appears in no later contact sheet. If it cannot be written, the log says so; the pictures of the run are not affected.

### Why this crop?

Every frame states the reason for its crop and rotation, in the log and in the files. With `-v` the console shows one line per file, the log file always has it (INFO):

```
scan_0001.ARW: crop 6178×6178 — rotated 0.54° (frame edges); snapped to 1:1; width: left edge + right edge anchored, excess 4.3 % of the width taken from the left
```

The size is the output size in pixels. The reason lists, in this order and only what applies: the rotation (`rotated 0.54° (frame edges)`, `rotated 0.21° (film outline)`, `not rotated (abs angle 0.12° < 0.2°)`, `rotated pass uncertain, kept unrotated`), `bare light (no film) ignored for the film base`, `translucent holder strips removed (left 4.2 %, right 7.3 % of the image side)`, `patches of bare light inside the film (perforation?): …`, the format (`snapped to 3:2` or `no format (crop uncertain, full film area kept)`) and per axis which frame borders were anchored and where the excess was taken (`height: bottom edge anchored, excess 3.2 % of the height taken from the top`). If the roll context replaced the frame, `frame size of the roll (3:2) used instead of the frame's own (6x7)` or `format of the roll (1:1) found in the picture and used instead of the frame's own (6x7)` follows; if it only rated it uncertain, `format (6x7) is not the roll's (1:1) and the roll's frame was not found in the picture: crop uncertain`. A crop from the file has `crop taken from the file` as its only reason (step 2.2a). Sizes in the reason are percent of the image side along that axis. The same text is written into the image description of the DNG, TIFF and JPEG after `crop: ` (e.g. in the exiftool `ImageDescription`; the degree sign appears as `deg` there).

The log file and the files carry reason and description in this English wording. The console shows both in German: the line above as `scan_0001.ARW: Zuschnitt 6178×6178 — um 0,54° gedreht (nach den Bildkanten); Format 1:1; Breite: Kante links und rechts verankert, Überschuss 4,3 % der Breite links abgenommen`, the description after „Fertig:“ as `rffilmlab 26.11.3 | Farbe | Filmbasis 0,415 / 0,437 / 0,908 | Filmbasis aus dem Bild | Zuschnitt 1:1 | Farbübergang: R ×1,102 B ×0,874 (Bild und Rolle)`.

## Commands and options

| Command / option | Description |
|------------------|-------------|
| `rffilmlab` | Without a command: process both input folders once (like `run`) |
| `rffilmlab run` | Process both input folders once, first `Negative Farbe/`, then `Negative SW/` |
| `rffilmlab watch` | Keep running and process new files (Ctrl+C ends) |
| `rffilmlab service install` | Install and start the background service |
| `rffilmlab service status` | Show whether the service is installed and running, both log files and which exiftool is used |
| `service status --summary` | For installers and starters: prints only the lines `service=<absent\|installed\|running\|stopped>` (not set up; set up, running unknown; running; not running) and `exiftool=<path or empty>` |
| `rffilmlab service uninstall` | Remove the background service |
| `rffilmlab config init --negative PATH --photos PATH --archive PATH [--negative-bw PATH] [--off SWITCH]… [--expert-reset]` | Write the complete configuration with these folders (`--negative`: input for colour negatives; `--negative-bw`: input for black-and-white negatives, if not given `Negative SW` beside the input folder for colour negatives the configuration names); an existing one keeps its folders and values and only gets missing keys. `--off` (repeatable) sets `dng`, `tiff`, `contact_sheet`, `service` or `update_check` to `false`; `--expert-reset` sets every [expert threshold](#expert-thresholds) to its default. Creates the configured folders; prints `config=`, `status=created\|completed\|kept` (newly written, completed, unchanged), `negative=`, `negative_bw=`, `photos=`, `archive=` and per switch `<switch>=true\|false` |
| `--config PATH` | Config file path |
| `-Q`, `--silent` | No console output (the log file is still written) |
| `-v`, `--verbose` | More output (per file the crop size and the reason for the crop) |
| `-vv`, `--debug` | Debug output (also in the log file) |
| `-V`, `--version` | Show version and exit |
| `--help` | Help (also after every command) |
| `run --negative PATH` | Input folder of the colour negatives (overrides `negative_dir`) |
| `run --negative-bw PATH` | Input folder of the black-and-white negatives (overrides `negative_bw_dir`) |
| `run --archive PATH` | Archive folder (overrides `archive_dir`) |
| `run --photos PATH` | Output folder (overrides `photos_dir`) |
| `run --dng` / `--no-dng` | Overrides `dng` |
| `run --dng-finder-preview` / `--no-dng-finder-preview` | Overrides `dng_finder_preview` |
| `run --summary` | For launchers: prints the line `processed=<n> failed=<m> busy=<0\|1>` (processed, failed, each for both input folders together; folder busy, only if nothing was processed because of it), before it only when needed one `check=<text>` per self-check problem and `update=<version>` for a new version; no desktop notification. If files stayed in the input folder because of the environment (e.g. storage full), `Error: <reason>` with exit code 1 instead of the line |

Every run (`run`, no command) first reconciles the background service with the switch `service`, checks itself quietly (problems as lines of their own, not with `-Q`; if a folder cannot be used, `Fehler: …` and no run; with `--summary` the line starts with `Error: `, the marker for the launchers) and prints a line `Neue Version X verfügbar: https://github.com/jcmx9/real-fast-filmlab#update` for a new version. Global options (`--config`, `-Q`, `-v`, `-vv`) come before the command, e.g. `rffilmlab -v run --photos ~/Film/Fotos --no-dng`. Exit codes: 0 = everything done (also when the folder was busy), 1 = at least one file failed or a configuration or folder error. With `run --summary` the result is in the line; the exit code is then 1 only for an error before processing (e.g. configuration, folder not reachable) or for files that stayed in the input folder because of the environment. Operating system errors always appear as one line `Fehler: …`, never as a Python traceback.

**Language.** What the console shows is German: the help, the messages for a wrong call, errors, hints and the messages of a run (`cli_text.py`). English on purpose are: the names of the commands, options and configuration keys; the lines for launchers and installers (`--summary`: `processed=…`, `check=…`, `update=…`, `Error: …`, `service=…`; `config init`: `status=created` etc.); the log files (the same messages in English, for bug reports); the description of the processing and the reason of the crop (they are ASCII text in the files); the line „Technisch:“ of a `.txt` reason and texts of the operating system or of other programs that a message quotes in brackets; the debug output (`-vv`).

## Supported cameras and formats

Everything LibRaw 0.22 reads, with the extensions `.arw .sr2 .raf .nef .nrw .cr2 .cr3 .orf .rw2 .pef .srw .dng`. The camera's sensor format does not matter: the frame on the film is detected.

## Troubleshooting

- **A file is in `_Fehler/` of an input folder (e.g. `Negative Farbe/_Fehler/`):** the `.txt` next to it gives the reason. After fixing the cause, move the RAW back into the input folder.
- **„Ordner nicht erreichbar“, „Ordner oder Laufwerk nicht mehr erreichbar“, „Kein Speicherplatz mehr frei“ or „Keine Berechtigung“** (folder not reachable, folder or drive no longer reachable, no space left, no permission): connect the drive, free space or check the permission (macOS: System Settings › Privacy & Security, e.g. „Full Disk Access“ or „Removable Volumes“ for the service). The RAW files are unchanged in the input folder; then start „Negative entwickeln“. After „Kein Speicherplatz mehr frei“ the service retries them automatically once at least 1 GB more is free (after 10 minutes at the latest), after „Ordner oder Laufwerk nicht mehr erreichbar“ at the next batch once the folders are reachable again; otherwise it picks them up again only when they change or it is restarted.
- **Nothing happens:** `rffilmlab service status` shows whether the service is running and where the log file is. Without the service: start `rffilmlab run` by hand.
- **Error message about the configuration:** it names the missing or wrong key and the path of the configuration file.
- **„Der Dienst verarbeitet gerade …“:** another run is working on the folder; try again later.
- **Pictures upside down, lying on their side or mirrored:** set `rotate` and/or `mirror` and process again. The camera's orientation flag is not used; one value per scanning setup is enough.
- **Pictures look too harsh or too flat, too colourful or too pale:** change `contrast` and `saturation` (section 5) and process again.
- **Picture corners brighter than the centre:** lamp or lens give less light at the border; enter a RAW of the empty holder as `flatfield` (one shot per setup, exposed so short that nothing clips; see [look](#look)).
- **Hint „Die Scans sind dunkel belichtet“ or „… zu hell belichtet“:** adjust the exposure when photographing the negatives (step 3.7); the pictures of this run are developed all the same.
- **A negative lies in `_Fehler/` with „sieht nach einem Dia aus“, or the run reports „… sieht nach einem Dia aus … bitte prüfen“:** the picture has an unusually large density range (step 2.16). If it is a black-and-white negative: it belongs into `Negative SW/`, where this check does not exist (the reason file says so: „Schwarzweiß-Negative gehören in den Ordner für Schwarzweißfilm: Dort gibt es diese Prüfung nicht.“). If it is a colour negative: set `slide_reject = false` (the picture is developed and only marked) or switch the check off with `slide_range = 0`, and put the file from `_Fehler/` back into the input folder. If it is a slide: slides are not supported.
- **A black-and-white film has a colour cast, a colour film is grey, or the contact sheet says „sieht schwarzweiß aus“ or „sieht farbig aus“:** the film was in the wrong input folder; the folder decides how it is developed. Move the RAW files from `Archiv/` into the right folder (`Negative SW/` for black-and-white film, `Negative Farbe/` for colour film); the new results are called `<name>_2` and so on. If the folder is right (e.g. a nearly colourless subject on colour film), there is nothing to do.
- **Crop wrong:** in the DNG the crop can be reset in Lightroom/Camera Raw. `crop=uncertain` in the description means: the detection was not sure and used the whole film strip, or the frame has another format than the clear majority of its roll and keeps its own crop (step 3.6); the reason after `crop: ` says which case it is. Or set the crop by hand beforehand and process the RAW again (section „Folders and daily use“).
- **No camera data in the files:** exiftool is not installed or not found (warning in the log; `rffilmlab service status` shows the exiftool found). If `exiftool_path` is set, only that path counts (if the file is missing there, the program runs without exiftool); otherwise the `PATH` is searched, then the installer's copy in the app data folder. Run the installer again, install exiftool or set `exiftool_path`.

Log files: `rffilmlab.log` (background service) and `rffilmlab-run.log` (single runs: „Negative entwickeln“, `rffilmlab run`), separate so that two processes running at the same time do not get in each other's way; up to 6 files (the current one and 5 older ones) of 5 MB each in rotation per log. On macOS also `service.out.log`/`service.err.log` of the service.

| System | Folder |
|--------|--------|
| macOS | `~/Library/Logs/real-fast-filmlab/` |
| Linux | `~/.local/state/real-fast-filmlab/log/` |
| Windows | `%LOCALAPPDATA%\real-fast-filmlab\Logs\` |

## Development

```bash
git clone git@github.com:jcmx9/real-fast-filmlab.git
```

```bash
cd real-fast-filmlab && uv sync
```

```bash
uv run ruff check --fix . && uv run ruff format . && uv run mypy src/
```

Development runs always use an isolated app folder so that a real installation stays untouched (configuration, logs, data, exiftool and service files then live below it; service commands such as `launchctl` are only printed, not run):

```bash
RFFILMLAB_HOME=.devhome uv run rffilmlab --help
```

The environment variable `RFFILMLAB_HOME` moves all program folders to `<RFFILMLAB_HOME>/config`, `log`, `data` and `service`. The folder `.devhome/` is excluded from Git. Never use `uv tool install` for development: it would overwrite a real installation.

The test suite is maintained separately and is not published; this repository contains only the source code.

## Versioning

This project uses [CalVer](https://calver.org/) in the format `YY.M.MICRO` (e.g. `26.12.0`); development versions carry `.devN`. `scripts/release.sh <version>` sets the version in all files with [bump-my-version](https://github.com/callowayproject/bump-my-version) and checks it with `scripts/check_release.sh`.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). In short: branch from `main`, commit with Conventional Commits, open a pull request against `main`.

## Security

Please do **not** report security vulnerabilities via public issues. See [SECURITY.md](SECURITY.md).

## Changelog

See [CHANGELOG.md](CHANGELOG.md).

## License

MIT, see [LICENSE](LICENSE). The licences of the libraries used, including those shipped inside their packages, are listed in [THIRD_PARTY.md](THIRD_PARTY.md).
