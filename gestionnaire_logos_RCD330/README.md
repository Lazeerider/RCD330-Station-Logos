# FM station logos for the RCD330 car radio (firmware FR 5614)

*Version française : [LISEZMOI.md](LISEZMOI.md)*

This project shows the logo of each FM station on the 15 preset buttons of the RCD330's radio screen,
as MIB radios do. You prepare everything on a Mac, a Windows PC or a Linux PC, then carry it to the
radio on a USB stick or an SD card.

**It works in every region and every country.** The logo supplied is only an example, from one region
of France: replace it with your own, using the frequencies your radio shows.

**The tool speaks French, but you do not have to.** Its commands, its messages and the reports the radio
writes are in French. Copy the commands exactly as they are; "French messages in English" translates
what you will read.

## Support this project ❤️

This project is completely free and will remain free. If you enjoy my work and would like to support the development of my projects, you can buy me a coffee on Ko-fi. Every contribution is voluntary and greatly appreciated. Thank you!

☕ https://ko-fi.com/lazeerider

## At a glance

1. Check that your radio is compatible (see "Compatibility").
2. Gather the original firmware and your logos (see "What you need").
3. Name each logo with the frequency of its station, as your radio shows it: `98.1 My station.png`
   (see "Prepare your logos").
4. Run one command on the computer (see "Install"). It writes the installation package,
   `std_plus_pss-6.5inch_RCDLOGO_installation.tar`, to the USB stick, with your logos inside.
5. In the car, plug the stick in and start the software update. The package checks the radio first, and
   installs only if everything is right.
6. Read the report that the radio has written on the stick.

So there is no `.tar` file to choose: the command puts the right one on the stick. The others are for
going back or for troubleshooting (see "The `.tar` files").

## Warning

- **At your own risk.** This project modifies the radio's software. It provides several ways back (see
  "Going back"), but no warranty of any kind.
- **Independent project**, not connected with Volkswagen or with the maker of the radio.
- **What has been tested.** The installation package, frequency mode and station mode have been tried on a
  real RCD330, variant `VW_PQ_PSS`. The other variants and the uninstall package have only been tested in
  emulation, with the real screen program and the real libraries of the firmware.

## Compatibility

- **Firmware**: `std_plus_pss-6.5inch_FR_5614_VW_PQ_ROW` only ("Software 5614" in the system
  information). The installation package checks the fingerprint of the screen program and refuses any
  other firmware.
- **Variants**: `VW_PQ_PSS` (default), `VW_PQ_PSS_HS`, `VW_MQB_PSS`, `SKODA_PQ_PSS` and
  `SKODA_MQB_PSS`. The contents of the package are the same for all five, but it must be prepared for
  the right one (see "Variant conflict").
- **Stations**: the whole FM band, from 65 to 108 MHz, so stations from any country. AM presets keep
  their original look.

## How it works

The original screen program (`/opt/hmi`) is not modified. It is kept as it is, and started by a small
script that adds a 49 KB library to it. When a preset has a logo, the library replaces its background
image with "background + logo". The logos are prepared on the computer by `outil_pc/rcdlogo.py`. In what
follows, "rcdlogo" means what the project adds to the radio.

## Two modes

| | Frequency mode (default) | Station mode |
|---|---|---|
| The logo depends on | the frequency shown on the preset | the station received on that frequency, identified by its RDS name |
| Fallback | none | the frequency, if no name is received |
| In another region | you need a stick with the frequencies of that region | the same stick follows the stations |

You choose the mode when you prepare the stick (`--mode station`). You can change it later with a stick,
without a software update.

**Which mode should you choose?** In the mountains, near a border, or anywhere several stations compete
for the same frequency, stay with frequency mode. In station mode, a logo may disappear when another
station takes over, or when a weak signal garbles the RDS name. Station mode works best where reception
is good, and if you often travel between regions.

**Why the RDS name and not the PI code?** The radio's microcontroller decodes the PI code but never
passes it on to the screen program, which only receives the frequency and the RDS name of each station.
The ECC is not read. Getting the PI code would mean modifying and reflashing that microcontroller, with
no guaranteed way back by USB stick: this project does not do it. The details are in
`RAPPORT_ANALYSE.md`, part 12 (in French).

## What you need

