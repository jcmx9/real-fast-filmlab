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
- **Traceable and transparent.** Every decision follows fixed, documented rules and thresholds; the rules and the decisive thresholds are described below, with the names of the constants in the code. Every output file carries a line saying how it was processed (colour/BW, film base, roll fallback, crop).
- **Deterministic.** The same set of scans with the same settings, program and library versions in the same environment produces identical image data. FilmLab uses the other frames in each group. Adding a reference can improve an earlier result. The installer uses the libraries pinned for this program version in `constraints.txt` (generated from `uv.lock`).
- **Exposure.** FilmLab compensates for small exposure errors by up to half a stop. In backlit scenes it can also bring out shadow detail, even with small bright windows. Every picture keeps its own white and black point. `exposure_compensation = 0` keeps the lighting of the neutral conversion.
- **No AI.** No neural networks, no trained models, no machine learning, no cloud. Only classical image processing (logarithms, percentiles, morphology, contours, rotation) with fixed numbers.
- **Safe for originals.** RAW files are only read and then moved to the archive. Existing outputs are never overwritten. Every file is written to a temporary file first and only renamed when complete; this also applies to moving into the archive on another drive. While they are being moved, the original and its `.xmp` sidecar have hidden names in the input folder (`.<name>.claim.…`), so that a new scan of the same name cannot displace them. After an error or interruption they get their names back, or together the next free one (`<name>_2`) if another file has the name by then. If the program was killed, the next run or the service brings the files back; until then they are hidden. If a folder is unreachable, full or not writable, the RAW files stay unchanged in the input folder.

## Requirements

