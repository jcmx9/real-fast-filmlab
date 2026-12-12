# Changelog

All notable changes are documented in this file.
Format based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added
- A crop set by hand beforehand is taken over: the Camera Raw crop of the file (`crs:HasCrop` with `CropTop`, `CropLeft`, `CropBottom`, `CropRight`, `CropAngle`; embedded in a DNG, in the sidecar `<name>.xmp` for every other RAW) replaces the frame search for that picture, rotation included; all measurements run inside it, the film base is also taken from the clear film beside the picture the crop lies in (a crop set to the picture shows none). Log and contact sheet say „Zuschnitt aus Datei übernommen“ (on the contact sheet as plain information, without the orange mark of pictures worth checking); the DNG keeps the full scan with the crop as a resettable setting; the sidecar moves to `Archiv/` (or `_Fehler/`) with its RAW, and a run waits until it is written. A crop whose values give no picture (empty, outside the picture, no numbers) is reported and replaced by the automatic one. Without a crop every output is the same to the byte as before. The roll context never changes such a crop and does not count it for the roll's format
- A DNG this program wrote is not developed again as if it were a scan: it goes to `_Fehler` with that reason
- A scan that looks like a colour slide is no longer developed as a negative: it goes to `_Fehler` with that reason, in German also in the console and the log. The check measures what the lamp of the scan cannot change: the density range in red above the film base (a colour negative is flat there, a slide is not); from `slide_range` (1.7) on it is a slide. Down to 0.3 below, a picture without orange mask (`slide_mask`) is in doubt: it is developed, marked „Dia?“ on the contact sheet and named in a hint of the run. `slide_reject = false` develops and marks slides instead of rejecting them, `slide_range = 0` switches the check off. The check runs in the folder for colour negatives only; a picture there that shows no colour anywhere is not taken for a slide, and the reason of a rejected file says that black-and-white negatives belong into the folder for black-and-white film
- Roll context: a frame that came out in another format than the clear majority of its roll (at least 75 % of the confident frames of the group, at least 3 of 4) no longer passes as confident. If a frame in the roll's format shows itself in the picture (strong edges or unexposed film at all four ends, at most 3 % from the roll's frame size), it replaces the crop, with the note „Beschnitt aus der Rolle: 1:1 statt 6x7“ on the contact sheet; otherwise the frame keeps its own crop but counts as uncertain (`crop=uncertain`, note „Beschnitt unsicher: 6x7 erkannt, Rolle hat 1:1“). Mixed rolls, ties and rolls of two or three frames are left alone
- Contact sheet: a picture in the roll's format whose size differs from it by more than 6 % carries the note „Bildgröße anders als die Rolle“
- A run that wrote pictures with an uncertain crop says so („Bei N Bildern ist der Beschnitt unsicher: bitte prüfen …“, console and result window); the log has `CHECK <file>` for them instead of `OK <file>`