- **The FR 5614 firmware**: `std_plus_pss-6.5inch_FR_5614_VW_PQ_ROW.tar`. Keep it as a `.tar`, do not
  unpack it: the tool reads it directly, and the radio accepts nothing else.
- **`std_plus_pss-6.5inch_VariantConflictByPass.tar`**, so that you can reinstall the original firmware.
- **Your logos**: one image per station, preferably a PNG with a transparent background. Radio logos for many countries can be downloaded free of charge from Phonostar – VW (https://www.phonostar.de/vw/en/download). To access the library, enter the Volkswagen part number `5G0035846A` in the search field.
- **A computer** with Python 3.8 or later.
- **A USB stick** formatted as FAT32 (see "The USB stick").

These two `.tar` files are not supplied, because the firmware belongs to Volkswagen. Do not share them,
nor the packages and `.bin` files that the tool makes from them. The example logo belongs to
its station.

Two folders go together: this one, and `RCD330` for your files. Keep them side by side, because the
commands rely on it, and add the two `.tar` files to `RCD330`:

```text
downloaded folder/
├── gestionnaire_logos_RCD330/     this folder
│   ├── README.md                  this guide
│   ├── LISEZMOI.md                the same guide, in French
│   ├── outil_pc/rcdlogo.py        the tool to run on the computer
│   ├── appareil/                  what the tool puts in the packages, sources and tests
│   ├── RAPPORT_ANALYSE.md         firmware analysis, design choices, tests, limits (in French)
│   └── analyse/                   firmware analysis scripts, mentioned in that report
└── RCD330/                        your files
    ├── logos/                     an example logo, to be replaced with yours
    ├── std_plus_pss-6.5inch_FR_5614_VW_PQ_ROW.tar        (to be added)
    └── std_plus_pss-6.5inch_VariantConflictByPass.tar    (to be added)
```

`outil_pc/rcdlogo.py` is the only thing you will run. Leave `appareil/` where it is: the tool needs it.

## The `.tar` files

A `.tar` file is an update for the radio. Use it as it is, without unpacking it: copy it to the root of
the USB stick, **only one at a time**, then start the software update in the car.

**Those of this project.** You will not find any in this folder, and that is normal: the tool builds
them on your computer, from your firmware. To get your logos, you only need the first one:

| File | What it does | When to use it |
|---|---|---|
| `std_plus_pss-6.5inch_RCDLOGO_installation.tar` | installs the logo display, with your logos | to install, reinstall or update |
| `std_plus_pss-6.5inch_RCDLOGO_desinstallation.tar` | removes everything and puts the original program back | to go back |
| `std_plus_pss-6.5inch_RCDLOGO_diagnostic.tar` | records the state of the radio on the stick, without changing anything | if there is a problem |
| `std_plus_pss-6.5inch_RCDLOGO_sonde.tar` ("probe") | numbers the presets from T1 to T15, in place of the logos | if the logos do not appear |

The `preparer` command writes the first one directly to the stick (see "Install"). Ask for the other
three one by one, the day you need them (see "Going back" and "Troubleshooting").

**Those of the firmware**, which you have to find yourself:

| File | What it is for |
|---|---|
| `std_plus_pss-6.5inch_FR_5614_VW_PQ_ROW.tar` | on the computer, the tool takes the images of the buttons from it; on the stick, it reinstalls the original firmware |
| `std_plus_pss-6.5inch_VariantConflictByPass.tar` | to be installed just before the previous one, which the radio would otherwise refuse |

**All four in one folder?** The command `paquets --sortie <folder>` builds them all at once, with a
`LISEZMOI_paquets.txt` that says, in French, what each one is for. These contain no station: they are the
same everywhere, and only the variant of the radio matters. The installation package among them therefore
has no logos. Add yours afterwards with a stick (see "Changing the logos later").

## Prepare the computer (once)

### On a Mac

1. **Open the Terminal** (Applications > Utilities > Terminal).
2. **Python**: type `python3 --version`, then press Return.
   - If macOS offers to install the "command line developer tools", accept: they include Python 3.9,
     which is enough.
   - If a version number appears, Python is already there. You need 3.8 or later.
3. **Pillow**, the image library: `python3 -m pip install --user pillow`. If pip answers
   "externally-managed-environment" (Python installed by Homebrew), type `brew install pillow` instead.
4. **Go to this folder**: type `cd` followed by a space, drag the `gestionnaire_logos_RCD330` folder from
   the Finder into the Terminal window, then press Return.

The first time you use a stick, macOS may ask whether the Terminal can access files on a removable
volume: allow it.

### On Windows

Install Python from python.org or from the Microsoft Store. Then, in a PowerShell terminal opened in this
folder (right-click the folder > "Open in Terminal"): `py -m pip install pillow`.

### On Linux

As on a Mac, with `python3 outil_pc/rcdlogo.py`.

**From here on**, each command is given for Mac, then for Windows. The stick is called `RCD330`:
`/Volumes/RCD330` on a Mac. On Windows, it has the letter `E:`. Replace them with your own.

## The USB stick

- **Only one `std_plus_pss-6.5inch….tar` package.** The radio looks for these files at the root of the
  stick and one level below, and takes only one of them.
- **FAT32 format.** On a Mac: Disk Utility, View menu > "Show All Devices", select the stick itself (the
  line above, not its volume), then Erase, with the name `RCD330`, the format "MS-DOS (FAT)" and the
  scheme "Master Boot Record". On Windows: right-click the stick > Format > FAT32. Avoid exFAT and the
  Mac formats (APFS, Mac OS Extended).
- **The scheme matters.** With the "GUID Partition Map" scheme, which the Mac suggests by default, the
  stick starts with a small "EFI" partition, also in FAT. The radio mounts the first partition it can: it
  might take that one and not see the package.
- **Hidden Mac files** (`._…`, `.Spotlight-V100`, `.fseventsd`): harmless. A file deleted in the Finder
  goes to the Trash of the stick, where the radio does not see it. Empty the Trash to get the space back.
- **Eject before unplugging**: the Finder's ⏏ button or `diskutil eject /Volumes/RCD330` on a Mac,
  "Eject" on Windows. A stick pulled out too soon may hold incomplete files: the installation package
  detects it and stops.

## Prepare your logos

The same station changes frequency from one region to another, and every country has its own. So it is up
to you to say which frequency goes with which logo, simply by naming the image.

1. **Note the frequencies** shown on the 15 presets of your radio. A photo of each of the three pages is
   enough.
2. **Put one image per station** in `RCD330/logos`, and remove the one of the example.
3. **Name each image** with the frequency, then the name of the station, as in the example:

   ```text
   98.1 My station.png
   104.3 Other station.png
   ```

There is nothing else to fill in. The logo follows the frequency, whichever preset it is on.

- Write the frequency as the preset shows it, with its decimal: `98.1` or `98,1`.
- A frequency in 50 kHz steps, such as 104.25, is shown as "104.2" on the preset: the tool attaches the
  logo to that one and says so.
- A station that you receive on two frequencies needs two copies of the image, one per frequency.
- The tool reads PNG, JPEG, GIF, BMP, WebP and TIFF images. Convert the others, such as SVG.
- The `README.txt` in that folder sums this up, and `LISEZMOI.txt` does so in French. The tool ignores both.

### With a list

A list of stations, which is optional, replaces the names of the images. It lets you give the RDS names
for station mode, or see your presets in their real order in the previews. It is a `.txt` or `.rtf` file,
kept with the logos, with one entry per station:

```text
Preset 1
Station: My station
Logo: my_station.png
Frequence: 98.1
RDS: MYSTATN
```

Keep these five words as they are: the tool does not know "Frequency", only `Frequence`, the French word.
`Preset` is the number of the preset, from 1 to 15. `RDS` is only used in station mode (see "Station
mode"), where the frequency becomes optional. Other lines are ignored. The tool also reads a `.csv` table
exported from Excel or Numbers, with the columns `preset`, `station`, `freq`, `logo` and, if needed, `rds`.

## Install

1. **Prepare the stick**, with a single command:

   Mac:

   ```sh
   python3 outil_pc/rcdlogo.py preparer --firmware ../RCD330/std_plus_pss-6.5inch_FR_5614_VW_PQ_ROW.tar --logos ../RCD330/logos --sortie /Volumes/RCD330
   ```

   Windows:

   ```powershell
   py outil_pc\rcdlogo.py preparer --firmware "..\RCD330\std_plus_pss-6.5inch_FR_5614_VW_PQ_ROW.tar" --logos ..\RCD330\logos --sortie E:\
   ```

   The stick receives the package `std_plus_pss-6.5inch_RCDLOGO_installation.tar` and the `RCDLOGO`
   folder, with previews of the three pages (`apercu_page1.png` to `apercu_page3.png`) and of the three
   states of each logo (`planche_etats.png`). Look at them before going any further.

   - `--firmware` is only needed the first time: the tool takes the button backgrounds and the VW font
     from it, and puts them in `outil_pc/ressources/`.
   - `--mode station` selects station mode.
   - `--variante` selects a variant other than `VW_PQ_PSS`.
   - `--disposition` places the logo on the button: `auto` (the larger of the next two areas, default),
     `gauche` (to the left of the number), `dessous` (below the number, over the full width) or `centre`
     (the whole area, where the number may overlap the logo).

   If another update package is still on the stick, the tool names it and stops: remove it, then start
   again.
2. **Eject the stick.** In the car, plug it in and start the software update, from the same menu as for a
   firmware. The radio "installs", then restarts. The update screen may appear in a language other than
   that of the interface: this does not matter.
3. **Read `RCDLOGO_installation.txt`** on the stick. The screen always announces a successful update: only
   this file says what was really done. All is well if it ends like this ("Installation complete. The
   logos are put in place when the radio starts."):

   ```text
   => INSTALLATION TERMINÉE. Les logos se mettent en place au démarrage de la radio.
   ```

### What the package checks before installing

The report has one line per check, which starts with `OK` or with `ÉCHEC` ("failed"):

| Check | Condition | If it says `ÉCHEC` |
|---|---|---|
| `commandes` | the commands the scripts need exist on the radio | This radio differs from the one analyzed. Run the diagnostic package and keep its report. |
| `HMI` (the screen program) | exactly version 5614 (size and MD5), original or with rcdlogo already installed | rcdlogo only works with the FR 5614 firmware. |
| `variante` | the variant of the radio is that of the package | Prepare the stick again with `--variante` and the variant given in this line for the radio. |
| `fichiers du paquet` (package files) | all present and intact (MD5) | Prepare the stick again, and eject it properly before unplugging it. |
| `bibliothèque` (library) | the radio will be able to load it | This radio differs from the one analyzed. Run the diagnostic package and keep its report. |
| `place sur /` (space) | about 12 MB, including the space to reinstall the original firmware later | The original firmware leaves about 35 MB: something else has been installed. |
| `place sur /pss2` (space) | the size of the logos, plus 2 MB kept free | Prepare the stick again with fewer logos. |

If a single condition is not met, or cannot be checked, nothing is installed and the radio's memory is not
modified. The report then ends with `=> INSTALLATION ARRÊTÉE` ("installation stopped").

The same package is used to install, to reinstall and to update rcdlogo.

### Variant conflict

"Error: Variant conflict" means that the radio refused the package before touching it: nothing has
changed. It compares its variant with that of the package before running any check, so one and the same
`.tar` cannot suit them all. Prepare the stick again with `--variante VW_PQ_PSS_HS`, then `SKODA_PQ_PSS`,
`VW_MQB_PSS` and `SKODA_MQB_PSS`. A wrong variant is always refused in this way, without consequence.

## Station mode

The logo follows the RDS name that the radio receives:

- **no name received**: the logo of the frequency, as a fallback;
- **the name of one of your stations**: its logo, on any frequency;
- **another name, on the frequency of one of your stations**: the logo is removed if that station has
  already been recognized by its name, since this must then be a different one.

An RDS name has 8 characters at most. A station name that short is recognized as it is, and its image can
even do without a frequency: `My radio.png`. A longer name is learned after listening to the station for
30 s on its frequency. You can also give it, in a list (see "With a list"). For a station called Great
Radio, which announces itself as GREAT or GRTRADIO, add to its entry:

```text
RDS: GREAT, GRTRADIO
```

Separate several names with a comma. `GREAT*` accepts any name that starts with GREAT.

To find out the real names, listen to a few stations, then plug in a stick that contains an `RCDLOGO`
folder: under `Noms RDS reçus` ("RDS names received"), `RCDLOGO/resultat.txt` gives the names received and
the logo chosen for each one.

```text
Noms RDS reçus
   98.10 MHz  MY RADIO  -> My radio
  104.30 MHz  GRTRADIO  -> Great Radio
```

**Limits:**

- a station without RDS, or whose RDS name has nothing to do with the one you gave, keeps the logo of its
  frequency;
- two different stations with the same RDS name have the same logo;
- a preset you have never listened to only gets a name when the radio updates its FM list. On arriving in
  another region, a preset may therefore show a wrong logo until the radio receives its name;
- some stations scroll text in place of their name. A name that contradicts the logo shown only counts
  after 30 s without a change.

## Changing the logos later (without a software update)

1. Change the images in `RCD330/logos` (see "Prepare your logos").
2. Export to the stick, adding `--mode station` for that mode: each export chooses its own.

   Mac:

   ```sh
   python3 outil_pc/rcdlogo.py exporter --logos ../RCD330/logos --sortie /Volumes/RCD330
   ```

   Windows:

   ```powershell
   py outil_pc\rcdlogo.py exporter --logos ..\RCD330\logos --sortie E:\
   ```

3. Eject the stick and plug it in with the radio switched on. The import is automatic and takes a few
   seconds: the library checks each file before accepting it, keeps the previous set and writes what it
   did in `RCDLOGO/resultat.txt`. The logos appear the next time the radio screen is displayed, for
   example after switching to MEDIA and back to RADIO.

### Other sticks

In the same way as the export: `python3 outil_pc/rcdlogo.py <command> --sortie /Volumes/RCD330` on a Mac,
`py outil_pc\rcdlogo.py <command> --sortie E:\` on Windows.

| Command | Effect on the radio |
|---|---|
| `effacer` (erase) | removes all the logos; the current set can still be restored |
| `restaurer` (restore) | puts the previous set of logos back |
| `desactiver` (disable) | original presets at once, and a screen without the library from then on; the installation package enables it again |

Each export has a unique identifier. A stick that the radio has just imported is not imported again: it
only gets the current state in `resultat.txt`.

### Several regions, in frequency mode

Frequencies are only valid in their own region: elsewhere, the same station broadcasts on another
frequency, and another station may use that of one of your logos. Make one logo folder per region, for
example `RCD330/logos_region_b`, and prepare a stick for each, naming that folder:
`--logos ../RCD330/logos_region_b`. Plugging in the stick of the region replaces the logos in a few
seconds, without a software update.

## Going back

From the most automatic to the most radical:

1. **On its own.** The library stops loading in two cases:
   - after a crash of the screen, in the library or just after a logo is displayed: the screen restarts
     without rcdlogo until the package is installed again;
   - after three starts that last less than 30 s: the next start is without the library.
2. **"desactiver" stick** (see "Other sticks"), plugged in with the radio switched on: the original
   presets come back at once, and the screen then starts without the library. This works without opening
   the radio screen.
3. **Uninstall package.** It puts the original program back in its place and deletes everything that
   rcdlogo added. Remove the installation package from the stick, then:

   Mac:

   ```sh
   python3 outil_pc/rcdlogo.py paquets --seulement desinstallation --sortie /Volumes/RCD330
   ```

   Windows:

   ```powershell
   py outil_pc\rcdlogo.py paquets --seulement desinstallation --sortie E:\
   ```

   Then start the software update in the car. The stick receives `RCDLOGO_desinstallation.txt`, which must
   end with `désinstallation : terminée` ("uninstallation: complete"). Add the same `--variante` option as
   for the installation, if there was one.
4. **Reinstall the original firmware**, in two updates: first
   `std_plus_pss-6.5inch_VariantConflictByPass.tar`, then
   `std_plus_pss-6.5inch_FR_5614_VW_PQ_ROW.tar`, each one alone on the stick.
   - VariantConflictByPass is required: the radio refuses, with "Variant conflict", a firmware of the same
     version as the one installed.
   - It works even with rcdlogo installed: the installation checks that enough space is left for this.
   - As always with this firmware, the saved settings of the screen are erased.
   - `/opt/rcdlogo` (about 10 MB) and `/pss2/rcdlogo` will remain: the uninstall package deletes them.

The rcdlogo packages themselves do not need VariantConflictByPass: they carry a version that the radio
always accepts, then put its version file back.

If an update is interrupted (power cut, error), the radio restarts in update mode by itself: you can then
give it another package. Do not switch the ignition off during an update.

## Troubleshooting: diagnostic and probe

Two packages help to understand a problem. Remove the package that is on the stick, then write the
diagnostic one, or the probe by replacing `diagnostic` with `sonde`:

Mac:

```sh
python3 outil_pc/rcdlogo.py paquets --seulement diagnostic --sortie /Volumes/RCD330
```

Windows:

```powershell
py outil_pc\rcdlogo.py paquets --seulement diagnostic --sortie E:\
```

Then start the software update in the car. Add the same `--variante` option as for the installation, if
there was one.

- **Diagnostic**: records the state of the radio on the stick (`RCDLOGO_diagnostic` folder, about 15 MB of
  free space needed), without changing anything. To read it:

  ```sh
  python3 outil_pc/rcdlogo.py diagnostic --cle /Volumes/RCD330
  ```

  The command ends with `Rien ne s'oppose à l'installation.` ("nothing prevents the installation"), or
  with `N'allez pas plus loin` ("do not go any further"), after the reason.
- **Probe**: installs rcdlogo with numbered presets in place of the logos. Preset number *k* must show
  "T*k*", with "normal" at rest, "appuyé" (pressed) under your finger and "actif" (active) for the current
  station. The installation package then replaces it.

## Good to know

- Each station takes about 65 KB (three states): 15 stations make about 1 MB. A set is limited to 2 MB,
  about thirty stations, and the import refuses if less than 2 MB would be left on `/pss2`.
- If the radio ever reformatted `/pss2` (automatic repair at startup), the logos of the installation
  package come back by themselves. Then plug in the last exported stick again.
- The log of the library is in `/pss2/rcdlogo/journal.txt`. The diagnostic package copies it to the stick.
- A firmware unpacked on a Mac is damaged: its symbolic links become "XSym" files there. Never make a
  package out of it, always start from the `.tar`.

## If something goes wrong

| Symptom | What is happening and what to do |
|---|---|
| Several `.tar` files, which one? | To install: `std_plus_pss-6.5inch_RCDLOGO_installation.tar`, alone on the stick. See "The `.tar` files". |
| "Error: Variant conflict" | Package refused, nothing has changed. See "Variant conflict". |
| `RCDLOGO_installation.txt` shows an `ÉCHEC` | Nothing was modified. See "What the package checks before installing". |
| No `RCDLOGO_installation.txt` on the stick | The radio did not run this package: another `.tar` on the stick, or a refusal shown on the screen. |
| The radio does not see the package | A single `.tar` at the root, stick in FAT32 with the "Master Boot Record" scheme (see "The USB stick"). |
| The screen restarts or freezes just after the logos appear | The next start is without rcdlogo. Install the uninstall package. |
| The screen no longer starts | Switch the ignition off and on again: after three failed starts, the next one is without the library. |
| The logos do not appear | Plug in a stick with an `RCDLOGO` folder and read `resultat.txt`. If it says `HMI 5614 reconnu : non` ("recognized: no"), rcdlogo stays inactive. |
| Only one logo is missing | Is the frequency at the start of its image name the one shown on the preset? |
| Station mode: a logo is missing or on the wrong station | Read `Noms RDS reçus` in `resultat.txt`, then give the RDS name of the station (see "With a list"). |
| Import refused | The reason is in `resultat.txt`: invalid file, space, 2 MB limit… |
| `Aucun logo à préparer` ("no logo to prepare") | The name of each image must start with the frequency: `98.1 My station.png`. |
| `Ce .tar n'est pas le firmware FR 5614 analysé` ("this .tar is not the FR 5614 firmware") | The file given with `--firmware` is not the expected FR 5614. |
| Mac: `Support introuvable : /Volumes/…` ("drive not found") | The stick is not plugged in, or has another name: `ls /Volumes` shows the names. |
| Mac: "Operation not permitted" on the stick | System Settings > Privacy & Security > Files and Folders: allow the Terminal on removable volumes. |
| Mac: "command not found: python3" | See "Prepare the computer". |

## French messages in English

**Commands and options**

| French | English |
|---|---|
| `preparer`, `exporter` | prepare, export |
| `effacer`, `restaurer`, `desactiver` | erase, restore, disable |
| `paquets`, `--seulement` | packages, only |
| `desinstallation`, `sonde` | uninstallation, probe |
| `--sortie`, `--cle` | output, USB stick |
| `--variante`, `--disposition` | variant, layout |

**From the tool, on the computer**

| French | English |
|---|---|
| `La clé est prête.` | The stick is ready. Eject it, plug it into the radio and start the software update. |
| `Clé prête` | Stick ready, for `effacer`, `restaurer` or `desactiver`. |
| `Éjectez la clé (ou la carte) avant de la retirer.` | Eject the stick (or the card) before unplugging it. |
| `Aperçus` | Previews: look at these images. |
| `Première utilisation : ajoutez --firmware` | First use: add `--firmware` and the original FR 5614 `.tar`. |
| `Retirez d'abord de la clé ces paquets de mise à jour` | First remove these update packages from the stick: the radio could take one of them instead. |
| `Un seul paquet à la fois sur la clé` | Only one package at a time on the stick. |
| `ATTENTION` | Warning. The rest of the line names the image or the station concerned. |
| `format d'image non lu`, `image illisible` | The tool cannot read this image. Save the logo as a PNG. |
| `n'est pas une fréquence FM` | This is not an FM frequency, from 65 to 108 MHz. |
| `sans fréquence : pas de logo` | No frequency, so no logo: only station mode can do without one. |
| `Pillow est nécessaire` | Pillow is missing. See "Prepare the computer". |

**In `RCDLOGO_installation.txt`**

| French | English |
|---|---|
| `Contrôles (rien n'est encore modifié)` | Checks (nothing has been modified yet). |
| `déjà installé (mise à jour)` | Already installed: this is an update. |
| `=> INSTALLATION TERMINÉE` | Installation complete. |
| `=> INSTALLATION ARRÊTÉE : rien n'a été modifié sur l'autoradio` | Installation stopped: nothing was modified on the radio. |
| `=> ERREUR GRAVE` | Serious error: reinstall the original firmware (see "Going back"). |

**In `RCDLOGO/resultat.txt`**, after plugging a stick into the radio while it is on

| French | English |
|---|---|
| `importé`, `refusé` | imported, refused |
| `logo(s) en place` | logos in place |
| `Terminé.` | Done. The logos appear the next time the radio screen is refreshed. |
| `déjà traité : rien à faire` | Already done: nothing to do. Export again to import again. |
| `tous les logos sont effacés` | All the logos are erased. |
| `jeu de logos précédent restauré` | The previous set of logos is back. |
| `rcdlogo désactivé` | rcdlogo is disabled. |
| `place insuffisante sur /pss2` | Not enough space on `/pss2`. |
| `jeu de logos trop gros (limite 2 Mo)` | Set of logos too big (2 MB limit). |
| `HMI 5614 reconnu : oui`, `non` | HMI 5614 recognized: yes, no |
| `pas de logo` | no logo |
| `déjà reconnue par son nom`, `pas encore reconnue par son nom` | already recognized by its name, not yet recognized by its name |
| `nom appris`, `nom défilant` | learned name, scrolling name |

## For developers

- **`appareil/`** contains the sources of what runs on the radio, the compiled library
  (`bin/librcdlogo.so`), the scripts of the packages (`paquet/`) and the tests (`test/`). Comments are in
  French.
- **Rebuilding the library.** On Linux: `python3 -m pip install ziglang`, then
  `sh appareil/build.sh`.
- **Tests.** `sh appareil/test/tout_tester.sh <unpacked firmware> <qemu-arm>` runs all the tests that do
  not need a radio, in about a minute:
  - packages of the five variants, against a reproduction of the radio's update process;
  - self-test inside the real screen program, under qemu-arm;
  - rules of station mode, launcher, check of the binary;
  - PC tool: image names, RTF, text and CSV lists, Mac-specific cases, packages.

  These tests need Linux, with `qemu-user-static`, `bash`, `busybox` and `dash`, and the unpacked
  firmware. Only the test of the PC tool, `appareil/test/tester_outil_pc.py`, needs nothing more than
  Python and Pillow. The header of each script explains how to use it.