- macOS, Windows 10/11 or Linux and an internet connection for the installation. No administrator rights needed.
- The installer sets up everything else (see below). Only for the manual installation: [uv](https://docs.astral.sh/uv/) (installs a suitable Python ≥ 3.12 on its own), git and [exiftool](https://exiftool.org/) (recommended, copies camera metadata): `brew install exiftool` (macOS), `winget install OliverBetz.ExifTool` (Windows) or your distribution's package manager (Linux). Without exiftool, FilmLab includes available basic capture data.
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
| `--ohne-jpeg` | `-OhneJpeg` | `jpeg = false` | no JPEG files |
| `--ohne-kontaktabzug` | `-OhneKontaktabzug` | `contact_sheet = false` | no contact sheet after a run |
| `--ohne-dienst` | `-OhneDienst` | `service = false` | no background service (an existing one is removed); processing then starts only via „Negative entwickeln“ |

Precisely:

- A run of the installer changes only the switches given as options. All others keep the value in the configuration – also on an update without an option.
- An option only switches off. A switch is switched on by replacing `false` with `true` in the configuration file (location see [Configuration](#location-of-the-configuration-file)). For `service` the next run („Negative entwickeln“, `rffilmlab run` or the installer) then sets up the service again.
- Options can be combined. Keep at least one of DNG, TIFF and JPEG enabled.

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
5. To create a picture again (e.g. after changing the configuration), move the RAW from `Archiv/` back into the input folder. The next free number keeps existing results safe.

**Colour or black and white.** Whatever is in `Negative Farbe/` is always developed as colour, whatever is in `Negative SW/` always as black and white (three identical RGB channels in every format), whatever the picture looks like. `Fotos/` and `Archiv/` are the same for both inputs; each input folder has its own subfolder `_Fehler/`, and its frames are matched only to each other. If a picture visibly does not fit its folder, it carries the hint „sieht farbig aus“ (looks coloured; in `Negative SW/`) or „sieht schwarzweiß aus“ (looks black and white; in `Negative Farbe/`) on the contact sheet; it is developed as the folder says all the same (step 2.16). If a film is in the wrong folder: move the RAW files from `Archiv/` into the right one. If `negative_bw_dir` is missing in the configuration, only the input for colour negatives exists.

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
| exiftool is found | „exiftool wurde nicht gefunden – nur verfügbare Basisdaten der Kamera.“ (exiftool missing, basic data only) |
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

A different file can be given with `--config PATH`. If the file is missing or a folder is not set, the program says which key is missing and where it expects the file. Unknown keys are an error (protection against typos; exceptions: `verbosity`, `flatfield` and `jpeg_sharpen` are ignored), and so are values of the wrong kind: switches are `true` or `false` (not `"no"` or `1`), numbers stand without quotation marks and are finite (no `inf`), folders and files are full paths (from `/` or `~`, on Windows from `C:\`), because the background service has no folder of its own to count from. The message names the key and what is allowed.

### Example

`rffilmlab config init` (and so the installer) writes every key with its value and a short comment (in German, for the end user), grouped as below; to change something, replace just a value, e.g. `true` with `false`. An excerpt:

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

A configuration that lacks keys is completed by `rffilmlab config init` (also on every run of the installer): these keys are added at the end of the file, each with the value that applied so far (default or derived from other keys, e.g. `holder_min` from `holder_delta`; a missing `service` with the current state of the service, so that an update never brings back a removed service; a missing `negative_bw_dir` with the folder `Negative SW` beside the input folder for colour negatives the file names, or with the path given with `--negative-bw`); existing lines and values stay unchanged. A faulty configuration is not touched.

`~` stands for the home folder. The four folders must be different („negative_dir, negative_bw_dir, archive_dir und photos_dir müssen verschiedene Ordner sein“). A missing folder is created during processing only if the folder above it exists; otherwise (e.g. drive not connected) the program reports „Ordner nicht erreichbar“ (folder not reachable) instead of creating the folders on the system disk. `rffilmlab config init` creates the folders including missing parent folders.

### All keys

Every key is optional except `negative_dir`, `photos_dir` and `archive_dir` (a missing one applies with its default; without `negative_bw_dir` only the input for colour negatives exists). The switches `dng`, `tiff`, `jpeg`, `contact_sheet`, `service` and `update_check` are all `true` in a new configuration. Types: `path` = text in quotes, `bool` = `true`/`false`, `int`/`float` = number.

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
| `tiff` | bool | `true` | `true`, `false` | Write TIFF |
| `jpeg` | bool | `true` | `true`, `false` | Write JPEG |
| `contact_sheet` | bool | `true` | `true`, `false` | After a run with new pictures, write a [contact sheet](#contact-sheet) into `Fotos/` |
| `dng_finder_preview` | bool | `false` | `true`, `false` | `false`: float16 DNG with Deflate (smaller), not limited: keeps values above the white point and below the black point. `true`: uncompressed uint16 DNG that macOS Finder and Quick Look display (larger), limited to 0–1. Both contain the correction (section 5) |
| `jpeg_quality` | int | `95` | 1–100 | JPEG quality |
| `grain_reduction` | float | 0.0 | 0–1 | Reduce grain in TIFF and JPEG. 0 preserves the original grain. |
| `sharpening` | float | 0.0 | 0–1 | Sharpen TIFF and JPEG. 0 leaves detail untouched. |

#### Look

| Key | Type | Default | Allowed | Effect |
|-----|------|---------|---------|--------|
| `exposure_compensation` | float | `1.0` | 0–1 | `0` preserves the light, `1` compensates for small exposure errors. Intermediate values continuously adjust the strength. |
| `dng_exposure_compensation` | bool | `true` | `true`, `false` | With `false`, the DNG and its preview receive no exposure adjustment. TIFF and JPEG still use the selected strength. |
| `contrast` | float | `0.30` | 0–0.8 | Base contrast of each picture (section 5). `0` disables base contrast. |
| `saturation` | float | `1.0` | 1–1.6 | Base saturation of every colour picture (section 5). `1` leaves the base saturation unchanged. |

#### Orientation

| Key | Type | Default | Allowed | Effect |
|-----|------|---------|---------|--------|
| `rotate` | int | `0` | `0`, `90`, `180`, `270` | Rotate clockwise (per scanning setup, applies to all files). The starting point is the picture as the sensor recorded it; the camera's orientation flag is not used (step 2.1) |
| `perspective` | bool | `false` | `true`, `false` | Correct perspective when all four edges are confirmed (step 2.12a) |
| `mirror` | bool | `false` | `true`, `false` | Mirror horizontally, before rotating (film shot from the emulsion side) |

#### Correction

All three formats start with the same neutralised positive. Contrast and saturation apply to each. Exposure compensation also applies to the DNG by default. Set `dng_exposure_compensation = false` to leave its exposure unchanged. Grain reduction and sharpening apply only to TIFF and JPEG. The float16 DNG retains values outside 0 to 1. Its profile requests a linear tone curve with no automatic black subtraction. The TIFF carries the rendered values in ProPhoto RGB and the JPEG in sRGB.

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

The amount of output is chosen only on the command line (`-Q`, `-v`, `-vv`); a key `verbosity` in the file is ignored. `flatfield` and `jpeg_sharpen` likewise have no effect and give no message: FilmLab does not even out the illumination of the scan, and sharpening is set with `sharpening`. The three lines can be deleted; any other unknown key is an error.

#### Expert thresholds

Only needed if detection fails on unusual material. Names as in the code (`AnalyzerSettings`, `RollSettings`); the steps are explained in [Processing step by step](#processing-step-by-step).

An update keeps changed values. `rffilmlab config init --negative … --photos … --archive … --expert-reset` sets every expert threshold back to its default; all other keys stay unchanged.

| Key | Type | Default | Allowed | Effect |
|-----|------|---------|---------|--------|
| `crop_inset` | float | `0.01` | 0–0.1 | Maximum inset per side for estimated edges. Zero disables this fallback. It applies only when at most one edge is measured. Otherwise the measured edges determine the crop. |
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
| `dmin_percentile` | float | `0.2` | 0–100 | Percentile of matching density samples at the frame boundary for the film base `d_min` |
| `white_percentile` | float | `99.5` | > 0 and ≤ 100 | Percentile (in %) of the density in the inner window that counts as white point |
| `edge_white` | float | `0.10` | 0–0.5 | White point: bright picture parts near the border may raise it by at most this much density (step 2.15); `0` = only the inner window counts |
| `bw_threshold` | float | `0.03` | > 0 | Limit of the contact-sheet hints „sieht farbig aus“ and „sieht schwarzweiß aus“: channel deviation (99.9th percentile; step 2.16). A picture in the input for colour negatives that stays below it is also never taken for a slide. How a picture is developed is decided by the input folder alone |
| `slide_range` | float | `1.7` | 0–5 | Slide check: a colour picture whose density range in red reaches this value counts as a slide; `0` switches the check off (step 2.16) |
| `slide_mask` | float | `0.25` | 0–2 | Slide check: down to 0.3 below `slide_range` a picture is in doubt if its film base is denser in blue than in red by less than this value (no orange mask); `0`: never in doubt (step 2.16) |
| `gamma_color` | float | `0.6` | > 0 | Gradation of colour film in the conversion to linear light |
| `gamma_bw` | float | `0.65` | > 0 | Gradation of black-and-white film |
| `hue_tol` | float | `0.06` | > 0 | Roll grouping: largest distance of the film-base hue |
| `highkey_delta` | float | `0.10` | ≥ 0 | Minimum lift of the film base per channel for bright subjects. See step 3.2 for blurred gaps. |
| `uniform_ratio` | float | `2.0` | ≥ 1 | High-key fallback: largest lift at most this times the smallest |
| `crossover_limit` | float | `0.10` | 0–0.5 | Colour crossover correction: a frame may deviate from the value of its roll by at most this much; `0` switches the correction off (step 3.4) |
| `crossover_roll_limit` | float | `0.30` | 0–0.5 | Colour crossover correction: the value of the roll is at most this far from 1 (step 3.4) |
| `white_limit` | float | `0.10` | 0–0.5 | Colour of the white point: a frame may deviate from the roll by at most this much (step 3.5); `0` = every frame keeps its own white point |
| `white_check` | float | `0.75` | 0–1 | Check of the white point's colour against the neutral surfaces of the picture: this share of a deviation found is taken out (step 3.5); `0` = no check |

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
| `EDGE_DEPTH`, `MIN_RAYS` | 0.012, 12 | `core/film_base.py` | Sampling depth at the boundary and minimum number of agreeing samples |
| `FLAT_TOLERANCE`, `SHARP_STEP` | 0.02, 0.36 | `core/film_base.py` | Film base at the edge: largest density variation across a short plateau; minimum height of the step into the picture as a fraction of the largest local transmission |
| `EDGE_SEARCH`, `MIN_SUPPORT`, `MARGIN` | 0.065, 0.55, 1 px | `core/boundaries.py` | Search range, minimum share of supporting lines and clearance |
| `PART_SUPPORT`, `FORMAT_MATCH` | 1/3, 0.005 | `core/boundaries.py` | Edge visible in part: smaller minimum share if all four edges together match the proportions of the format within 0.5 % |
| `MAX_SLOPE` | 0.14 | `core/boundaries.py` | Steepest slope of a frame edge against the image axis after deskewing (about 8°) |
| `CROP_INSET` | 0.01 | `core/geometry.py` | Default of `crop_inset` |
| `RIM_LINES`, `RIM_SHADOW` | 2, 2 | `core/analyzer.py` | Safety margin: two rows of the preview behind the clear rim are cut as well (with one, a seam of about 6 pixels of the full resolution stayed on real scans); clear film that reaches further than 2 × `crop_inset` into the frame is a shadow of the picture and no rim |
| `MEASURE_INSET` | 0.10 | `core/geometry.py` | Default of `measure_inset` |
| `EDGE_INSET` | 0.03 | `core/geometry.py` | Inset of the additional white measurement. Four confirmed boundaries allow 1% on each side. |
| `PICTURE_INTERPOLATION` | Lanczos (8 × 8) | `core/geometry.py` | Deskew of the picture at full resolution |
| `MAX_BALANCE_GAIN` | 16 | `fileio/raw_loader.py` | largest lift of a channel for the demosaicing |
| `EDGE_TOLERANCE`, `FIT_EDGE_FACTOR` | 2 px, 2.5 | `core/geometry.py` | Frame size of the roll: an edge may lie 2 preview pixels beside the expected place; clear edge = 2.5 × typical edge value |
| `FORMAT_EDGE_FACTOR` | 25 | `core/geometry.py` | Format of the roll: a frame of the roll that cuts into a confident frame of another format needs a strong edge (25 × typical edge value) or unexposed film at each end. In real pictures the strongest 1 % of the edges in the picture content mostly reach 3 to 23 times the typical value, the edge of a frame border at the gap 100 times |
| `MIN_SPREAD` | 0.05 | `core/converter.py` | Smallest density range per channel |
| `black_point(percentile)` | 0.5 | `core/converter.py` | Black point: 0.5th percentile of the luminance |
| `EPS` | 1/65535 | `core/converter.py` | Smallest value before the logarithm |
| `BASE_CONTRAST`, `BASE_SATURATION` | 0.30, 1.0 | `core/look.py` | Defaults of `contrast` and `saturation` |
| `LUMA` | 0.2126, 0.7152, 0.0722 | `core/look.py` | Weights of red, green and blue for the luminance |
| `BLEND_WIDTH` | 0.125 | `core/look.py` | Contrast protection: width of the soft fade beyond the centre of the curve, in sRGB units |
| `MAX_TOTAL_CONTRAST`, `MAX_TOTAL_SATURATION` | 0.8, 1.6 | `core/look.py` | Upper limits for base value plus top-up |
| `COLOR_STRENGTH`, `BW_STRENGTH` | 1.0, 0.5 | `core/look.py` | Strength of the top-up for colour and BW |
| `SPREAD_TARGET`, `MAX_CONTRAST` | 0.70, 0.35 | `core/look.py` | Contrast top-up (group) |
| `CHROMA_TARGET`, `SAT_GAIN`, `MAX_SATURATION`, `CHROMA_FULL` | 0.10, 1.5, 1.15, 0.5 | `core/look.py` | Saturation top-up and chroma weighting |
| `SAMPLE_STEP` | 4 | `core/look.py` | Look statistics on every 4th pixel |
| `MID_BAND`, `MIN_MID_PIXELS` | 0.05, 200 | `core/crossover.py` | Crossover: mid-grey pixels with \|x_G − 0.5\| < 0.05; fewer than 200 in the inner window: no measurement |
| `MAX_MID_CHROMA` | 0.12 | `core/crossover.py` | Crossover: largest distance between the channels of a mid-grey pixel |
| `MID_CLIP` | 0.05–0.95 | `core/crossover.py` | Crossover: mids are clipped to this range before the logarithm |
| `ROLL_MIN_FRAMES`, `ROLL_AGREEMENT` | 3, 0.8 | `core/crossover.py` | Crossover per roll: at least 3 measured colour frames, ≥ 80 % of them on the same side of the green median for R and for B |
| `ROLL_LIMIT` | 0.30 | `core/crossover.py` | Default of `crossover_roll_limit` |
| `DARKEST`, `LEVELS`, `MIN_LEVELS`, `MIN_LEVEL_SHARE`, `MIN_PIXELS` | 0.25, 10, 3, 0.01, 200 | `core/white_check.py` | Check of the white point: lower limit of x_G, brightness levels, levels that must have a vote, smallest share per level, smallest number of pixels |
| `NEUTRAL_WIDTH` | 0.02 | `core/white_check.py` | Check of the white point: distance from neutral (standard deviation of the weight) up to which a pixel counts as near neutral |
| `RED_RAMP`, `BLUE_HIGH_RAMP`, `BLUE_LOW_RAMP` | 0.98–0.95, 1.04–1.02, 0.94–0.96 | `core/white_check.py` | Check of the white point: where the correction sets in and where it is complete |
| `ROLL_MIN_FRAMES`, `SIZE_TOLERANCE` | 3, 0.03 | `core/rolls.py` | Roll values for white colour and frame size: at least 3 frames; frame sizes within 3 % count as equal |
| `FORMAT_MAJORITY`, `SIZE_NOTE_TOLERANCE` | 0.75, 0.06 | `core/rolls.py` | Format of the roll: the format of at least 75 % of a group's confident frames (smallest case: 3 of 4). Same format, but more than 6 % larger or smaller: note „Bildgröße anders als die Rolle“ (correctly cropped frames of real rolls differ from the median by up to 4.4 %; the smallest step between two formats is 8.9 %) |
| `BASE_TOO_DARK`, `BASE_CLIPPED` | 0.125, 0.98 | `core/rolls.py` | Hint about the scan exposure: film base below one eighth of, or at the limit of, the sensor range |
| `KEYSTONE_TOLERANCE` | 0.4° | `core/rolls.py` | Hint when opposite frame edges differ by more in the median of the run |
| `CLEARLY_CLOSER` | 0.5 | `core/rolls.py` | Film group: a frame leaves a film that a neighbour less than half as far away contradicts |
| `BASE_LEVEL_TOLERANCE` | 0.10 | `core/rolls.py` | Film group: largest difference in mean base density between two measured edges |
| `SAME_CORRELATION`, `SAME_DENSITY` | 0.96, 0.03 | `core/negatives.py` | Several scans of one negative: smallest correlation of the density pictures and largest median density difference |
| `GREY`, `MAX_EV`, `COMPENSATION` | 0.18, 0.5, 0.4 | `core/exposure.py` | Exposure: middle grey, largest correction in stops, share of a small deviation that is compensated |
| `SHADOW_JOIN` | 0.02 | `core/exposure.py` | Exposure: up to this linear value the correction fades in above black |
| `LIFT_AMOUNT`, `LIFT_SHOULDER`, `LIFT_TOE` | 0.2, 0.012, 0.0005 | `core/exposure.py` | Shadow curve in linear light: height, brightness where it levels off, and soft start above black |
| `GRAIN_RANGE`, `SHARPEN_SIGMA`, `SHARPEN_AMOUNT` | 0.12, 1.0 px, 0.5 | `core/detail.py` | Local smoothing threshold, sharpening radius and maximum detail gain |
| `CHUNK_ROWS` | 256 | `core/color.py` | Rows per processing block, the same in `core/look.py`, `core/exposure.py` and `core/detail.py`; limits memory use |
| `SAMPLE_MAX_PIXELS` | 87,381 | `core/crossover.py` | Density sample of the inner window per frame (at most 1 MiB) |
| `PREVIEW_LONG_EDGE` | 1024 | `service/render.py` | Long edge of the preview embedded in the DNG |
| `MEMORY_PER_WORKER` | 4 GiB | `system.py` | RAM budget per parallel job |
| `STALE_TEMP_SECONDS` | 3600 | `service/batch.py` | From this age on step 1.5 cleans up leftover copies in `Archiv/` |
| `NAME_ATTEMPTS` | 5 | `service/batch.py` | Outputs: this many names are tried when a name was taken in the meantime |
| `TEMP_NAME`, `ARCHIVE_TEMP_NAME` | `.<name>.tmp.<pid>.<random>` | `service/pending.py`, `service/batch.py` | Name form of these temporary files (`Fotos/`, `Archiv/`). In `Fotos/` the name is not enough for deletion (step 1.5) |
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

FilmLab processes the files of each input folder separately in two passes. **Pass 1** analyses every file on a small preview, then the **roll context** compares the files with each other, and **pass 2** develops every file at full resolution and writes the outputs. Whether a picture is developed as colour or as BW is decided by the input folder (`Negative Farbe/` or `Negative SW/`); it is not determined from the picture. Three regions of the scan are distinguished, and they are determined in this order:

1. **Film mask.** This separates the film strip from the holder and identifiable bare light. It supports frame detection and slide rejection.
2. **Crop.** The film base for white balance is sampled at the initial frame boundary. The final crop removes the border from TIFF and JPEG. The DNG stores a resettable crop. A crop supplied with the file takes precedence.
3. **Inner window.** The central 80% of the final crop in each dimension provides the measurements for the white and black points, crossover, exposure, contrast and saturation. This excludes the holder and film border.

### 1. Trigger and batch start

1. **Trigger.** `rffilmlab run`, `rffilmlab` without a command and „Negative entwickeln“ process `Negative Farbe/` followed by `Negative SW/` in one run. Each input has independent development settings, while the summary and contact sheet include both folders. If a disk fills up or a drive disappears, the second input waits too. In watch mode (`rffilmlab watch`), each input triggers separate runs with its own settle phase. File system events wake the watcher and it rescans at least every 60 seconds. Files already waiting at startup are included.
2. **Settle gate.** In watch mode: every 0.5 s the size and modification time (`mtime_ns`) of all candidate files are read; a file that cannot be opened for reading yet (Windows while copying) or that the macOS Finder is still copying (creation date 1984-01-24, `FINDER_BUSY_DAY`) counts as "being copied". The batch starts once sizes and times have not changed for `settle_seconds` (5 s) and no file is being copied any more: the frames of a film belong into one batch, so that the roll context can compare them all. If a copy does not end for 10 minutes (a file that is locked for good), the rest goes on without that file. Failed files that stayed in the input folder are skipped until their size or time changes (a run via „Negative entwickeln“ or `rffilmlab run` tries them again). A single run takes files that have been unchanged for `settle_seconds` and are not recognisably being copied at once; if a file was changed more recently or is still being copied, it waits for the same settle gate, that is also for the end of the copying (at most 10 minutes; after that it leaves out files that are still being copied). The sidecars of the RAW files (`<name>.xmp`) are candidates too: a run does not start while one of them is still being written.
3. **Folders.** `negative_dir`, `photos_dir` and `archive_dir` must be set, and all four folders must be different („negative_dir, negative_bw_dir, archive_dir und photos_dir müssen verschiedene Ordner sein“; the folder itself is compared, not its spelling: a link to a folder, or another upper/lower case on a file system that does not tell them apart, is the same folder). A missing folder is created only if the folder above it exists. If a folder is unreachable or not writable (also when creating the lock file or reading the input folder), the run ends with a clear message, e.g. `Error: Ordner nicht erreichbar – ist das Laufwerk angeschlossen? (<path>)` (folder not reachable, is the drive connected?), `Keine Berechtigung für den Ordner: …` (permission denied), `Der Ordner ist schreibgeschützt: …` (read-only) or `Kein Speicherplatz mehr frei: …` (disk full) (exit code 1). Watch mode reports this once in the log and as a notification, retries quietly every min(60, max(5, `settle_seconds`)) s (if an input folder itself is unreadable, at the latest at the rescan every 60 s) and reports again only on a change.
4. **Lock.** Exclusive, non-blocking lock per input folder, on `.rffilmlab.lock` in it (e.g. `Negative Farbe/.rffilmlab.lock`). If another run holds it, this run ends immediately without touching anything („Der Dienst verarbeitet gerade – bitte später erneut versuchen.“, exit code 0; the message appears only if nothing was processed in the other input folder either); watch mode retries after min(60, max(5, `settle_seconds`)) s. File systems without lock support (some network drives): the lock then lies in the program data of this computer (`locks/<id of the folder>.lock`) and still guards against a second run on the same computer; if that cannot be created either: warning, run without lock.
5. **Cleanup.** First, files a killed run left under hidden names get their names back (step 17). Then temporary files of interrupted runs are deleted. In `Fotos/` this applies only to files the program provably created itself: their random name is noted in the marker of the picture (step 18) before they are created. Name and age alone are not enough: a file without this proof stays, even if its name has exactly the form `.<name>.tmp.<pid>.<random>`. `Archiv/` holds originals, so there the content decides: a copy more than 1 h old `.<name>.tmp.<pid>.<random>` is only deleted while `<name>` still waits in an input folder and begins with exactly its bytes. Otherwise it stays (hidden, it takes up space and can be deleted by hand); the cleanup never deletes a file with a RAW extension in `Archiv/`. A file that only has a similar name (for example `.film.tmp.scan.arw`) and a link stay: it might be an original.
6. **Input list.** Per input folder the files directly in it (no subfolders, so `_Fehler/` is ignored) whose extension is a known RAW format (case does not matter), excluding names starting with `.` (hidden files, macOS `._` AppleDouble files). Sorted by name.
7. **exiftool and parallelism.** exiftool is looked up: if `exiftool_path` is set, only there; otherwise on the `PATH`, then the installer's copy in the app data folder (if missing: one warning). Number of parallel jobs: see `parallel_jobs`. Parallel jobs are threads; they do not change the result.

### 2. Pass 1: analysis of every file

On a preview of the half-resolution RAW. A file that fails here goes to `_Fehler/` immediately; only with too little memory or a file system error does it stay in the input folder (step 4.18).

1. **Loading.** LibRaw (via rawpy) decodes the RAW at half resolution with 16 bit, linear (gamma 1), without white balance (all multipliers 1), without auto brightness, in the camera's own RGB colour space; demosaicing is LibRaw's default. The picture is decoded as the sensor recorded it (`user_flip = 0`): the camera's orientation flag is arbitrary when the camera points straight down at the film, so `rotate` and `mirror` alone set the orientation; all outputs carry `Orientation = 1`. The values keep the sensor's scale (`adjust_maximum_thr = 0`; LibRaw would otherwise rescale a file to its own brightest pixel, which shifts the densities from frame to frame) and are divided by 65535 (0–1). The camera colour matrix (XYZ → camera) is read along; if it is missing, the identity matrix is used. The *scan exposure* is read from the shooting data: log10(shutter time · ISO / aperture²); without a time or ISO value it counts as unknown, a missing aperture (manual lens) counts as 1. FilmLab leaves scan illumination and lens distortion as recorded.
2. **Preview.** Every n-th pixel in both directions, n = max(1, ⌊long edge / 1000⌋), so the long edge of the preview is 1000–1999 pixels.
2a. **Crop from the file.** If the file brings a Camera Raw crop along (`crs:HasCrop = True` with `CropTop`, `CropLeft`, `CropBottom`, `CropRight` and `CropAngle`; for a DNG in the embedded XMP, for every other RAW in the sidecar `<name>.xmp` or `<name>.XMP` next to it), it replaces the frame search of steps 4–11. The values are fractions of the picture as the sensor recorded it (before any orientation; the program decodes in that position too). With an angle, left/top and right/bottom are the two opposite corners of the turned rectangle: the picture is turned counter-clockwise by `CropAngle` around the middle between the two corners, then the crop stands upright in the same place. It is used exactly as it is (no safety margin, no snapping) and counts as confident; the nearest format is named if it lies within `aspect_tol`, otherwise `free`. The film mask is the crop itself: white point and all further measurements run inside it. **Film base.** If the supplied crop falls within the picture, the measurement follows the connected image region to the first clear film at the physical boundary. Holder and distant light are excluded. Without a visible boundary, the inside rim of the crop provides an estimate. *Unusable crop:* if values are missing or no numbers, if a side lies more than 0.2 % outside the picture (`GIVEN_SLACK`; less is limited), if the angle is larger than 45° (`GIVEN_MAX_ANGLE`), if the crop is shorter than 2 % of the picture side in one direction (`GIVEN_MIN_SIDE`; empty or upside down) or if it does not fit the picture once upright, the log warns „<file>: Der Zuschnitt aus der Datei ist unbrauchbar; es wird automatisch zugeschnitten“, the picture runs as without a crop, and the run names the number as a hint. *No crop:* `HasCrop = False`, `AlreadyApplied = True`, a sidecar without a crop, one that cannot be read, one above 16 MiB or one with a document type declaration (`<!DOCTYPE`, which XMP does not have) change nothing; the result is the same to the byte as without a sidecar. *Own DNG:* a DNG this program wrote (profile name `rffilmlab linear` or software `real-fast-filmlab …`) is a developed picture and no scan; it goes to `_Fehler/` with that reason.
3. **Density.** Per channel D = −log10(max(T, 1/65535)), T = linear value. On a negative the film base has the lowest density, the brightest parts of the scene the highest. For detection the channel mean `lum` is used.
4. **Film mask** (region 1). The initial reference `d_ref` is the 0.5th percentile of the mean channel density after removing identifiable bare light. The first estimate excludes the outer 2% of the long side. A narrow continuous film rim on all four sides is preserved. Clear lines across the film provide additional evidence. A bar between two images counts twice. If two such bars agree, regions over 0.2 density units clearer than the bars are also excluded inside the window, covering perforation holes. With weaker evidence, only bright regions touching the edge of the window are excluded by this rule. After morphological opening and closing, the largest connected region below `d_ref + holder_delta` becomes the film mask. Dense strips of translucent holder are checked against the adjacent clear film. The log notes groups of similarly sized bright spots.
5. **Skew** (from the outer edges of the frame). Steps 6–11 first run without rotation and give a rough frame rectangle: the edges of the segment found *before* format snapping and shortening (steps 9–10), or the bounding box of the film mask if the detection is not confident. So the angle does not depend on which end is shortened. Edge map = magnitude of the gradient of `lum`, only on film pixels (film mask shrunk by max(3, long edge / 100) pixels, odd; the film/holder edge does not count) and only in four bands around the outer edges of this rectangle: per edge 4 % of its longer side inwards and outwards. The interior of the frame does not count, so lines in the motif do not influence the angle. The band pixels are rotated by a trial angle θ (counter-clockwise, around the image centre, as in deskewing); score = sum of the squared row profiles of the top and bottom bands plus sum of the squared column profiles of the left and right bands (profile step 1 pixel, linear split onto the two neighbouring cells after a fixed random offset of ±0.5 pixel per pixel, so that the pixel grid does not favour 0°). θ runs from −`max_skew_deg` to +`max_skew_deg` (5°) in steps of 0.25°, then in steps of 0.02° within ±0.25° around the best coarse result (13 steps per side); on a tie the smaller |θ| wins, for ±θ the negative one. If the best score is less than 1 % above the one at θ = 0 (no noticeable edge), `cv2.minAreaRect` around the outline of the film mask gives the angle instead, normalised to −45° to +45°. Only if `min_skew_deg` (0.2°) ≤ abs angle ≤ `max_skew_deg` (5°) are preview and mask rotated around the centre by this angle and steps 6–11 run again on the rotated image; otherwise the angle is 0 and the result of the first run applies. If the first run was confident but the second (rotated) one is not, the unrotated result of the first run applies as well (angle 0). *Parallel edges:* if the edges give an angle, each of the four bands is also scored on its own over the coarse angles (peak refined by a parabola; a band without a clear edge does not count), and the difference top − bottom and left − right is kept. A single frame is unreliable here; only the median over the whole run is used (step 3.7).
6. **Base pixels.** Local standard deviation of `lum` in a window of max(3, long edge / 100) pixels (odd: `max(3, edge // 100) | 1`), over film pixels only (the holder cannot raise it at the film edge). *Strict* base pixel: `lum < d_ref + gap_delta` (0.10) and standard deviation < `gap_std` (0.03). *Loose* base pixel: `lum < d_ref + loose_delta` (0.15) and standard deviation < `loose_std` (0.08), or outside the film mask. The following steps work inside the bounding box of the film mask; its longer side is the long axis of the strip.
7. **Trimming the edges.** For every column (and row) the share of loose base pixels is computed; from both ends, columns/rows are removed while the share is > 60 % (rebate, gap fringe, holder edge). If less than 10 % of the axis would remain, nothing is trimmed. *Soft film edge:* if the edge between film and holder is not pixel-sharp (blur, a film lying askew or deskewed), the outermost lines of the film are a mix of both and no loose base; the rebate behind them would then not be removed, and the frame with its rebate may fit a wider format. So the trimming is done a second time, in which a band is removed also when it only begins within 1 % of the long edge behind the end (together with the lines before it). The count starts at the first line that does not lie mostly outside the film (> 50 % outside the film mask): if the film is not exactly parallel to the image, the box around it has a few such lines at each end, and they are no rebate. Because such a band does not touch the end, it must be clear along nearly its whole length (> 90 % loose base, like a gap); a band that is only mostly base-like may as well be a dark part of the motif and stays. This result counts only if it leads to another format in step 9 than the first one; if both lead to the same format, the first one stays.
8. **Splitting at gaps** (long axis only). Within the trimmed range, runs of columns with > 90 % strict base pixels that are at least max(2, long side of the box / 100) wide are gaps between frames. The widest segment between them is the frame. Deep shadows in the scene practically never meet the strict criteria.
8a. **Narrow bars and edges** (both axes). Whether a base pixel is "quiet" is measured in a square window (step 6); of a bar only those columns survive that lie half a window from either picture, and step 8 asks for a minimum width. A bar below about 2 % of the long edge is therefore no gap: the frame reaches over it into the neighbouring picture and snaps to the next wider format. The rebate behind a soft film edge is lost the same way. Such a bar is a feature of its own: a valley in the density, picture (or holder) on either side, the film base at its bottom. Per line across the film a pixel belongs to a bar if it lies in a valley at most 4 % (`BAR_SPAN`) of the longer side of the film box wide and deeper than `gap_delta` (morphological black top-hat along the film) whose bottom lies at most 0.30 (`BAR_FLOOR`) above the base (blur fills a thin bar that far), or if it is base-like (density < `d_ref + loose_delta`). A column is a bar if > 90 % of its pixels belong to one and > 30 % (`BAR_SHARE`) show the valley (otherwise it is a dark part of the motif). The gaps of step 8 count as well, here also searched along the shorter side (6×4.5 with a sliver of the neighbouring picture is longer across the film than the piece of film in the scan). *Bar near an end* (within 4 % of the longer side, at least 2 columns wide, `BAR_MIN`): if no picture lies before it, it is clear film, and the frame ends before it (fringe of a gap, rebate beside the holder edge). That holds if it begins at the end itself or at most max(2, long side / 100) lines before it (behind a soft film edge lie a few lines of film and holder mixed), or if fewer than 90 % of the lines between the end and the bar are film from end to end; a line is, if > 95 % (`BAR_SOLID`) of its pixels lie below the holder limit `holder_delta`. Otherwise the film edge, the clips of a holder or the rim of its window lie there. If picture lies between the end and the bar, it is the bar before a sliver of the neighbouring picture or a clear line in the picture (a horizon, the edge of a house). Cutting there is the first reading. If the frame that comes of it fits a format (deviation below `aspect_tol`) but not exactly (deviation from 1 %, `BAR_EXACT`), the reading with the end left in place is tried as well: it wins if it gives a frame too and that frame deviates from its format by at most half as much (`BAR_FIT`); the line then counts as picture („line across the frame taken for picture“). A bar lies where the format ends, a line in the picture hardly ever does. If the cut frame fits no format, it stays as it is: the detection is uncertain then anyway, and no line makes it confident. *Bar further inside:* a film runs in one direction only. If a bar with a picture on either side shows that direction, any line along the film is picture, and the whole segment must fit a format. Otherwise: it is the bar between two pictures or a thin clear line in one picture; locally both look alike, so both readings are judged against each other. The whole segment can only be a picture if clear film lies beyond both ends (at least max(2, long side / 100) of the 3 times as many lines behind it are > 60 % base-like film); an end at the holder window or the image border may cut the picture anywhere. Its deviation is that from the nearest format as in step 9. The widest part between the bars is a picture with the film running across the bar: its deviation is measured against length/height 1.00 (6×6), 1.24 (6×7), 1/1.35 (6×4.5) and 1.50 (6×9, 35 mm). The reading wins whose deviation is below `aspect_tol` and at most half (`BAR_FIT`) that of the other: the part ("narrow bar to the neighbouring frame") or the whole ("line across the frame taken for picture"). If neither is that much better, the picture alone leaves the question open, and the detection is uncertain. *Faint bar:* if inside the frame (more than 4 % from both ends) a column lies to > 90 % in a valley at least 2 × `gap_delta` (`BAR_FAINT_DEPTH`) deep, however high its bottom, it may be a bar filled by blur or a straight dark line in the motif: uncertain. Limit: a bar narrower than the blur (0.5 % of the picture length at 3 pixels of blur) no longer shows at all. If only the deskewed pass finds a bar, its result holds even when it is uncertain (step 5).
9. **Format snapping.** The ratio long/short side is compared with 1:1 (1.00), 6×7 (1.24), 6×4.5 (1.35) and 3:2 (1.50); the format with the smallest relative deviation wins if that deviation is < `aspect_tol` (8 %). The side that is too long is shortened to the exact ratio. Otherwise the format stays "free".
10. **Which end is shortened** (only after snapping; first along the columns, then along the rows). Edge score of a column = median over the frame's rows of the absolute density difference to the next column. An end is *anchored* (a sharp frame border) if the highest edge score within ±6 % of the axis length around it reaches 2.5 × (`EDGE_FACTOR`) the median edge score inside the segment. Both ends anchored: the edge is the position of the highest edge score in the window; whatever lies between the segment end and the edge is an outer band (fog, rebate). The excess is removed half from each end, unless an outer band would remain: then the split is shifted just far enough to remove it. If both outer bands together are wider than the excess, the crop is centred between the two edges (at most the whole excess at one end); if the frame is shorter than the format, the crop may then extend a few rows past one edge. Known failure mode: the steepest step within the ±6 % window may be a straight motif edge instead of the frame border; the damage is bounded by the excess. One end anchored: the whole excess is removed at the other end. No end anchored: of all possible splits, the one is taken whose removed bands have the lowest summed median density (close to film base: fog, rebate, gap fringe); ties go to the symmetric split.
11. **Confidence and fallback.** The detection is *confident* if the format snapped, at least one edge was trimmed or one gap was found, and the frame covers 25–98 % of the area inside the outline (convex hull) of the film mask, and if no bar inside the frame is left open (step 8a). Otherwise the bounding box of the film mask is used as the frame (`crop=uncertain` in the description).
11a. **Edge profiles.** For the frame found, two profiles are kept over the bounding rectangle of the film mask, per column and per row of the preview: the median of the density step to the next column or row (clearly different from 0 only where a straight edge runs across most of the film; positive where unexposed film turns into picture, i.e. at the beginning of a frame, negative at its end) and whether the column or row is unexposed film (along the film the gaps of step 8, across it the border rows of step 7). The roll context needs them to place a frame of known size (step 3.6).
12. **Frame boundaries and final crop.** At least 55% of the sampled lines on a side must support a common edge. Where deep shadow hides part of an edge, one third is enough if all four edges together give the proportions of the format within 0.5%. If one or two edges are missing, the others still limit the crop. The first estimate applies at the missing ones, and the picture is marked for checking. For a weak transition from clear film into a shadow, FilmLab averages short sections along the edge and measures the rise in density over four rows. Where the holder touches the picture directly, the rise in transmission defines the usable opening. The measured blur determines clearance from the opening. FilmLab finds the largest axis-aligned rectangle of the detected aspect that fits inside the four lines with one preview pixel of clearance. The crop can shift to preserve area. For rounded corners it compares the remaining area at different clearances. Broad corner fragments must approach the transmission of the holder or clear film to avoid cutting away subject detail.
12a. **Uncertain boundaries and perspective.** If one or two edges are missing, FilmLab retains the measured limits and the initial estimate of the missing sides. With three or four missing edges, `crop_inset` limits the estimated safety margin. Uncertain pictures are flagged for review. Only four reliable film edges allow perspective correction with `perspective = true`. The holder may be in a different plane and can only limit the crop. Parallel edges, unstable mappings and supplied crops do not trigger projective correction. Ordinary deskewing is independent of this setting.
13. **Inner window** (region 3). Exclude `measure_inset` (10%) of the width or height on each side of the final crop. The second pass uses the same crop for the black point. A change to frame geometry during roll comparison triggers a fresh measurement.
14. **Film base `d_min`.** FilmLab measures short profiles perpendicular to the initial frame edges, excluding the corners. A band covers 1.2% of the short side with a minimum of three preview pixels. The search extends one band inward and two outward to reach the physical edge after fitting the initial aspect ratio. Each profile supplies one light sample before the density rises into the picture. Adjacent pixels must confirm it. A thin blurred gap without a resolved base provides only an estimate. RGB samples must agree with the median in every channel and cover at least twelve samples, half the candidates and one eighth of the perimeter. Their `dmin_percentile` percentile gives the base in each channel. When there is no visible transition, the program estimates the base from the inner border. Unexposed film is the clearest part of a negative, so an estimate is never denser than the clearest film inside the crop (a robust low percentile). If it has to be lowered, all channels are lowered together and the hue of the border stays. This also applies to a given crop; the contact sheet names an estimated film base. Measured film bases stay unchanged. The roll signature is (R − G, B − G) in density.
15. **White point `d_white`** (region 3). FilmLab measures the `white_percentile` percentile (99.5%) of density per channel inside the inner window. Bright skies or foregrounds near the edge can exceed that white point. When a frame is detected, FilmLab also measures the same percentile on film pixels to within 1% of all four confirmed boundaries. It leaves 3% when a side is uncertain or the crop is supplied. This measurement can only raise white, by at most `edge_white` (0.10) per channel. `edge_white = 0` disables it.
16. **Does the picture show colour? A slide?** (region 2). Whether a picture is developed as colour or as BW is decided by the input folder alone (`negative_dir`: colour, `negative_bw_dir`: BW); the measurement here only serves a hint on the contact sheet. The density of the crop is normalised as in pass 2, step 3 (with this frame's own `d_min` and `d_white`) and averaged over blocks; per block the mean absolute deviation of the three channels from their mean, and of these the 99.9th percentile (so even a small share of clearly coloured details counts). *No colour:* over blocks of 4 × 4 preview pixels this value stays below `bw_threshold` (0.03); such a picture in the input for colour negatives carries the hint „sieht schwarzweiß aus“ (looks black and white). *Clear colour:* the value reaches `bw_threshold` over blocks of 4 × 4 pixels and 2 × `bw_threshold` over blocks of 16 × 16 preview pixels, there measured as the deviation from the median of equally bright blocks (10 groups, `TONE_GROUPS`): at the sensor's limit the channels of a dense BW negative drift apart with the density, while colours differ at the same brightness; such a picture in the input for BW negatives carries the hint „sieht farbig aus“ (looks coloured). In between nothing is said: the noise of dense BW negatives at the sensor's limit differs from channel to channel and reads as colour in small blocks (only in large blocks does it average out), and a colour picture of a nearly colourless subject lies there as well. In every case the picture is developed as the folder says. *A slide?* (only in the input for colour negatives) Whether a scan shows a negative or a slide (a positive) cannot be proven from a single picture, and the colour of the film base alone does not decide it: the lamp of the scan shifts it by as much as the orange mask does (cold light takes the mask from a colour negative, warm light gives one to a slide). What does not depend on the lamp is the density range. A slide is made to be looked at: about three times the gradation of a negative, the same in all three layers, from clear highlights to a black of density 3 and more. A colour negative is flat, and flattest in red as a camera sees it. So the *density range in red* is measured: the `white_percentile` percentile of the red density in the inner window (region 3) minus the film base `d_min` in red (step 14). Only pixels inside the outline of the film count (convex hull of the film mask of step 4): the dark parts of a slide lie in it, the holder next to a film that the crop did not separate does not. For 28 real colour negatives from six cameras this range lay between 0.5 and 1.3. Three outcomes: (a) range ≥ `slide_range` (1.7): *slide*. The file is not developed and ends up in `_Fehler/` with that reason (step 4.18; the reason ends with „Schwarzweiß-Negative gehören in den Ordner für Schwarzweißfilm: Dort gibt es diese Prüfung nicht.“: black-and-white negatives belong into the folder for black-and-white film, where this check does not exist); with `slide_reject = false` it is developed instead and marked as under (b). (b) range ≥ `slide_range` − 0.3 (`SLIDE_DOUBT`) and no orange mask – the film base, taken against what the camera sees as neutral (D65 through the camera matrix), is denser in blue than in red by less than `slide_mask` (0.25): *in doubt*. The picture is developed as a negative, carries „Dia?“ on the contact sheet and is named in the hint of the run (step 3.7). A very contrasty negative can lie in this range as well; a mask speaks for the negative, its absence proves nothing. (c) Otherwise: a negative. In the input for BW negatives the check does not exist, and a picture in the input for colour negatives that shows no colour anywhere (above: no colour) never counts as a slide (the gradation of BW negatives depends too much on development); without a usable camera matrix nothing is in doubt. Not recognised and developed as negatives are slides with little contrast (fog, flat light), slides of one colour only or of no colour (they count as pictures without colour: snow, a red evening sky, BW slides), night shots with a few lights and slides whose picture is almost black below a bright sky. Wrongly taken for a slide can be colour negatives with a steep gradation and no mask (cross-processed slide film, colour negative films without a mask) and negatives next to which bare light is measured as the film base; `slide_reject = false` is there for these. `slide_range = 0` switches the check off. Without a confirmed film base, only the slide check estimates the range over the film mask. That estimate has no effect on white balance.
17. **Tone measurements.** Every fourth pixel in both directions in the inner window is developed as in pass 2 up to and including black subtraction. Median linear brightness informs the exposure adjustment. To detect backlighting, FilmLab also measures bright areas and shadow detail. Contrast and saturation use the sRGB preview limited to 0–1. All measurements are repeated if the roll changes the calibration.
18. **Samples for the crossover and the look** (region 3). The density of the inner window is thinned in raster order to every s-th pixel, s = ⌈pixel count / 87,381⌉ (at most 1 MiB per frame), together with the density of the look grid from step 17 (inner window, every 4th pixel). Both are kept until the roll context (steps 3.3 and 3.4) and dropped afterwards. Until then the run needs about 1.3–2.3 MiB extra per file in the folder (100 files ≈ 130–230 MiB).

### 3. Roll context

Applies to the files of one batch that passed pass 1, in name order. Each input folder has its own batches: only frames of the same input folder are compared, so colour negatives never with BW negatives.

1. **Grouping by film base.** Film type and camera matrix must match. Signatures from step 2.14 must be closer than `hue_tol` (0.06). Two measured edges halve that tolerance, with mean base densities at most 0.10 apart after accounting for scan exposures when known. In a group every frame matches every other. If a frame matches frames which do not match each other, closeness decides: it stays with those whose signature is less than half as far away (`CLEARLY_CLOSER`). How far two frames are apart is the largest step on the best way across the frames between them: only a gap parts two films, the even spread of one film has none. A frame roughly in the middle of a gap is developed on its own, and so are the outermost frames of too wide a spread. For the rest only their compatibility with one another counts after that: single outliers do not break up a clear group, and a frame between two films does not join them. The order of the files does not matter. Remeasuring the edges can split a group further. Separate rolls with indistinguishable measurements cannot be reliably identified. *Several scans of one negative* count as one picture, in the grouping and wherever pictures of a roll have to confirm each other (steps 3.2, 3.4 to 3.7, exposure, contrast and saturation): their median forms one measurement. FilmLab recognises them by the density picture above the film base, also shifted, turned by 180° or mirrored: it must correlate by more than 0.96 and differ by less than 0.03 in the median. An exposure bracket of one subject remains separate negatives.
2. **Bright subjects.** A reliably measured edge keeps its own film base. Estimates may use the median of measured edges in the group or, if none exist, the lower quartile of estimates. Known scan exposures are factored out. A substitution (`fallback=yes`) requires a similar signature, more than `highkey_delta` (0.10) extra density in every channel and the largest shift at most `uniform_ratio` (2) times the smallest. For a blurred gap the threshold drops to at most 0.02 if there are measured edges and scan exposures are known, or if at least two measured edges agree within 0.02 density units.
3. **Contrast and saturation.** Statistics are taken after the final neutralisation and before exposure compensation. The top-up uses the median spread and chroma of the group, excluding frames with a substituted film base while others are available. See [Correction in detail](#5-correction-in-detail).
4. **Colour crossover.** FilmLab uses the frame's midtones. In normalised density x, green must be between 0.45 and 0.55 and the channel range below 0.12. At an estimated 200 or more such pixels in the inner window, red and blue use `k = ln(median green) / ln(median channel)` with medians limited to 0.05–0.95. Green stays at 1. Three or more measurements with at least 80% directional agreement per channel also give a group value from the medians. The group value limited to 1 ± `crossover_roll_limit` is multiplied by the square root of the frame-to-group ratio limited to 1 ± `crossover_limit`. Missing values count as 1. BW or `crossover_limit = 0` skips this step.

5. **Colour of the white point.** *Check within the picture:* if the brightest part of a colour negative is skin in flash light, skin would become white, and walls or grey hair would turn mint. FilmLab therefore searches the factors f on the density range of red and blue (0.88–1.08 in steps of 0.01) that make the most surfaces neutral. Counted are pixels of the inner window with 0.25 < x_G < 1 in ten brightness levels. Every level with more than 1% of these pixels has one vote, so that one large coloured surface does not decide. A correction is made only if almost nothing but red is missing: it sets in at f_red below 0.98 and is complete from 0.95 on, and f_blue must lie between 0.94 and 1.04 (complete from 0.96 to 1.02). The share `white_check` (0.75) of the deviation is taken out; the level of the white point stays. With fewer than 200 pixels, fewer than three levels or a result at the end of the search range the measured white point stands. A correction is named as `white: R x… B x…` in the description of the outputs. *Comparison with the roll:* the white point of a frame is the density of its brightest part, per channel. Its level (mean of the three channels above the film base) belongs to the frame, but the ratio of the channels belongs to the film – unless the brightest part is coloured (blue sky, a lamp): then the frame's own ratio would turn exactly that colour into white. In a group with ≥ 3 colour negatives, per frame: ratio r_c = d_hi_c / mean(d_hi) with d_hi = max(d_white − d_min_used, 0.05); roll value = median of r_c over the colour frames of the group (normalised to mean 1); used is roll value · clip(sqrt(r_frame / r_roll), 1 ± `white_limit` (0.10)), normalised to mean 1 again, times the frame's own level. BW frames, smaller groups and `white_limit = 0` keep the frame's own white point.
6. **Frame size and format of the roll.** All frames of a roll have the same size and format, unless the roll is mixed (a camera with a format mask, two cameras with the same film). A dark picture border (night sky, a black wall) looks like unexposed film, so a single frame is cut there, snaps to a smaller format or finds no frame at all; a gap that is not detected takes a strip of the neighbouring frame into the picture, which then snaps to a wider format. *Frame size of a format:* if a group has ≥ 3 confident frames of the same format and orientation (landscape/portrait) whose sizes lie within 3 % of their median, that median is the frame size of this format. *Format of the roll:* if at least 75 % of the group's confident frames have a format with a frame size, it is the format of the roll. Without such a majority (a mixed roll, a tie, a roll of two or three frames) the roll has none, and no frame is made like another format or rated uncertain because of it. Per frame: (a) a confident frame whose format has a frame size is compared to that size only (so the second format of a mixed roll stays untouched as soon as three frames show it). If it is smaller by more than 3 % in one direction and larger in none, it was cut and gets the frame size; the frame must contain the detected one completely. Otherwise it stays as it is; if it differs by more than 6 % in one direction, it carries the note „Bildgröße anders als die Rolle“ on the contact sheet (same format, other size: not a format error). (b) A confident frame with a format without a frame size is an outlier in a roll with a format. If it is smaller by more than 3 % in one direction and larger in none, it gets the roll's frame as in (a); that only adds picture. Otherwise the roll's frame would cut picture away and therefore has to show itself in the picture: a frame with the proportions of the roll is searched whose long side differs from the frame size by at most 3 % (every length in whole preview pixels) and whose four ends each lie on a strong edge (≥ 25 × typical edge value, ± 2 preview pixels) or right at unexposed film (rebate or gap, ± 2 preview pixels); among several the one with the strongest edges exactly at its ends wins, then the one with the strongest edges nearby, then the one nearest to the frame size. If it is found, it replaces the crop (note „Beschnitt aus der Rolle: 1:1 statt 6x7“). If it is not found, the frame's own crop stays but counts as uncertain (`crop=uncertain`, note „Beschnitt unsicher: 6x7 erkannt, Rolle hat 1:1“): whether the frame has another format or was detected wrongly cannot be told apart then. (c) An uncertain frame (whole film strip) gets the roll's frame if that lies on a clear edge at both ends in both directions inside it (≥ 2.5 × typical edge value). It is placed per axis with the edge profiles (step 2.11a): where a rising edge at the beginning and a falling edge at the end are strongest (± 2 preview pixels), without unexposed lines in the middle (that would be the gap to the neighbouring frame); the frame contains the detected one if that is shorter, and lies inside it if it is longer. A frame that cannot be placed in (a) or (c) stays as it is. The reason of the crop says `frame size of the roll (<format>) used instead of the frame's own (<format>)`, `format of the roll (<format>) found in the picture and used instead of the frame's own (<format>)` or `format (<format>) is not the roll's (<format>) and the roll's frame was not found in the picture: crop uncertain`. The roll is what one run develops together: frames that arrive later alone or in a small number have no majority and are not compared to the roll. This step is determined first: every frame that gets another frame this way goes through pass 1 once more with that frame (the film base stays the same), so that white point, crossover and look statistics come from the final crop and its inner window; only then do steps 1–5 follow. A crop from the file (step 2.2a) is a choice of the picture and no measurement: it counts neither for the frame size nor for the format of the roll, and the roll never changes it. Film base, white point and crossover of the picture take part in the roll context as for any other.
7. **Hints about the whole run.** *Scan exposure:* the film base is the brightest part of a negative. If its brightest channel lies, in the median of a group, below one eighth of the sensor range (10^−min(d_min) < 0.125), the run reports „Die Scans sind dunkel belichtet (der Filmrand nutzt weniger als ein Achtel des Sensorbereichs): länger belichten verringert das Bildrauschen.“ (the scans are exposed dark: a longer exposure lowers the noise); if it reaches 0.98, „Die Scans sind zu hell belichtet (der Filmrand ist übersteuert): kürzer belichten, sonst stimmen die Farben nicht.“ (the scans are exposed too bright: expose shorter, otherwise the colours are wrong). *Camera not square:* if the median of the edge differences (step 2.5) over at least 3 frames of the run differs from 0 by more than 0.4°, „Gegenüberliegende Bildkanten sind nicht parallel (um etwa X°): Die Kamera steht nicht genau senkrecht über dem Film.“ (opposite frame edges are not parallel: the camera does not stand exactly square above the film). *Crop uncertain:* if pictures were written with a crop that does not count as confident (step 2.11 or 3.6), „Bei N Bildern ist der Beschnitt unsicher: bitte prüfen (im Kontaktabzug orange markiert).“ (the crop of N pictures is uncertain: please check, marked orange on the contact sheet); in the log such a picture has `CHECK <file>` instead of `OK <file>`. *A slide?* If a picture was developed that the slide check (step 2.16) holds in doubt or – with `slide_reject = false` – takes for a slide, „<Dateinamen> sieht nach einem Dia aus (großer Dichteumfang) und wurde trotzdem als Negativ entwickelt: bitte prüfen. Dias werden nicht unterstützt.“ (the named files look like a slide, large density range, and were developed as negatives all the same: please check; slides are not supported; for several pictures „sehen … wurden“; at most 3 names are given, then „und N weitere“). The hints appear in the log (WARNING), in the console and, for „Negative entwickeln“, as additional lines in the result window; they change nothing in the pictures.

### 4. Pass 2: development and output of every file

At full resolution, in parallel; the steps of one file run in this order.

1. **Loading.** As in pass 1, step 1, but at full resolution and with balanced channels: for the demosaicing every channel is raised to the level of the strongest one (factor = transmission of the film base `d_min_used` in the strongest channel divided by that in the channel, at most 16) and scaled back afterwards. The values stay the same; but next to strong channels the demosaicing reconstructs a weak one with errors as large as its signal, which show as single wrong pixels after the inversion. Values up to the film base are untouched; brighter ones (bare light beside the film) may be limited in the raised channels.
2. **Density and alignment.** Density is −log10(max(T, 1/65535)) per channel. Deskewing and any perspective correction are combined in one mapping. Lanczos interpolation is limited to the local 3 × 3 range to avoid overshoot. The canvas expands when needed to preserve all four original corners of the scan in the DNG. The measurement windows and the crop move by the same offset.
3. **Neutralisation and channel normalisation.** `d_min_used` = film base from the roll context, `d_white` = white point from the roll context (step 3.5), else the one from pass 1. Per channel d_hi = max(d_white − d_min_used, 0.05), D_target = mean of the three d_hi, D_norm = max(D − d_min_used, 0) · D_target / d_hi. Subtracting the film base removes the orange mask; the scaling gives all three channels the same density range, so film base and white point become neutral.
4. **Crossover and linear light.** x = D_norm / D_target per channel, x' = x^k_c with k from step 3.4 (film base 0 and white point 1 stay fixed, only the mid-tones move), then Y = 10^((x' · D_target − D_target) / γ) with γ = `gamma_color` (0.6) or `gamma_bw` (0.65) depending on the input folder (colour or BW). The white point becomes 1.0, the film base the darkest value. The correction is part of the inversion, not of the look: DNG, TIFF and JPEG all contain it.
5. **Frame.** The frame is the one from the roll context (step 3.6), else the one from pass 1.
6. **Orientation.** First mirror horizontally (`mirror`), then rotate clockwise by `rotate`; the crop rectangle follows.
7. **Black point** (region 3). b = 0.5th percentile of the luminance (mean of the channels, every 4th pixel) in the inner window of the oriented crop. If 0 < b < 0.99: Y = (Y − b) / (1 − b), the same offset for all channels. The values are not limited here: what lies above the white point stays above 1, what lies below the black point below 0 (for the DNG).
8. **BW.** For BW frames the three channels are combined into one, weighted by the transmission of the film base per channel: weight_c = 10^−d_min_used_c, normalised to sum 1. The three channels of a silver image show the same picture, but a channel that gets less light through film base, lamp and sensor is noisier.
9. **Colour space.** The linear positive retains the headroom of each camera channel. The normalised camera matrix maps neutrals to neutrals. An unusable matrix triggers a warning and an identity fallback. BW uses the grey value from step 8. All three BW outputs have three RGB channels with identical values.
10. **Exposure and contrast.** Exposure compensation applies the same factor to every linear channel of a pixel. When lifting tones, FilmLab checks which channel reaches white first in camera RGB and linear sRGB. The conversion to ProPhoto RGB uses weighted averages of the sRGB channels, so this also protects the upper limit in ProPhoto RGB. Exposure compensation can be disabled separately for the DNG. FilmLab then applies contrast and saturation in sRGB and converts back to linear camera values. Values outside 0–1 retain their distance from the boundary.
11. **Development record.** Each output embeds a machine-readable ASCII line in `ImageDescription`. JPEG also includes it in `UserComment`. It records the program version, film type, source of the film base, `dmin`, `dwhite`, gamma, layer correction `k`, black point, colour matrix or BW weights, contrast and saturation. The `alignment` matrix includes translation before mirroring and rotation. `crop_xywh` gives the top left corner, width and height in the final orientation. The record includes effective exposure, grain reduction and sharpening strengths, compensation in stops (`ev`), additional shadow adjustment (`shadow_lift`), contrast protection in shadows and highlights (`shadow_protection`, `highlight_protection`), encoding and JPEG quality when applicable. `ev` specifies the correction before fading in the shadows and highlights. In DNG both detail strengths are always zero. Turning DNG compensation off also sets all exposure values to zero. The crop reason comes last.
12. **DNG** (`dng = true`). The entire aligned positive is stored as linear camera RGB. The default float16 format uses lossless Deflate compression with a floating-point predictor and 256 × 256 pixel tiles. Negative shadows and highlights above 1 are retained within the representable range. Some programs may clip negative values when opening the file. `dng_finder_preview = true` selects an uncompressed uint16 image limited to 0–1 for compatibility with Finder. The first page carries the cropped 8-bit sRGB preview up to 1024 pixels on the long side. The SubIFD holds the full image. ColorMatrix1 is normalised for D65, AsShotNeutral is (1, 1, 1), BaselineExposure is 0 and the profile curve is linear. The embedded Camera Raw crop can be reset in Lightroom or Camera Raw to reveal the whole frame. Grain reduction and sharpening never affect the DNG or its preview.
13. **Detail and TIFF.** Both TIFF and JPEG can smooth grain in low-contrast 3 × 3 neighbourhoods. A local range of 0.12 or more in any channel, measured in sRGB steps, protects an edge, also in the shadows. Optional sharpening then increases fine contrast within the local range. Both strengths are independent and default to 0. TIFF stores the crop in ProPhoto RGB with 16 bits per channel and an embedded ICC profile. The camera matrix and Bradford adaptation from D65 to D50 map the linear data into the target gamut before clipping and ProPhoto encoding. Deflate compression with prediction preserves all 16-bit values.
14. **JPEG.** The full-resolution crop is encoded as 8-bit sRGB with an embedded sRGB profile and full chroma resolution (4:4:4). `jpeg_quality` defaults to 95 out of 100.
15. **EXIF.** If exiftool is available, the metadata of the RAW is copied into every output, namely into its temporary file before that gets its name (step 16): the EXIF tags from IFD0, ExifIFD and GPS to the place the standard gives them (`-EXIF:all<IFD0:all` etc.; many RAW formats keep e.g. the date of the picture in IFD0), everything else (XMP, IPTC) to its own place (`-all:all --EXIF:all`). Not copied are IFD1 (it describes the camera's thumbnail, which is not taken over), InteropIFD and the IFDs of the raw data, as well as MakerNotes, Orientation, ImageDescription, UserComment, ICC profile, Software, ImageWidth/ImageHeight, ExifImageWidth/ExifImageHeight, ColorSpace, WhitePoint, PrimaryChromaticities, Gamma and PrintIM (they describe the RAW or the camera's JPEG, not the cropped picture), tags whose value is undefined (FNumber 0/0 for a lens without contacts), a GPS block without a position, Camera Raw settings (`XMP-crs`) and the DNG-specific colour, rendering and raw-data tags (`DNG_TAGS` in `fileio/exiftool.py`), so that a DNG used as input never writes its camera matrix, profile, calibration, black/white levels or crop into our DNG: DNGVersion, DNGBackwardVersion, DNGPrivateData, DNGAdobeData, UniqueCameraModel, LocalizedCameraModel, ColorMatrix1, ColorMatrix2, ColorMatrix3, CameraCalibration1, CameraCalibration2, CameraCalibration3, CameraCalibrationSig, ReductionMatrix1, ReductionMatrix2, ReductionMatrix3, ForwardMatrix1, ForwardMatrix2, ForwardMatrix3, CalibrationIlluminant1, CalibrationIlluminant2, CalibrationIlluminant3, IlluminantData1, IlluminantData2, IlluminantData3, AnalogBalance, AsShotNeutral, AsShotWhiteXY, AsShotICCProfile, AsShotPreProfileMatrix, AsShotProfileName, BaselineExposure, BaselineExposureOffset, BaselineNoise, BaselineSharpness, LinearResponseLimit, DefaultBlackRender, NoiseProfile, ProfileName, ProfileCopyright, ProfileEmbedPolicy, ProfileCalibrationSig, ProfileDynamicRange, ProfileGroupName, ProfileType, ProfileGainTableMap, ProfileGainTableMap2, ProfileHueSatMapDims, ProfileHueSatMapData1, ProfileHueSatMapData2, ProfileHueSatMapData3, ProfileHueSatMapEncoding, ProfileLookTableDims, ProfileLookTableData, ProfileLookTableEncoding, ProfileToneCurve, RawToPreviewGain, MakerNoteSafety, OpcodeList1, OpcodeList2, OpcodeList3, ActiveArea, MaskedAreas, BlackLevel, BlackLevelRepeatDim, BlackLevelDeltaH, BlackLevelDeltaV, WhiteLevel, LinearizationTable, ShadowScale, BayerGreenSplit, AntiAliasStrength, ChromaBlurRadius, BestQualityScale, DefaultScale, DefaultCropOrigin, DefaultCropSize, DefaultUserCrop, ColumnInterleaveFactor, RowInterleaveFactor, RawImageDigest, NewRawImageDigest, OriginalRawFileData, OriginalRawFileDigest, RawImageSegmentation, ColorimetricReference, CacheVersion, EnhanceParams, DepthFormat, DepthNear, DepthFar, DepthUnits, DepthMeasureType, SemanticName, SemanticInstanceID, JXLDistance, JXLEffort, JXLDecodeSpeed; thumbnails and previews of the RAW are not copied (a file manager would otherwise show the negative): JPEG and TIFF carry no embedded thumbnail, the DNG its own preview of the developed picture; Orientation is set to 1, and ColorSpace to sRGB for JPEG and to “Uncalibrated” for the embedded ProPhoto profile in TIFF. The JPEG gets the tags its standard requires: ExifImageWidth/ExifImageHeight with the size of the picture itself and YCbCrPositioning (centred). The TIFF gets FlashpixVersion and no ComponentsConfiguration (that belongs into a JPEG only). For TIFF, `exiftool -validate -warning -a` may flag Deflate compression and, when copying a GPS position, the absence of the optional GPSProcessingMethod. FilmLab leaves missing values unset. The camera name in the DNG is "maker model"; if the model names the maker already (Canon / Canon EOS R5), it appears only once. If exiftool fails, the output is created with the directly embedded basic data, and the log names the missing copy. Damaged or unreadable camera data in the RAW does not prevent development either; only the affected details are then missing.
16. **Writing.** Every file is first written as `.<name>.tmp.<pid>.<random><extension>` next to the target, written completely, given its metadata (step 15) and flushed to the disk (fsync). Only then does it get its name in one step, and the program records the proof of the finished file (step 18); a half-written file never has the final name. The name is given exclusively (hard link, otherwise an empty placeholder file that is replaced): a file that has appeared under this name in the meantime is never replaced. In that case all enabled outputs of this picture get the next free name (up to 5 attempts).
17. **Archive.** The original and its sidecar (`<name>.xmp`; a DNG has none) are moved to `Archiv/` as a pair. If several RAWs of one name stem share a sidecar (`picture.arw`, `picture.nef`), it goes with the last of them. Only the RAW that was developed is archived: before the analysis the program notes which file it is and compares that before archiving. If it has been replaced by a new scan of the same name or changed in the meantime, the run reports no success for it, removes only the outputs that are provably its own, and the new scan stays unchanged in the input folder and is developed by the next run. First both get hidden names in the input folder (`.<name>.claim.<pid>.<random>`): a new scan that arrives under the same name or overwrites it during the move is therefore a file of its own, stays there and is developed by the next run. If one of the two files cannot be renamed, nothing is moved. In the archive both get the first name stem that has room for both (`<name>`, `<name>_2` …); a RAW without a sidecar does not take a stem for which a foreign `.xmp` lies there. The name is given exclusively, also when two runs use the same archive at once: on the same drive by a hard link, without hard links (exFAT, some network drives) by renaming onto a name reserved with an empty file beforehand. To another drive each file is first copied as `.<name>.tmp.<pid>.<random>` into `Archiv/`, secured on the disk (macOS: `F_FULLFSYNC`; where the file system does not know it and on the other systems `fsync`) and compared with the original over its whole content (checksum); only a copy that equals the original gets the name and is compared under it once more. After that the entry in the archive folder is secured as well, as far as the file system allows it. Only when both files are provably and securely in the archive are the originals deleted; if securing reports a write error, they stay in the input folder. If something fails before that, the pair stays in the input folder and the file counts as failed, for example for a copy that differs („Die Kopie stimmt nicht mit dem Original überein oder ließ sich nicht prüfen. …“ – the copy does not match the original or could not be checked) or a file changed meanwhile („Die Datei wurde während des Verschiebens verändert …“ – the file was changed while it was moved); the outputs already written are removed as in step 18. After any error or interruption the pair gets its names back, or, if another file has the name by then, together the next free stem (`<name>_2`); the message then names the new name. If that fails too, the hidden names stay and the next run or the service tries again; the same if the program was killed. Depending on the moment of an interruption a file is then both in the archive and in the input folder (also the sidecar alone); nothing is deleted by that. If the input file or its sidecar is a symbolic link, it is neither developed nor moved: it stays in the input folder, and a message asks for the file itself to be copied there. Limits: a program that already has the file open can still change it under the hidden name, and without hard links a short moment remains between reserving and renaming. Only now does the file count as done (log line `OK <name> - <description>`). The pair goes to `_Fehler/` (step 18) the same way.
18. **Errors.** If something in steps 1–17 fails, the outputs of this file already written are deleted again – but only files that provably still are the ones the program wrote. For every output the program notes while writing which file it was (drive, the file system's file number, size, modification time and time of the last status change) and compares that before every deletion; the file name alone is never enough. A file that was replaced or changed in the meantime (also with the same size and the same modification time), a link under the name and a file whose state cannot be read stay; in doubt the file stays. The proof covers the finished file including its metadata (step 16): if archiving fails, even several times in a row, no additional set of outputs stays in `Fotos/`. If a file cannot be deleted, it stays; the error reported remains the original one. If the file itself is at fault (unreadable or damaged RAW, a JPEG that cannot be encoded, any other error in analysis or development), the original moves to the subfolder `_Fehler/` of its input folder (the same way and with the same safeguards as into the archive, step 17: exclusively under a free name, a file put there in the meantime is never replaced) with a text file `<name>.txt`: „<name> konnte nicht verarbeitet werden.“, „Grund: …“ (plain German: unreadable or damaged RAW, RAW of a camera without colour filters, picture looks like a slide, picture already developed by this program, otherwise „Unerwarteter Fehler.“), „Technisch: …“ (exception text) and „Zeitpunkt: …“. For a slide the technical line is German as well and names the measured values: „sieht nach einem Dia aus (Dichteumfang in Rot 2,31, Grenze 1,70, Orangemaske 0,17); Dias werden nicht unterstützt“ (looks like a slide: density range in red, limit, orange mask; slides are not supported); the same line follows the file name in the console and in the log. If the cause lies in the environment – a file system error (no space left, no permission, read-only, read/write error, folder or drive gone) or too little memory (also in LibRaw) –, the original stays unchanged in the input folder; this also applies when the RAW could not be read for one of these reasons. One faulty file never stops the batch; only a full disk or a folder or drive that disappears during the batch (e.g. a disconnected external drive; before each file the batch checks that the input folder, `Fotos/` and `Archiv/` are still there) ends the batch: the remaining files stay untouched in the input folder, finished files stay finished; in a run via „Negative entwickeln“ or `rffilmlab run` the other input folder then waits as well, in the service after a full disk. The message is then „Kein Speicherplatz mehr frei. Verarbeitung angehalten: …“ (no space left, processing stopped) or „Ordner oder Laufwerk nicht mehr erreichbar – ist das Laufwerk angeschlossen? Verarbeitung angehalten: …“ (folder or drive no longer reachable – is the drive connected? processing stopped). A RAW deleted from the input folder during the batch is skipped quietly (only a log line `SKIPPED <name>`; no error, no notice). Any other error that occurs while one of these three folders is missing also counts as an error of the environment; `_Fehler/` is never re-created in a folder that has disappeared. If the program is ended in the middle of a file (update, logout, power loss), its RAW is kept (during the move under the hidden name of step 17). Of the outputs of this file already written, the next run deletes those that are still exactly as they were written and develops the picture again (one marker per file in work in the app data folder under `pending/`; it names only the outputs that were really written, each with the proof of the file written, and the temporary files, and applies to exactly this RAW: if the RAW has another size or modification time by now, nothing is deleted). Here too only what provably still is the file the program wrote, directly in `Fotos/`, is deleted: if another file has the name of an output by now, it stays, the unchanged other outputs are removed, and all formats of the picture together get the next free name. A marker without a complete proof (file names only, a damaged entry) deletes nothing. If the state of an output cannot be read or the deletion is refused, the file stays, the log warns, and the marker stays for the next run, which compares again.

After the batch: log summary, console output `N umgewandelt, M fehlgeschlagen` (converted, failed; both input folders together) (exit code 1 if anything failed) and, for files that stayed in the input folder because of the environment, a line with the reason, e.g. „Kein Speicherplatz mehr frei. Verarbeitung angehalten: 3 Fotos fertig, die übrigen Negative bleiben im Ordner „Negative Farbe“.“ (no space left; processing stopped, 3 pictures done, the other negatives stay in the folder „Negative Farbe“) or „Keine Berechtigung zum Schreiben/Lesen. 1 Negativ bleibt unverändert im Ordner „Negative Farbe“; 11 Fotos fertig.“ (no permission; 1 negative stays unchanged, 11 pictures done). The messages call the input folder of the batch by its name. Notification „N Fotos fertig, M Fehler“, after errors with „– Details in Negative Farbe/_Fehler“ (the input folder with the failure); if files stayed because of the environment, it shows that reason instead, followed by the number of files in `_Fehler`. It appears if `notify = true` and something was processed; watch mode does not show the same reason again as long as no picture gets done.

### 5. Correction in detail

**Exposure.** FilmLab compares median linear brightness to 18% grey. With two or more measured bases it uses the median of those frames for them, shifted by at most one third of a stop towards 18%. It compensates for about 40% of a small discrepancy, smoothly approaching a limit of ±0.5 stops. `exposure_compensation` scales this adjustment. It fades out smoothly in the deepest shadows and brightest highlights.

**Backlit shadows.** A small window can be the brightest part of the picture and still fall outside the 95th percentile. FilmLab also measures how often neighbouring samples are much brighter than the median. All four samples in each 2 × 2 patch must agree. For broader lights, the distance between the median and the 95th percentile also contributes. The adjustment requires deep shadows with measurable detail above film base. FilmLab averages 4 × 4 samples during measurement to distinguish texture from grain.

The additional tone curve can lift shadows by more than half a stop. The same curve applies throughout the picture. It follows the brightness of the pixel and not its darkest colour channel: a room in warm or cool light is lifted about as much as one in neutral light. The order of brightnesses is kept. Black and white stay fixed and all channels of each pixel share a common gain. `exposure_compensation` controls exposure, shadow recovery and the associated contrast protection together. `dng_exposure_compensation = false` disables all three for the DNG and its preview.

**Contrast and saturation** apply to all formats.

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
| S-curve | y = (1 − s) · x + s · x² / (x² + (1 − x)²), for sRGB-encoded luminance | – |
| Saturation (colour only) | sat = min(`MAX_TOTAL_SATURATION`, `saturation` · clip(1 + `SAT_GAIN` · (`CHROMA_TARGET` − chroma), 1, `MAX_SATURATION`)) | `CHROMA_TARGET` = 0.10, `SAT_GAIN` = 1.5, `MAX_SATURATION` = 1.15, `MAX_TOTAL_SATURATION` = 1.6 |
| Chroma weighting | c = largest − smallest channel; factor = 1 + (sat − 1) · (1 − clip(c / `CHROMA_FULL`, 0, 1)); y = L + (x − L) · factor | `CHROMA_FULL` = 0.5 |

The S-curve keeps 0, 0.5 and 1 unchanged. Without exposure compensation, its slope is 1 + s at the centre and 1 − s at both ends. When FilmLab raises the shadows, it reduces the subsequent darkening by the S-curve. When it lowers exposure, it reduces the brightening of light tones. The transition fades out smoothly over 0.125 sRGB units beyond the midpoint. A common reference helps preserve the spacing of bracketed exposures.

Colour images use the curve on encoded luminance. All linear RGB channels share one gain, which fades as the brightest channel approaches white. This preserves colour ratios during contrast correction. Only pale pixels receive the full saturation increase. Raster values are limited when written in their respective output colour spaces.

The exposure setting leaves the white balance unchanged. A single frame without a reliable reference cannot unambiguously distinguish a dark scene from an exposure error.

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
- No automatic dust or scratch retouching. Fine lines, reflections and stars can resemble defects.
- Grain reduction and sharpening affect TIFF and JPEG only when their respective strengths are greater than 0.
- Perspective correction is off by default. Without reliable edges, perspective stays unchanged even if the option is enabled.
- No per-picture manual adjustments except a crop set beforehand (step 2.2a) and no user interface; fine-tuning is done afterwards in the DNG with an editor of your choice.
- No slide film (positives) and no film-stock profiles. A scan in the input for colour negatives that looks like a colour slide is not developed and ends up in `_Fehler/` with that reason; in doubt it is developed and marked (step 2.16). The check does not recognise every slide (little contrast, one colour only, BW slides, night shots, silhouettes) and can take a colour negative for a slide: one with a steep gradation and no orange mask (slide film developed as a negative, films without a mask) or one that is overexposed by about three stops and shows a bright subject (`slide_reject = false`). The limit `slide_range` rests on a model and on real negatives; it has not been tried on real slides. The reserve is small: the largest red range measured on a real colour negative is 1.32, the doubt begins at 1.4.
- No RAW files from cameras without colour filters (monochrome sensor): they end up in `_Fehler/` with that reason.
- If one scan shows several frames, only the widest frame is output.
- Hidden boundaries, heavily rounded apertures and large areas of bare light can make the picture indistinguishable from its border. Check flagged crops on the contact sheet. The full image remains available in the DNG.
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

`Fotos/` contains one file per enabled format for each RAW. An example of `<name>` is `Repro_2026-12-19_09-03-07_1`.

| File | Content | Crop | Colour | Correction | Size per megapixel |
|------|---------|------|--------|------------|--------------------|
| `<name>.dng` | linear, float16 Deflate not limited to 0–1 (or uint16 uncompressed, 0–1), embedded preview | full scan, crop as resettable setting | camera RGB with colour matrix and linear profile | independent exposure switch, no grain reduction or sharpening | about 3.6 MB (uint16: about 6.1 MB) |
| `<name>.tif` | 16 bits per channel, Deflate | cropped | ProPhoto RGB with ICC profile | section 5 and optional detail | about 3.3 MB |
| `<name>.jpg` | 8 bits per channel, quality 95, 4:4:4 | cropped | sRGB with ICC profile | as TIFF | about 0.3–0.5 MB |

File size depends on resolution and image content. All formats of a scan use a common stem `Repro_YYYY-MM-DD_HH-MM-SS_C`. The date and time come from the scanning camera. Counter `C` starts at 1 for each second. If any extension is already taken, the whole set moves to the next free number. Without a usable capture time the original stem is retained, adding `_2`, `_3` etc. as needed. Originals in `Archiv/` keep their names whenever available.

### Metadata

If exiftool is available, every output (DNG, TIFF, JPEG) takes over the metadata of the RAW (step 4.15). This includes, as far as the camera records them, the serial numbers of camera and lens, the owner name and the GPS position. If you pass pictures on and do not want that, remove these entries from the copy you pass on beforehand, for example with exiftool:

```bash
exiftool -overwrite_original -gps:all= -SerialNumber= -LensSerialNumber= -OwnerName= picture.jpg
```

All formats retain their development records and the capture data supplied by LibRaw when exiftool is unavailable or the metadata copy fails. FilmLab includes available values for capture time, exposure time, aperture, ISO and focal length. For TIFF-based RAWs, it also reads make and model from the main directory where available. Other metadata such as GPS require exiftool. `exiftool -validate` may flag TIFF Deflate compression or the DNG main image pointer type.

### Contact sheet

With `contact_sheet = true`, a run that develops pictures creates a contact sheet in `Fotos/`. A manual run includes both input folders on the same sheet. In watch mode each set of new files in one input folder is a separate run. Its name `_Kontaktabzug JJJJ-MM-TT HH-MM.jpg` uses local time at the end of the run and a counter when needed. Each picture appears once with its file name. The thumbnail comes from the JPEG, embedded DNG preview or colour-managed TIFF, in that order. The sheet fits up to six 320 × 240 pixel thumbnails in each row. Over 300 pictures are split into numbered parts in name order.

An orange border and a German note beneath the picture identify items to check. For example, “Beschnitt prüfen – linke Bildkante unsicher” means the left edge is uncertain. Notes wrap to preserve all reasons, including the film-base source, differing formats and mismatches with the selected film type. A supplied crop alone gets an informational note without a frame. Errors writing the sheet are logged and leave individual outputs intact.

### Why this crop?

Every frame states the reason for its crop and rotation, in the log and in the files. With `-v` the console shows one line per file, the log file always has it (INFO):

```
scan_0001.ARW: crop 6178×6178 — rotated 0.54° (frame edges); snapped to 1:1; width: left edge + right edge anchored, excess 4.3 % of the width taken from the left
```

The size is the output size in pixels. The reason lists, in this order and only what applies: the rotation (`rotated 0.54° (frame edges)`, `rotated 0.21° (film outline)`, `not rotated (abs angle 0.12° < 0.2°)`, `rotated pass uncertain, kept unrotated`), `bare light (no film) ignored for the film base`, `translucent holder strips removed (left 4.2 %, right 7.3 % of the image side)`, `patches of bare light inside the film (perforation?): …`, the format (`snapped to 3:2` or `no format (crop uncertain, full film area kept)`) and per axis which frame borders were anchored and where the excess was taken (`height: bottom edge anchored, excess 3.2 % of the height taken from the top`). If the roll context replaced the frame, `frame size of the roll (3:2) used instead of the frame's own (6x7)` or `format of the roll (1:1) found in the picture and used instead of the frame's own (6x7)` follows; if it only rated it uncertain, `format (6x7) is not the roll's (1:1) and the roll's frame was not found in the picture: crop uncertain`. A crop from the file has `crop taken from the file` as its only reason (step 2.2a). Sizes in the reason are percent of the image side along that axis. The same text is written into the image description of the DNG, TIFF and JPEG after `crop: ` (e.g. in the exiftool `ImageDescription`; the degree sign appears as `deg` there).

The log file and the files carry reason and description in this English wording. The console shows both in German: the line above as `scan_0001.ARW: Zuschnitt 6178×6178 — um 0,54° gedreht (nach den Bildkanten); Format 1:1; Breite: Kante links und rechts verankert, Überschuss 4,3 % der Breite links abgenommen`, the description after „Fertig:“ as `rffilmlab 26.12.0 | Farbe | Filmbasis 0,415 / 0,437 / 0,908 | Filmbasis aus dem Bild | Zuschnitt 1:1 | Farbübergang: R ×1,102 B ×0,874 (Bild und Rolle)`.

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
| `rffilmlab config init --negative PATH --photos PATH --archive PATH [--negative-bw PATH] [--off SWITCH]… [--expert-reset]` | Write the complete configuration with these folders (`--negative`: input for colour negatives; `--negative-bw`: input for black-and-white negatives, if not given `Negative SW` beside the input folder for colour negatives the configuration names); an existing one keeps its folders and values and only gets missing keys. `--off` (repeatable) sets `dng`, `tiff`, `jpeg`, `contact_sheet`, `service` or `update_check` to `false`; `--expert-reset` sets every [expert threshold](#expert-thresholds) to its default. Creates the configured folders; prints `config=`, `status=created\|completed\|kept` (newly written, completed, unchanged), `negative=`, `negative_bw=`, `photos=`, `archive=` and per switch `<switch>=true\|false` |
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
| `run --tiff` / `--no-tiff` | Overrides `tiff` |
| `run --jpeg` / `--no-jpeg` | Overrides `jpeg` |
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
- **Bright corners.** Check the uniformity of the light source and the aperture used during capture. FilmLab applies no spatial lighting correction.
- **Hint „Die Scans sind dunkel belichtet“ or „… zu hell belichtet“:** adjust the exposure when photographing the negatives (step 3.7); the pictures of this run are developed all the same.
- **A negative lies in `_Fehler/` with „sieht nach einem Dia aus“, or the run reports „… sieht nach einem Dia aus … bitte prüfen“:** the picture has an unusually large density range (step 2.16). If it is a black-and-white negative: it belongs into `Negative SW/`, where this check does not exist (the reason file says so: „Schwarzweiß-Negative gehören in den Ordner für Schwarzweißfilm: Dort gibt es diese Prüfung nicht.“). If it is a colour negative: set `slide_reject = false` (the picture is developed and only marked) or switch the check off with `slide_range = 0`, and put the file from `_Fehler/` back into the input folder. If it is a slide: slides are not supported.
- **A black-and-white film has a colour cast, a colour film is grey, or the contact sheet says „sieht schwarzweiß aus“ or „sieht farbig aus“:** the film was in the wrong input folder; the folder decides how it is developed. Move the RAW files from `Archiv/` into the right folder (`Negative SW/` for black-and-white film, `Negative Farbe/` for colour film); the new results get the next free number, the existing ones stay. If the folder is right (e.g. a nearly colourless subject on colour film), there is nothing to do.
- **Crop wrong:** in the DNG the crop can be reset in Lightroom/Camera Raw. `crop=uncertain` in the description means: the detection was not sure and used the whole film strip, or the frame has another format than the clear majority of its roll and keeps its own crop (step 3.6); the reason after `crop: ` says which case it is. Or set the crop by hand beforehand and process the RAW again (section „Folders and daily use“).
- **Incomplete camera metadata.** `rffilmlab service status` shows the path to exiftool. If `exiftool_path` is set, only that path counts. Otherwise FilmLab checks `PATH` and then the app data folder. Install exiftool or correct `exiftool_path` if needed.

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