### Changed
- Colour pictures no longer get more saturation than the film gives: the default of `saturation` is 1.0 instead of 1.15. A pale picture still gets the measured top-up; an existing configuration keeps the value written in it
- The crop cuts less of the picture and keeps the proportions of the frame. The safety margin was 1 % of the longer side at all four ends (a 3:2 frame gave a crop of 1.517:1); now each end loses only as much as clear film (a rest of bar or rebate) stands inside the frame there, both directions the same share, so 3:2 stays 3:2. On the real scans at hand the most heavily cut end of a picture loses a median of 0.47 % of its side. The new expert key `crop_inset` (0–0.1, default 0.01) is the largest margin per end; `rffilmlab config init` adds it to an existing configuration
- The input folder decides whether scans are developed as colour or as black and white; nothing is guessed from the picture any more. There are two input folders: `negative_dir` for colour negatives (a new installation creates `Negative Farbe`) and the new key `negative_bw_dir` for black-and-white negatives (`Negative SW`); `Fotos` and `Archiv` are shared, each input folder has its own `_Fehler` and its own lock, and all four folders must differ. `rffilmlab config init` adds the key to an existing configuration and creates the folder beside its colour input (another place with `config init --negative-bw PATH`) and prints `negative_bw=`; `run --negative-bw PATH` overrides it. The service watches both folders, „Negative entwickeln“ and `rffilmlab run` work through both, colour first; the installers put the shortcuts „Negative Farbe“, „Negative SW“ and „Fotos“ on the desktop. The automatic colour/black-and-white decision per picture and the roll majority are gone; the roll context compares only frames of the same input folder. `bw_threshold` is now the limit of two contact-sheet hints: „sieht farbig aus“ (a picture in the black-and-white folder shows clear colour) and „sieht schwarzweiß aus“ (a picture in the colour folder shows no colour anywhere); the picture is developed as its folder says all the same. Self-check: folders, free space and new files in `_Fehler` cover both input folders
- „Negative entwickeln“: after failures the result window names the `_Fehler` subfolder of the input folder („… Details im Unterordner „_Fehler“ des Eingangsordners.“)
- Roll context: without a clear majority format (a mixed roll, a tie) a confident frame that looks cut is no longer widened to the frame size of another format; a cut frame gets the frame size of its own format, also for the second format of a mixed roll
- Log: the last line of a batch reads `Batch finished: N developed, M failed`
- Everything the console shows is German: the help (usage line `Aufruf:`, `[OPTIONEN]`, the kind of a value such as `PFAD`, `[erforderlich]`), every message for a wrong call including the suggestions (`Gemeint ist vielleicht --photos.`), error lines (`Fehler: …`), the messages of a run (`Fertig: …`, `Lauf beendet: …`) with the processing description in them (`Farbe | Filmbasis … | Zuschnitt 1:1`), the reason of a crop shown with `-v` (`um 0,54° gedreht (nach den Bildkanten); Format 1:1; …`) and the reason of a failed file (the plain reason of its `.txt` instead of the technical one). All of click's and typer's texts, all log messages and every part of description and crop reason have their German wording in one place (`cli_text.py`); tests fail when a new one has none. The log files and the description in the output files stay English; with `--summary` an error line still starts with `Error: `, the marker the launchers look for
- Metadata: EXIF tags of the RAW go to the place the standard gives them, wherever the RAW has them (NEF and other TIFF/EP formats keep the date of the picture in IFD0). No longer copied: IFD1 (tags of the camera's thumbnail, which was never copied), InteropIFD, WhitePoint, PrimaryChromaticities, Gamma and PrintIM (they describe the camera's own JPEG), tags with an undefined value (FNumber 0/0 for a lens without contacts) and a GPS block without a position

