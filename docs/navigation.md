# The menu

The window had one flat list of thirty pages in the order they were built, with no groups: the
page a technician needs at the start sat between a mode he uses twice a year and a reference
table. This is the map of what was there, what it does, and where it sits now.

The menu is read top to bottom as a job: the phone on the cable, then the restore, then the
tests, then what is kept off the phone, then the pages that change it, and the program's own
pages last.

## Before

Thirty buttons, no groups, one scroll. The order below is the order they appeared in.

| # | Page | What it does | State |
| --- | --- | --- | --- |
| 1 | Overview (`dashboard`) | device card, the five recovery steps, log analysis, IPSW, the calculation, the restore buttons | working |
| 2 | Device (`device`) | USB, mode, model, the facts the phone reports, the USB and mode timeline, a quick details panel and a quick diagnostics panel | working |
| 3 | Device details (`devicefull`) | the full field table, the pre-intake check, the IMEI registration card | working |
| 4 | NAND (`nand`) | part number → capacity, the package table, the chip table by model | working; its "Read from the phone" button is dead (see below) |
| 5 | Firmware (`firmware`) | choose an IPSW, find it on the PC, download the build the log names, preflight, the build list | working |
| 6 | Logs (`logs`) | scan the Apple and 3uTools folders, add a folder, choose a file | working |
| 7 | Recovery (`recovery`) | the controlled update, the boot dock, the process log | working |
| 8 | Boot RAM disk (`ramdisk`) | what a boot ramdisk can do by chip family, read the phone state, extract the image | working |
| 9 | Arduino checkm8 A5 (`arduino`) | the board on the bench: port, board, model, start, stop | working |
| 10 | Purple mode (`purple`) | DFU → Diags, image folder or IPSW, upload, leave purple | working |
| 11 | SysCfg map (`syscfg`) | the key map, the read in normal mode, the copy, the write-back | working |
| 12 | Settings (`settings`) | engine, language, about, reports | working |
| 13 | Smart Diagnostics (`diagnostics`) | model list, capability matrix, battery, display, camera, audio, radios, sensors, storage, SoC, parts, schematic placement, Face ID | working |
| 14 | Bench check (`bench`) | the technician's own answers, kept by serial number | working |
| 15 | Apple diagnostics (`applediag`) | the Apple session: route, steps, the answers, the PDF | working |
| 16 | Panic Analyzer (`panic`) | pull the reports, read one, paste one, the ranking, the iBoot code lookup | working |
| 17 | Errors (`errors`) | a code or a log line, answered from the tables | working |
| 18 | Log check (`logcheck`) | paste a restore log, the steps, the stop point, the last code | working |
| 19 | Boot terminal (`boot`) | the iBoot console over USB, the system log, a capture file, the filters | working |
| 20 | Commands (`console`) | the same actions as typed commands | working |
| 21 | Device Toolbox (`toolbox`) | device info, USB inspect, enter/leave Recovery, restart, export | working |
| 22 | Apps (`apps`) | the installed app list and the space each one takes | inert: the engine does not carry `ideviceinstaller`, and the page says so |
| 23 | Backups (`backup`) | the backup folder, the estimate, the export, accounts and contacts, a new backup | working |
| 24 | Forensic snapshot (`forensics`) | the read-only evidence snapshot and its report | working (new) |
| 25 | MID lookup (`mid`) | a MID or part name answered from the RFFE table | dead: the Find button has no handler (see below) |
| 26 | Parts (`parts`) | the serial numbers the phone reports for its parts | working |
| 27 | Firmware Center (`center`) | find local IPSW, catalogue, verify, resume, export | working; the same job as Firmware |
| 28 | Service history (`history`) | the local restore sessions | working |
| 29 | Updates (`updates`) | the GitHub release check, the installer signature and hash | working |
| 30 | Standard Update (`standard`) | the plain update without the Cryptex override | working |

## After

Six groups, in the order a job runs.

| Group | Pages, top to bottom |
| --- | --- |
| Connect and identify | Overview · Device · Device details · Parts · Apps |
| Recovery and firmware | Recovery · Standard Update · Firmware |
| Diagnostics | Smart Diagnostics · Bench check · Apple diagnostics · Panic Analyzer · Boot terminal · Logs · Errors |
| Data and backups | Backups · Service history · Forensic snapshot |
| Advanced | Purple mode · SysCfg map · NAND · MID lookup · Boot RAM disk · Arduino checkm8 A5 · Commands |
| App | Updates · Settings |

Twenty-seven pages: the thirty above, minus three that became cards on another page.

## Removed from the menu, kept in the code

Each of these is gone from the menu and from the router (`titles`), and its controls live on the
page named beside it. The module behind it is untouched, so putting a page back is a button in
the menu and its line in `titles` again.

| Page | Where its controls are now | Why |
| --- | --- | --- |
| Firmware Center (`center`) | Firmware, third card, "Local IPSW and signing catalog" | the same job as Firmware, and its own note already sent the technician to Firmware for the download and the hash. All four of its actions are still there: find local IPSW, catalogue, verify the chosen IPSW, download/resume. |
| Log check (`logcheck`) | Logs, second card, "Restore log check" | one task, two ways in: a file on the PC and a log pasted by hand. The Overview's "Paste a log instead" now opens Logs. |
| Device Toolbox (`toolbox`) | Device, "Device tools" card | the same panel as Device, with four of its five buttons already on Device or Overview. Its restart button was dropped because Device already has one; USB inspect and the JSON export are kept. |

## Risk marks

The menu marks what a page does to the phone: an amber triangle for a page that changes it, a red
square for one that erases. Six pages carried no mark because they were missing from the `RISK`
map, and two of those were wrong:

* SysCfg writes back to the phone and was unmarked: it is **change** now.
* Device carries the recovery and restart buttons the toolbox used to hold: it is **change** now.
* Device details, Parts, MID lookup, Boot RAM disk and Arduino read only: marked **read**.

## Left for him

| Page | What is wrong | Why it is still there |
| --- | --- | --- |
| MID lookup (`mid`) | the **Find** button and the Enter key call a button with no handler: nothing happens, no call reaches the app. `mid_lookup` and the result renderer both exist; one line binds them. | it is a page he added in 1.23.34, so it is unfinished rather than abandoned. Not mine to finish or to hide. |
| NAND (`nand`) | the **Read from the phone** button has no handler. The rest of the page (part number, capacity, package table, chip table) works. | the page works; one button does not. |
| Apps (`apps`) | the engine does not carry `ideviceinstaller`, so the page shows its own notice instead of a list. | the action works the moment the engine ships that tool. Hiding it would hide a capability, not a dead page. |
| Parts (`parts`) | Device details already shows a parts group from the same module. | the standalone page also carries the first-sighting history; folding it in is a decision, not a tidy-up. |
| Bench check (`bench`) | thin: the answers, a score and a reset. | it is the only place a technician's own pass/fail answers are kept. |

Two cosmetic things noticed on the way and left alone: **Device details** has no icon (the `list`
shape is missing from `shapes`), and **Purple mode** has no icon either, so its amber triangle
sits against the first letter.

## The tests that hold this

`test_page_sections` lists the pages that must be inside the shell, `test_render_guard` the pages
that must paint against a state with holes, and `test_ui` walks the menu itself for the risk
sweep, so the marks are checked against the pages that are actually there.