### Fixed
- Moving a negative to `Archiv/` or `_Fehler/` is secured against errors and interruptions. A copy to another drive is compared with the original byte for byte before it gets its name; a copy that differs is discarded and the original stays in the input folder. Under its final name the copy is compared once more; the original is only removed while that file provably holds it. An original that another file replaces while it is being copied is saved from the open file under a visible RAW name that is never removed (incomplete if writing it breaks off). The old name is only removed while it still stands for the file that was secured: a new scan that arrived under the same name in the meantime (also with the same size and modification time) stays untouched, and so does a file that was changed. After an error the new name is only given back while the original still has its old one, so an interruption right after the deletion or the rename leaves the file in the archive. A name somebody else took in `Archiv/` or `_Fehler/` in the meantime is never overwritten or removed. The clean-up of old temporary files only deletes files with exactly the program's own temp names; a file that merely looks temporary (`.film.tmp.scan.arw`) stays. In `Archiv/` a leftover copy only goes while its original still waits in an input folder and holds its bytes, and a file with a RAW extension is never removed there. A reason file or sidecar that is already there is never overwritten; the new one gets the next free name
- Cleaning up after a failed or interrupted file never deletes a picture that is not provably the program's own: for every output the identity of the written file is kept (drive, file number, size, modification time, status-change time) and compared before each deletion, after a write or archive error as well as in the next run. A file that was replaced or changed under the name of an output, a link, and a file whose state cannot be read stay; the unchanged own outputs are removed, and the picture is developed under the next free name for all formats. A marker that only lists file names deletes nothing. A deletion that fails no longer hides the error that caused it
- Bare light beside a film that does not fill the holder's window (a strip shorter than the window, a wedge beside the film end) is no longer taken for the film base when it is wider than the border margin or lies inside the image: the film base is the density its clear straight lines share (bars, rebate), and what is clearer than that beside the window's edge is light. Such scans came out too bright and flat, and their frame was often not found (bars 0.3 denser than the supposed film base are no bars). Scans cut to the picture, without holder, are left alone
- Windows: the commands to install, update and remove download the installer as a file and then run it; piped into `iex`, Windows PowerShell stopped with „Unerwartetes Attribut“ and installed nothing
- Contact sheet: umlauts in notes and file names are drawn (the built-in font has none and showed a box instead, e.g. in „Bildgröße anders als die Rolle“); „ß“ appears as „ss“
- JPEG: ExifImageWidth, ExifImageHeight (the size of the picture itself) and YCbCrPositioning are set, so `exiftool -validate` finds no required tag missing; the TIFF no longer carries a tag that belongs into a JPEG
- `exiftool -validate -warning -a` finds nothing in the JPEG and DNG of any camera of the test set (Fuji, Sony, Canon, Nikon), and in the TIFF only the compression (Deflate, which TIFF 6.0 does not list; every common program reads it and the files stay smaller, so the warning is known and accepted); before, every JPEG from Fuji and Sony had an IFD1 without a thumbnail, files from a lens without contacts an undefined FNumber, files from a NEF the date of the picture in the wrong IFD, and a TIFF from a camera with an empty GPS block a missing GPS tag
- JPEG: the Software tag names the program, as in TIFF and DNG; it was missing
- A file that is no RAW is reported in plain text (`cannot read x: Unsupported file format or not RAW file`, without `b'…'`)
- Crop: a narrow bar between two pictures (below about 2 % of the long edge) is found as a feature of its own, so a cut-off neighbouring picture no longer widens the frame to the next format (6×6 read as 6×7 with the bar and a strip of the neighbour in the picture); a clear line in a picture and the bar between two frames are judged against each other by how well each fits a format, and what the picture alone cannot decide is uncertain instead of wrong; a clear line in the picture close to its border (a horizon, the edge of a house) is told from the bar before a sliver of the neighbouring picture the same way and no longer ends the frame
- Crop: the rebate behind a film edge blurred by 3–4 pixels is cut (3:2 read as 6×4.5); frames end at the picture instead of in the fringe of the gap or rebate
- Crop: a film edge that is soft and turned at the same time no longer keeps the rebate in the picture and snaps to the next wider format (3:2 read as 6×4.5, 6×4.5 as 6×7); the rebate is found behind the lines of a turned film that lie outside it
- Crop: a holder window photographed with a turned camera is found after deskewing as well (medium format through a window came out as „Beschnitt unsicher“, a narrow film edge that was soft and turned too)
- Colour crossover: the layers of red and blue are measured against the green of the same pixels instead of against a fixed middle; a neutral picture whose mid-tones lean dark or bright (a dark motif, a plain wall) no longer gets a colour cast, alone or in its roll

## [26.11.3] - 2026-11-19

### Added
- `rffilmlab service status --summary` prints the service state and the exiftool in use as fixed `key=value` lines for installers and starters

### Changed
- Pillow 13 is used (installers: 13.0.0)
- Files that are still being copied keep the whole set waiting (at most 10 minutes), so the frames of a film are developed in one batch with their roll context
- The service manager gives the background service up to 5 minutes to finish the files in work when it ends it (macOS, Linux)
- Configuration: values of the wrong kind are an error (`dng = "no"`, `jpeg_quality = "90"`, `settle_seconds = inf`), folders and files must be full paths, and two spellings of one folder count as the same folder
- RAW files from cameras without colour filters (monochrome sensor) go to `_Fehler` with that reason instead of „Unerwarteter Fehler“
- Metadata: ExifImageWidth, ExifImageHeight and ColorSpace of the RAW are no longer copied into the cropped pictures; TIFF and JPEG say sRGB; a camera name does not repeat the maker (Canon EOS R5, not Canon Canon EOS R5)
- Flat field: an overexposed reference (it gave a map that corrected nothing), one without light, an unreadable or a missing one is reported by the self-check (dialog, console, notification of the background service), and the pictures are developed without it; a reference of other proportions than the scans is told as a hint of the run
- Installers: when the settings could not be set up or the background service could not be started, the summary says „Nicht fertig: …“ with what is missing instead of „Fertig!“, and the installer ends with an error
- Windows: `service status` tells a running background service apart from one that only starts at login

### Fixed
- Flat field: a reference that shows the light window of a holder in a black frame no longer darkens the picture next to the frame (the film base came out wrong by 0.3 to 0.4 density); the map is built from the lit area only and carried on beyond it
- A frame that fills the scan, with its clear film edge all around at the very border, no longer has that edge taken for bare light (the film base came out wrong by about 0.3 density when no shadow in the picture was as clear as the base)
- Crop: a film edge that is not pixel-sharp (blur, a film lying askew) no longer keeps a wide rebate in the picture and snaps to the next wider format (3:2 read as 6×4.5, 6×4.5 as 6×7)
- Names in `Archiv/` and `Fotos/` are taken exclusively: two runs that use the same archive or photos folder at once, or a file put there during a run, can no longer replace an archived original or a finished picture; the picture then gets the next free name
- A marker left by an interrupted run no longer removes the pictures of another file of the same name (it applies only to the RAW it was written for and names only outputs that were written)
- Outputs are flushed to the disk before they get their name: after a power failure no empty file stands under the final name
- Installers: the closing summary shows the state of the background service and whether exiftool was found (it showed „unbekannt“ and „vorhanden“ whatever the state)

## [26.11.2] - 2026-11-19

### Added
- The background service reports a batch that fails for an unforeseen reason once as a notification (details in the log) and keeps trying
- The background service reports once that changed folders apply only after it restarts
- `scripts/release.sh <version>` sets the version in every file and checks it; it commits, tags and pushes nothing

### Changed
- A frame that gets the frame size of the roll is measured again in that frame: white point, colour/BW, crossover and look statistics come from the final crop and its inner window
- On a file system without lock support (some network drives) the folder lock is taken in the program data of the computer, so a manual run and the background service on the same computer still exclude each other
- Notifications: after errors they name the place of the reasons („… – Details in Negative/_Fehler“); when files stayed because of the surroundings they show that reason once, with its counts, and after a full disk the background service adds that it goes on by itself; the messages call the configured folder by its name
- Configuration errors are reported in plain German with the key and what is allowed (e.g. „Ungültige Einstellung: rotate: erlaubt sind 0, 90, 180 oder 270“); a file that is not valid TOML is reported with line and column
- Folder errors show the question before the path („Ordner nicht erreichbar – ist das Laufwerk angeschlossen? (<path>)“) and carry no English addition; the technical detail is in the log
- Console output, command help and service status are German (`N umgewandelt, M fehlgeschlagen`, `Neue Version X verfügbar: …`, `Dienst eingerichtet und läuft.`); the line prefix `Error:` and the `--summary` lines stay as they are
- The double-click starters say „Es gab ein Problem – siehe oben.“ instead of „Fertig.“ after a failed run
- The header of the configuration file says that changed folders apply to the background service only after it restarts

### Fixed
- An extremely narrow film area (about 50:1) no longer ends the analysis with an error: the crop is pulled in only as far as its shorter side leaves a pixel
- Windows: a stop request that cannot be removed no longer ends the background service with an error

## [26.11.1] - 2026-11-18

### Changed
- The project is called `real-fast-filmlab`, the command `rffilmlab`; folders, service and launchers carry this name

## 26.11.0 - 2026-11-15

### Added
- Base look for every picture: keys `contrast` (0.30) and `saturation` (1.15); the measured correction for flat or pale rolls is added on top
- Key `flatfield`: a RAW of the empty holder takes the light fall-off of lamp and lens out of every scan
- Key `jpeg_sharpen`: optional mild sharpening of the JPEG only
- Roll context: the colour of the white point leans on the roll (`white_limit`), so a coloured brightest part (blue sky) is no longer turned into white
- Roll context: a frame cut at a dark picture border, snapped to a smaller format or found without a border gets the frame size of the roll, placed by its own frame edges
- Bright picture parts near the border may raise the white point by a limited amount (`edge_white`), so skies at the frame edge clip less
- Hints about the whole run: scans exposed too dark or too bright, and frame edges that are not parallel (camera not square to the film)
- Contact sheet: pictures worth checking (crop uncertain, crop or film base taken from the roll) get a coloured frame and a note
- The reason of the crop reports patches of bare light inside the film (perforation)

### Changed
- The picture is decoded as the sensor recorded it; the camera's orientation flag is no longer applied, `rotate` and `mirror` alone set the orientation
- RAW values keep the sensor's scale (no per-file rescaling to the brightest pixel), and the film bases of a roll are compared with the scan exposure taken into account
- DNG: ColorMatrix1 is scaled so that the neutral data give D65; an embedded profile asks for a linear tone curve and no automatic black subtraction, so the DNG opens like the TIFF
- Deskewing uses Lanczos interpolation on the densities, limited to the local range: rotated frames keep grain and fine detail, without fringes around dust
- Full-resolution decoding balances the channels for the demosaicing (by the film base) and scales them back: no single wrong pixels from a weak channel
- Colour crossover: the roll's value and the single frame's deviation are limited separately (`crossover_roll_limit` 0.30, `crossover_limit` 0.10)
- S-curve of the look: mid-tone slope 1 + contrast, end slopes 1 − contrast
- BW pictures weight the channels by the transmission of the film base (less noise); BW TIFF and JPEG carry a grey profile with the sRGB curve
- JPEG stores colour at full resolution (4:4:4)
- A single run („Negative entwickeln“, `rffilmlab run`) waits while files are still being copied into `Negative/` and leaves out files that are still being copied afterwards
- A run that is ended in the middle of a file (update, logout, power loss) leaves no duplicates: the next run removes that file's outputs and develops it again under the same name
- The background service finishes the files in work when the system ends it, runs only once per user and, with a faulty configuration at start, reports this once and waits for the corrected file
- Windows: `service = false` ends a running service after its current batch; switching it on again never starts a second one
- An update notice counts as reported only once it was shown (not for silent runs, not with `notify = false`)
- Any failure while a configured folder is missing stops the batch as a vanished drive; `_Fehler` is never re-created in a missing folder
- Installers: an update is refused whenever the program converts outside the service (any `rffilmlab` call except the service), a Desktop or Start menu that refuses shortcuts no longer ends the installation, and an interrupted update starts the background service again

### Fixed
- Windows: an update with the background service running was refused as if a conversion were in progress

## 26.10.9 - 2026-10-12

### Changed
- A folder or drive that disappears during a batch (e.g. a disconnected external drive) stops the batch like a full disk; outputs are never written into a missing folder (it is not recreated): the remaining RAW files stay untouched in `Negative/`, finished files stay finished, nothing goes to `_Fehler`; the notice reads „Ordner oder Laufwerk nicht mehr erreichbar – ist das Laufwerk angeschlossen?“; the background service retries these files once the folders are reachable again
- A RAW deleted from `Negative/` during a batch is skipped (one log line, no error and no notice)
- After a full disk stopped a batch, the background service starts the next batch once the drive of the photos folder has at least 1 GB more free or after 10 minutes and retries the remaining RAW files automatically
- Updates on macOS and Linux stop the background service while the program is replaced and start it again afterwards, also when the update fails; an update is refused while „Negative entwickeln“ is running, and nothing is changed

## 26.10.8 - 2026-10-10

### Added
- Switches `tiff`, `contact_sheet`, `service` and `update_check` (all `true` by default, like `dng`); the JPEG is always written
- `rffilmlab config init` writes the complete configuration (every key with its value and a short German comment); on an existing configuration it adds only missing keys, with the values that applied so far (a missing `service` with the current state of the service), and keeps every value; `--off SWITCH` sets a switch to `false`
- `rffilmlab config init --expert-reset` sets every expert threshold to its default; without it, changed values stay as they are
- Installer options `--ohne-dng`, `--ohne-tiff`, `--ohne-kontaktabzug`, `--ohne-dienst` (Windows: `-OhneDng`, `-OhneTiff`, `-OhneKontaktabzug`, `-OhneDienst`) set those switches to `false`; a run without an option leaves the switches as they are
- The background service follows the switch `service`: every run and every installer run sets it up or removes it accordingly
- Silent self-check before every run and service batch (folders reachable and writable, free space below 2 GiB, exiftool, new files in `Negative/_Fehler`, service matches the switch); only problems are shown (launcher dialog, console, one notification per problem for the service)
- Contact sheet `_Kontaktabzug JJJJ-MM-TT HH-MM.jpg` in the photos folder after each run with new pictures (more than 300 pictures: several parts)
- The background service re-reads the configuration before each batch (switches apply without a restart)
- Update notice: at most once a week one HTTPS request to the GitHub releases API; a newer version is reported once (service notification, launcher button „Projektseite öffnen“ to the README's Update section, one line for `rffilmlab run`); never updates itself
- README: Update section at the top

### Changed
- The DNG carries the same gentle correction (contrast, saturation) as TIFF and JPEG; values outside 0–1 are kept unchanged (slope 1), the DNG preview shows the corrected picture
- Black-and-white TIFF and JPEG average the unlimited camera channels and limit afterwards, so they match the black-and-white DNG within 0–1
- `holder_min` larger than `holder_delta` is accepted: the effective value is max(0.3, min(holder_min, holder_delta))
- The config comment of `parallel_jobs` names the automatic value of the computer

## 26.10.7 - 2026-10-10

### Added
- Program „Negative entwickeln“ created by the installer (macOS `~/Applications`, Windows Start menu, Linux application menu): processes the `Negative` folder once, shows a short start notice and then the result in a dialog
- Installer option `--ohne-dienst` / `-OhneDienst`: no background service (an existing one is removed); processing starts only via „Negative entwickeln“
- `rffilmlab run --summary`: one machine-readable line `processed=<n> failed=<m> busy=<0|1>` for launchers
- `constraints.txt` (exported from `uv.lock`): both installers install exactly these library versions, so every install of a version gets the same libraries
- CI check that all version strings agree and that `constraints.txt` matches `uv.lock`; a release is only published after CI passes

### Changed
- The float16 DNG keeps values above the white point and below the black point; TIFF, JPEG, the DNG preview and the uint16 DNG stay limited to 0–1
- Only files that are themselves faulty go to `Negative/_Fehler/`; on a full disk, missing permission, a read-only or disconnected drive or too little memory the RAW stays in `Negative/`, and a full disk stops the batch with a notice
- A missing configured folder is created only if its parent folder exists (an unmounted drive never gets a folder tree on the system disk)
- Single runs log to `rffilmlab-run.log`, the background service to `rffilmlab.log`
- Installer: downloads time out (unreachable host after seconds), exiftool is set up last with a note on the duration, and a failure there only prints a hint
- Windows installer: an update stops only the background service, never a run in progress
- The config key `verbosity` is ignored; the amount of output is set with `-Q`, `-v`, `-vv`

### Fixed
- Unreachable, unwritable or full folders give one plain error line (`Error: …`), never a traceback; „Negative entwickeln“ shows that reason; the service reports it once per condition
- Moving to an archive on another drive never leaves a partial file under the final name
- Leftover `*_exiftool_tmp` files and archive temp files are cleaned up
- The uninstaller keeps uv's data when `uv tool list` fails
- macOS: files the Finder is still copying are not processed before the copy has finished
- Metadata from a DNG input never overwrites the DNG colour and rendering tags of our DNG (camera model, colour matrices, profiles, calibration, levels, crop)

## 26.10.6 - 2026-10-09

First public release.

### Added
- Fully automatic conversion of camera RAW scans of film negatives (colour and black and white) into DNG, TIFF and JPEG positives; no AI, only classical image processing with fixed, documented rules and thresholds
- Two-pass batch processing with roll context: frames of the same film share contrast and saturation; high-key frames borrow the film base of their roll; white and black point are measured per frame
- Automatic detection of the film base, the frame, the holder and the rotation; crop snapped to the film format, with the reason written into every output
- Gentle correction (roll-group contrast and saturation rule) applied identically to TIFF and JPEG; the DNG stays neutral
- Deterministic output; RAW files are only read and then archived, existing outputs are never overwritten, files are written atomically
- Background service (macOS LaunchAgent, Windows startup script, Linux systemd user unit) watching the `Negative` folder, plus double-click starters
- One-line installer and uninstaller for macOS, Linux and Windows (sets up uv and exiftool if missing, creates folders, configuration and desktop shortcuts)
- TOML configuration with `rffilmlab config init`, expert thresholds and the `RFFILMLAB_HOME` variable for isolated development runs
- Camera metadata copied with exiftool when available

[Unreleased]: https://github.com/jcmx9/real-fast-filmlab/compare/v26.11.3...HEAD
[26.11.3]: https://github.com/jcmx9/real-fast-filmlab/compare/v26.11.2...v26.11.3
[26.11.2]: https://github.com/jcmx9/real-fast-filmlab/compare/v26.11.1...v26.11.2
[26.11.1]: https://github.com/jcmx9/real-fast-filmlab/releases/tag/v26.11.1
