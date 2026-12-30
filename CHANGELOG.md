## 1.28.0 - December 30, 2026

- The ECID was printed in whatever form its reader answered: the device card said
  3467052660555806 while the recovery card said 0x000E51441A40001E for the same chip. Every
  screen now prints it the same way, sixteen hex digits with 0x in front - the device card,
  the recovery card's ECID row and its cross-check, the bootloader card, the purple page's
  device facts and the two sentences that carried the raw number - and each of those rows
  keeps the decimal reading in its tooltip, in the technician's language. The readings
  themselves are untouched: lockdown's decimal and the bootloader's hex both stay in the
  record, because on one bench phone they differ by a bit and that difference is what the
  cross-check exists to show.
- The device card's information rows are now translated with the rest of the page: the
  card-language work left a full copy of the page, ui.html.orig, tracked in the repository,
  which nothing read and which is removed.
- A Normal-mode event in the USB timeline said CPID and ECID were not read, for a phone whose
  device card on the same screen was showing both. A booted phone answers nothing through
  irecovery, so the row now takes those two from the same normal-mode reader the card fills its
  own identity rows from, and a phone that is locked or has not trusted this computer still says
  not read. Both identifiers are printed in one form on every row, Recovery and DFU included:
  the CPID as the hex the rest of the app prints, and the ECID as sixteen hex digits with 0x in
  front. That is a display form only - the value each reader answered stays in the event and in
  the record, so lockdown's decimal ECID is still decimal there and the difference between the
  two sources stays visible - and the decimal is carried in the row's tooltip.
- The USB timeline's rows were drawn as a numbered list with their parts run together: the
  stylesheet was rebuilt for the theme tokens and every `.ut-` rule was lost with it, so the
  markup and the script were right and the page was not. The rules are back in the current
  tokens, the power card's ring is clipped to its own circle again, and a test now reads the
  computed style of a row and of the ring, so a stylesheet that loses them fails the build
  instead of the screen.

## 1.27.0 - December 30, 2026

- New: the USB and mode timeline on the Device page. It writes down the moment a device
  enumerated, the mode the same reader the device card uses named for it, and the moment it
  went away, so a phone that sits in DFU for two seconds and drops leaves a record with
  millisecond stamps instead of nothing at all.
- The arrival and removal times come from the operating system's own device notification,
  taken at the top of the window procedure before the message is unpacked. Where Windows does
  not give that notification, the app's own probe stamps the events and the panel says so on
  its face: a time taken by a check that runs every few seconds is not the moment the bus
  moved.
- A row says what that event read and nothing else. A connection has no mode yet and says the
  mode was not read; a reading that came back without CPID or ECID says so on its own row and
  never repeats the row above it; a disconnection carries how long the device had been there.
  Nothing on the panel says why a device dropped, because nothing in it can know that.
- The list is written on the thread that observed the event, so a page that is drawing cannot
  delay one or lose one, and it repaints only when the revision moves, which keeps a live list
  from jumping while it is being read.
- The timeline exports as a text file with the clock its times were taken on, one line per
  event.
- The two power cards on Device printed "not available in this mode" inside their 62px ring,
  where it wrapped onto four lines and drew over the row beside it, while the same sentence was
  printed again on that row. The ring carries a percentage or a dash now, the reason stays on
  the line that owns it, and the ring clips to its own circle so nothing a card puts in it can
  spill out again.
- New: the pre-restore verifier. Before a restore it puts the file's own identity beside the
  phone's and says only whether each row differs, and it asks Apple for a live signing answer
  for this ECID and this nonce. A check that did not run says so and names why; nothing is
  inferred from a version list, a cached table or a date.
- New: the DFU stability timer and the live charging card. Neither of them is on the bench
  check page, which is where this line first said they were: the timer sits inside the Device
  card on the Overview page and appears only while the phone is in DFU or Port DFU. The timer
  counts the span the phone has sat continuously in DFU, how many times it stopped answering,
  and the shortest and longest span between stops: a reading, not a diagnosis. The charging
  numbers are in the Battery block of the Device state card on the Device page; the same four
  are also read out key by key in the Battery and charging card on Smart Diagnostics, which
  adds health, both capacities, charging state, level, serial and the authentication answer.
  Neither has run against a real phone yet: both are written against what the tool and its
  documentation say, and the first bench reading is what will confirm them.
- New: the log-intelligence family. A claim layer and link table, a live reader for the restore
  the program is running, a baseband check, a Jetsam reader with the direction of the crashes,
  a panic path from the lines to the parts the table names, workshop memory for the codes that
  linked to nothing, a modem crash reader, and an offline fault matcher. Each reading says what
  it was read from, and a count is never attributed to a phone that is not there.
- The app wears the Wi-Fi deck's palette: one open page in the sidebar, one primary button per
  group, and the colours come from a set of variables instead of being written into each rule.
- Two branches fixed the same defect and both fixes are kept, not one deleted: usb-timeline's
  ring, which holds a number and clips to its own circle, with 1.26.0's rule re-applied on top
  that a value which is a sentence takes its own line under its label. And usb-timeline moved
  the bus reading into attached_reading, so 1.26.0's "one more look before absent is believed"
  was re-applied inside that function: one spawn, one answer, and still one confirming look
  before the log can say the phone is gone.

## 1.26.0 - December 30, 2026

- Three modules that were built and never shipped are in this build. Phone files: list a folder on
  the phone and copy files off it with afcclient, copy the crash reports and sysdiagnose the phone
  already wrote, and list or extract the files inside a local backup. Device record: one local file
  per serial number, with the fields the phone answered last time and a field-level diff against
  this reading, each change carrying the date it was seen. Restore log: the app reads the log its
  own restore wrote, recognises the baseband failure line, and shows the baseband rows, the last
  journal code and the stop card without the technician pasting anything. None of the three has
  been run against a real phone yet: that is stated here rather than left to be discovered.
- The IPSW build list is an input. A row is selected, marked, and the verify, download and export
  controls carry that build; a refusal says what is missing instead of leaving the card untouched.
- A refusal now lands on the card that raised it. The stage line renders on the dashboard, so a
  refusal that was only written there left the page that raised it looking like a dead button.
- Verifying an IPSW asks Apple. The catalogue's word no longer blocks the check before Apple is
  asked, and the signing column says it is the catalogue's reading, with the time it was read.
- Identity values carry the mode and the moment they were read. A value read in Normal and shown
  while the phone is in Recovery says so, with its time, instead of passing for a reading now.
- The status dot says waiting, phone seen or plan ready, and is never red in any theme.
- The mode log says when it stopped recording, and resumes on the first check after the page is
  back; it no longer looks live while it is frozen.
- The storage ring shows a dash when there is no number and the reason is said once, under its
  label, instead of a sentence wrapped inside the circle.
- The device card's illustration has one soft shadow instead of a second frame offset behind it.
- No Cyrillic reaches the screen in a language that is not Russian, and a test fails if it does.
  The build runs that test with the rest of the suite.
- Sentences that carry a Latin word keep its direction: the Latin run is wrapped, so an Arabic
  sentence is not re-ordered around it.

## 1.25.0 - December 30, 2026

- New: the iBoot environment panel. It asks the phone for the whole environment the bootloader
  prints - `getenv`, then `printenv` on the builds that only carry that spelling - instead of a
  list of names this program guessed, and the per-name form is used only for names the phone
  itself printed, or, when the whole set is refused, for the names of the published RELEASE
  whitelist, with the source of that list named on the panel.
- The panel is three layers: the identity `irecovery -q` already answers, with the two nonces
  checked for all-zero bytes and for being whole; a pinned summary of the critical variables
  with two flags only, note and warning, and no fault or error value anywhere; and the full
  table exactly as the bootloader printed it, with search, an only-changed filter and one copy
  per line. A variable the phone did not report has no row: no dash, no zero, no blank.
- Every successful read is saved as a snapshot per ECID, the newest fifty kept, and compared
  with the one before it, so a changed value names the file it moved from. The AP nonce is
  stated against the previous reading with the time of that reading and a button that opens
  that snapshot, and nothing else is said about it.
- The panel exports one bundle - the identity query, the raw environment and the timestamp -
  as JSON and as a text report in the app's language, right to left when that language is. The
  same content is a section of the device report.
- Five states, one component each: a phone in Normal mode, in DFU, with no engine or with no
  phone says which and what it needs; a refusal from the phone is kept verbatim in its own box
  with the identity still shown; a phone that names variables and answers for none says so. No
  state is an empty screen.
- The command that ran is printed under the status line as the engine built it - the real paths
  and the real arguments, recorded where the tool is spawned and never composed for display.
- IBFL and CPFM are shown as the hex the tool printed. No bit is decoded into a meaning, and a
  label is printed only where a source states one, with the source on the row.
- A write lock for auto-boot is designed and switched off in this version: the panel shows its
  four stages and cannot write. Nothing in this build calls setenv or saveenv.

## 1.24.4 - December 30, 2026

- The menu was one flat list of thirty pages in the order they were built. It reads in six groups
  now, in the order a job runs: connect and identify, recovery and firmware, diagnostics, data and
  backups, the pages that change the phone, and the program's own pages last. Firmware Center and
  Log check became cards on the page that does the same job, the Device Toolbox card moved onto
  Device, and the three modules are untouched: docs/navigation.md says where each one's controls
  went and how to put the page back. SysCfg and Device now carry the "changes the phone" mark they
  were missing.
- The firmware card answered with raw JSON: English keys, a byte count beside its own human size,
  an empty `inventory` array printed as a result. It draws rows now, one per build, with the
  version and the build as the headline, Apple's answer as a state, and the size from the
  catalogue's own text. An empty list is one sentence. The JSON is still what the export writes.
- The Boot RAM disk card read "Mode: Unknown" over a phone the row beneath it called booted:
  `mode_name` turned the app's own name for a booted phone back into "unknown", and the row printed
  the app's English vocabulary instead of a sentence for the window. Both fixed; a word the reader
  cannot name keeps the word beside it.
- The five recovery steps lit from a flag only a button press ever set, so a program reading a
  phone through a working engine still said "not checked", and the IPSW step lit only after the
  check it was meant to precede. The watcher now asks the engine itself, the IPSW step reads the
  chosen file, and the step to do next carries a ring.

## 1.24.3 - December 30, 2026

- The customer's wallpaper never appeared, on any phone, and nothing said why. The card read the
  picture correctly and handed the page a file name; the page's own Content-Security-Policy
  allows images from `data:` only, so the browser refused every one of them and drew a broken
  placeholder inside the phone frame. The policy now allows `file:` beside `data:` - the page is
  always opened from a file in the folder the picture is written to - and a real Chromium run of
  the shipped page, with the strict policy on and a real PNG beside it, draws the picture.
- A picture the page refuses is no longer silent: the card's own error handler writes one log
  line naming what the browser was asked for, so the next failure says so on his machine instead
  of leaving a placeholder to be interpreted.
- The engine now replaces itself when the program starts. 1.23.28 promised exactly that and put
  the check inside the "Prepare engine" button, which a machine that updates by installing the
  new exe never presses, so an optional tool the new build can use - the wallpaper reader is the
  one that reached a technician - could stay missing for good. It runs at start on the app's own
  payload folder only, once per six hours, without a dialog and with a line in the log; a folder
  the technician chose is still never touched, and the button stays as the manual way.

## 1.24.2 - December 30, 2026

- The Boot RAM disk card showed eight rows of "unknown" over a phone sitting in Recovery.
  The reader that turns `irecovery -q` into fields was anchored to the end of the line, and
  irecovery on Windows ends its lines with CRLF: a `$` that has to sit in front of the `\n`
  matched nothing in front of the `\r`. The same binary, read by the parser that does not
  anchor, named the phone in the log beside it. Both readers now read the line without
  anchoring its end.
- A read that fails on that card now says why instead of drawing the same eight unknowns,
  so "the phone printed nothing" and "the read did not happen" are no longer the same
  picture. The USB PID row stays empty on purpose: no read in the app reports a PID for
  the phone, and a number derived from the chip or the mode would be a guess.
- The refusal that gates a restore now names the folders it searched for an Apple log, so
  the one thing that opens the button is also the one thing the sentence tells him to do.
- A network call goes out through the proxy the system names and, when that proxy cannot
  resolve the host, once more with the proxies switched off; the log says when that
  happened. A failure now names the host and the exact URL, because `urlopen error` alone
  could not be traced back to the call that raised it. The same route covers the signing
  check at Apple.

## 1.24.1 - December 30, 2026

- A new page, Forensic snapshot, for the case where what is needed is a record of what a phone
  says rather than a repair: the operator name, the case reference and the statement that the
  device is yours and in your hand, one button, and one HTML report with the manifest inside it,
  beside the raw answer of every read it made.
- What it reads: the device identity (model identifier and model number, serial, UDID, ECID in
  decimal and hex, iOS version and build, board, name, connection mode), whether this computer
  holds a valid pairing record, the installed applications, the storage capacities in exact bytes,
  and the battery. Every read is written to the evidence folder exactly as the tool printed it
  before anything is parsed, so a wrong parser cannot destroy the answer it was given.
- Read-only, and the page says so: the argument allowlist refuses restore, erase, pair, install,
  restart and recovery entry by name, `idevicepair` is called with `validate` only, and the package
  imports no network module - a test asserts that against the source.
- A backup that already exists is the second source: it lists what the backup holds and pulls the
  files you name into the same evidence folder and the same manifest. It does not create a backup
  and it does not write into the backup folder. An encrypted backup is opened with a password read
  from standard input, used for the length of the call and never written to the evidence, the
  manifest or the report.
- The third stage orders what the two stages collected into a timeline, one row per artefact with
  its hash and its time, and every row says which clock its time came from - this tool's clock, the
  backup folder's file time, or the time the backup records for itself. It is a timeline of files,
  not of messages: content parsing is off in this build and the report says so.
- The report never claims more than was collected. A section that was not read says whether it was
  not collected or not available, a failed collection is marked partial with its reason, and the
  list of what this tool never collects - messages, photos, contacts, keychain, account and
  activation state, network traffic, location history - is printed in every report so that an
  absence in the document cannot be read as a finding.
- Every file and folder picker on every page opens again. The one line in the interface that bound
  the browse buttons was lost while this module was merged, and each picker button was left dead
  with no message; it is back, and the interface test that loads a console capture through one of
  those buttons now covers it. No build carrying the fault was ever published.
- The engine payload now carries `idevicepair`, so the pairing row is a real check when the payload
  has the tool; a machine with the older payload gets the derived row and the row says which of the
  two it is.
- Not verified at the bench yet: every answer the parsers were built against is a recorded sample,
  not a live read, and no snapshot has been taken from a real phone or a real backup. The page says
  that instead of presenting the route as tested.
- Carries everything 1.23.40 carried.

## 1.24.0 - December 30, 2026

- A new page, Forensic snapshot, for the case where someone needs a record of what a phone says
  rather than a repair: you write the operator name, the case reference and the statement that the
  device is yours and in your hand, press one button, and it writes one HTML report with the
  manifest inside it, beside the raw answer of every read it made.
- What it reads: the device identity (model identifier, model number, serial, UDID, ECID in decimal
  and hex, iOS version and build, board, name, connection mode), whether this computer holds a valid
  pairing record, the installed applications, the storage capacities in exact bytes, and the battery.
  Every read is written to the evidence folder exactly as the tool printed it before anything is
  parsed, so a wrong parser cannot destroy the answer it was given.
- Read-only, and the page says so: the argument allowlist refuses restore, erase, pair, install,
  restart and recovery entry by name, `idevicepair` is called with `validate` only, and the package
  imports no network module - a test asserts that against the source.
- A backup that already exists is the second source: it lists what the backup holds and pulls the
  files you name into the same evidence folder and the same manifest. It does not create a backup
  and it does not write into the backup folder. An encrypted backup is opened with a password read
  from standard input, used for the length of the call and never written to the evidence, the
  manifest or the report.
- The third stage orders what the two stages collected into a timeline, one row per artefact with
  its hash and its time, and every row says which clock its time came from - this tool's clock, the
  backup folder's file time, or the time the backup records for itself. It is a timeline of files,
  not of messages: content parsing is off in this build and the report says so.
- The report never claims more than was collected. A section that was not read says whether it was
  not collected or not available, a failed collection is marked partial with its reason, and the
  list of what this tool never collects - messages, photos, contacts, keychain, account and
  activation state, network traffic, location history - is printed in every report so that an
  absence in the document cannot be read as a finding.
- The engine payload now carries `idevicepair`, so the pairing row is a real check when the payload
  has the tool; a machine with the older payload gets the derived row and the row says which of the
  two it is.
- Not verified at the bench yet: every answer the parsers were built against is a recorded sample,
  not a live read, and no snapshot has been taken from a real phone or a real backup. The page says
  that instead of presenting the route as tested.
- Carries everything 1.23.40 carried.

## 1.23.40 - December 24, 2026

- If you pressed "Read from the phone" on the SysCfg page and got a line beginning
  "Error: AttributeError" instead of values, this release is for you. That button has not been
  able to read anything since 1.23.24: it stopped on a call to a method the program never
  defined, before it reached the phone, and the card printed the raw exception in place of an
  answer.
- The Parts Card has had the same fault since 1.23.38, the release that added it, because it
  reads through the same call.
- This is the repair, not the new SysCfg work. No feature is added, no read or write changes
  behaviour, and the backup, the write gate and the read-back are exactly as 1.23.39 had them.
- What you see now is the card's own sentence in your language - a phone that is not connected,
  locked or not trusted, or the drivers missing - in the place where the exception used to be.
- Carries everything 1.23.39 carried.

## 1.23.39 - December 24, 2026

- A second A5 option beside the Arduino page: a Pico running picom8. It is not driven by the app,
  because the firmware has no link to the computer at all - the Pico is the phone's USB host and
  the computer only supplies power, so there is no port to open and nothing to read back. The
  Arduino module is untouched.
- The section names the image for the model that was picked (8940.uf2, 8942.uf2 or 8945.uf2, from
  the same five-model table the Arduino path uses, so the two options cannot disagree), says how the
  rig is wired, what the LED means at each of its four patterns, and what to do next: move the
  phone to the computer, where the app reads the serial number and waits for `PWND:[checkm8]`.
- The firmware is not shipped with the application. It is someone else's closed binary with no
  licence, and putting it inside an installer that is distributed is a different act from holding
  a copy in a private repository, so the section names the file and where it comes from.
- Not verified at the bench: the coverage comes from someone else's description of the firmware,
  and the page says so on the panel instead of presenting the route as tested.
- Carries everything 1.23.38 carried.

## 1.23.38 - December 23, 2026

- Component pairing, end to end, on the SysCfg page. Every one of the twenty keys is a row: its
  code, whether it is paired, and which part it belongs to. The six keys normal mode reports are
  read over the cable; the other fourteen say the console is the only way, instead of showing a
  blank that would read as "not paired".
- A copy of the whole SysCfg region is taken before anything is written. It is saved as it
  arrived, beside the device record and keyed by the serial the phone reported, and it is
  verified by reading the region a second time and comparing the two answers. A write is
  refused without a verified copy for that exact serial.
- Writes go through the Diags console the technician opens on the card, and every write is read
  back. The card shows what the phone holds afterwards; a value that did not change says it did
  not change and is not reported as a success.
- The confirmation is the serial number typed by hand and compared with the phone's, together
  with the component and the code in the dialog. Nothing writes without it.
- The local set: every read stores the model, the components and their codes on this computer,
  keyed by serial, and never leaves it. The card shows how many devices and models the set holds,
  and a model is marked tested only where a write was read back on it. A model with no code in
  the set gets no write, because a value this program cannot point at is a value it will not write.
- The part names on the card follow the language on screen, not the map's English field names.
- Nothing here touches activation, iCloud or any lock. The write command form is the one the
  public purple-mode work uses and is not yet proved on his bench; the read-back is what keeps a
  wrong form harmless.
- The engine payload lock follows the mirror: nghttp2 1.72.0, nghttp3 1.20.0 and ngtcp2 1.27.0,
  which is what the build now serves. The engine zip and the installer differ from 1.23.37 for
  that reason as well as for the card.
- Carries everything 1.23.37 carried.

## 1.23.37 - December 23, 2026

- Wording pass over every sentence a technician reads in the interface, in all seven languages:
  36 catalogue entries changed, 78 values. No sentence was added to a value cell; explanations
  stay in the tooltip and the log.
  - 13 entries still held Arabic text in their Russian value (the parts-placement card, the
    Telephony block and the 16 December boot RAM disk note). They now read in Russian. The keys
    are unchanged, so nothing in the code moved.
  - One English string was left in the Russian catalogue ("the report header").
  - 21 entries named the same thing two ways on two pages (Журналы and Логи, Сведения об
    устройстве and Детали устройства, Скачать значение and Скопировать значение, Тыловая and
    Основная камера, Этап and Стадия, and similar). Each pair now uses one wording everywhere.
  - One sentence said the program checks the screen, touch, camera, Face ID, sound and buttons.
    Those tests run on the phone, so the sentence now says the phone's own diagnostics run them.
- Carries everything 1.23.36 carried.

## 1.23.36 - December 22, 2026

- Fixed the sweep that presses every utility control: it waited on a document-wide lookup, which
  for the exit button found the dashboard's copy - one the device card hides and disables unless
  the phone is in Recovery - instead of the button it had just pressed on the page in front of it.
  It now waits on that page's own control, so a live button is never reported as gated and a
  gated one still fails the run.
- Carries everything 1.23.35 carried, which was stopped by that wait: the Apple session view, the
  panic ranking, the NAND identity read, the NAND matrix cell panel, the MID lookup page, and the
  language fix that keeps a sentence in its key instead of the language it was raised in.

## 1.23.35 - December 22, 2026

One release carrying the batch, because 1.23.30 to 1.23.34 were stopped at the UI test and never
published.

- The Apple session opens in the program's own window with the six-step rail, the PDF filed by
  serial, one route from iPhone 12, the region line, and no workaround of any kind.
- The panic page ranks what the report is consistent with, from the report's own words, the
  reference row and the phone on the bench, and says plainly that it is not a verdict.
- The NAND page reads vendor, model, firmware and storage serial from the phone itself, and the
  matrix opens a cell's own panel.
- The MID lookup page, its table registered with the installer and the exe.
- Fixed: a sentence raised in one language stayed in that language on the page. The console line
  that carried an exception was composed around it, so the text froze in the language it was
  raised in and an Arabic sentence appeared on a Russian page. A catalogue sentence is now kept
  as its key and its values, and the log card paints it in the language on screen.

## 1.23.34 - December 22, 2026

- New page: MID lookup. A MID (0x010B) or a part name (S2MPB02) is answered from the master
  table the app carries: the company, the category, whether the part is RF, the MID width, the
  register the MID is read from, the notes, the source and the confidence, and the products that
  carry that MID with their own register, PID and default USID. No Excel and no workbook is
  shipped: the table is 165 MIDs and 38 products, written by tools/gen_mids.py, and the card
  prints the workbook it came from, its date and the first 16 hex of its sha256.
- A code the master holds only as board readings is not dressed up as a registered MID: the card
  says that, prints the row as the master wrote it and lists the phones it names. A MID the table
  does not hold says so with the number echoed back, and a bare number (4095) is not read as hex,
  because 267 and 0x010B are different parts and 0300 reads either way.
- ERR_SUM (register 0x24) is decoded in the code: the eight bits separate signal errors (frame
  parity on the line, so the lead, the probe or ground) from command errors (length, address,
  broadcast, which are the reader's), so a bad rig is not read as a bad part. It is not on a
  screen yet: the register is read over the RFFE link, and that link does not exist.
- The USID swap rule: a USID that matches the swap partner of the expected part (0x0B/0x09,
  0x0A/0x08) is reported as SCLK sitting high at power-up, not as a wrong part, and a USID outside
  those pairs is reported as outside what the sources describe instead of a named cause. Also not
  on a screen yet, for the same reason.
- 1649 tests pass, including the MID, ERR_SUM and USID suites and the rule that every sentence a
  technician can see is a catalogue key in all seven languages.

## 1.23.33 - December 22, 2026

- The NAND matrix header stays where it is read: it is pinned to the top of the scrolling table
  (checked by scrolling the table and reading the header's position back, not by eye).
- A cell now opens its own panel: the chip and the family it is answering for, reading and
  formatting spelled out in words rather than two letters, the code the sheet carries, and the
  sheet's own gloss for that code. The panel comes into view where he is looking; the row's own
  panel is still a click on the row, not on a cell.

## 1.23.32 - December 22, 2026

- The NAND page now reads the storage identity from the phone on the cable instead of only
  looking a part number up in the workbook: vendor, model, firmware and storage serial, taken
  from the phone's own IORegistry entry over the diagnostics relay the rest of the program uses.
- A field the phone does not publish stays a dash, and the note under the table says a dash means
  the phone did not publish it, not that the part has none. The keys the entry does carry are kept
  behind a fold, so a phone that names these fields differently can be sent back and the next
  build asks for the right names instead of guessing.
- A phone that hands over no storage entry gets a card that says so: that is an answer, not a
  fault in the program.

## 1.23.31 - December 22, 2026

- The panic page now ranks what the report is consistent with, using the report's own words, the
  reference row for its code, and the phone on the bench: free space, battery level and health,
  and its iOS version. Each row carries the evidence it rests on and, where the sources give one,
  the action they give.
- A report from another phone is named as such, and that phone's free space and battery are not
  used as evidence about it: the row that would have used them either disappears or keeps only
  the report's own words.
- The card says in its own line that this is not a verdict, that the rows name no faulty part, and
  when nothing matched it says that too instead of stretching the nearest rule.

## 1.23.30 - December 22, 2026

- The Apple session opens in the program's own window, the same WebView2 runtime that draws the
  app, instead of being handed to the default browser. On a machine with no runtime to draw a
  second window the page goes to the browser and the card says why in one line: the session is
  Apple's either way, and nothing here starts a test or reads Apple's result.
- The session card carries the rail the technician works down - prepared, session opened,
  diagnostics mode, tests run, result PDF, marks recorded. Each step stands on something that was
  recorded, never on an inference: the route the model gave, the moment the session opened, his
  own word that diagnostics mode came up, the suites he marked, and the PDF he saved.
- Where Apple offers the result as a PDF, he saves it from Apple's page and the program files it
  with this phone's record by serial number. The program does not make the PDF itself and says so.
- One session, from iPhone 12 onward: there is no 12/13 versus 14-and-newer split on the page,
  because there is none in Apple's session. Below the 12 the card says the model has no session
  and the record below it still works. The threshold that belongs to NeRD / Nearby Recovery, the
  probe-only BLE work, is not on this page.
- Apple's refusal is shown as it comes, in the window it comes in, with the plain line that the
  session is Apple's and this program cannot open it for him. The region notice and the record as
  the main path on that route stay where they were. No workaround, proxy or VPN hint is added.

## 1.23.29 - December 22, 2026

- The stranger check that guards a release downloaded six files and then walked the signed sums,
  which now name the source archive for the GPL program as well: it stopped at a file it had
  never fetched. It fetches that archive too and checks four files, so the source a stranger
  downloads is verified from outside like everything else.
- Carries the Apple diagnostics page, the mode history and the two fixes below, which is why it
  is the build to install: 1.23.27 and 1.23.28 were stopped before they published.

## 1.23.28 - December 22, 2026

- The models list was unreachable: `models_list` was written as a staticmethod that still asked
  for `self`, so the page's call arrived with no argument and the log said "missing 1 required
  positional argument: 'self'". It is an ordinary method again, and a test now fails if any
  method the page calls hides the instance it cannot pass.
- The updater installed a new exe and left the engine payload as it was, so a tool the new build
  can use - the wallpaper reader is the one that reached a technician - was missing for good and
  no update could ever bring it. The payload is now fetched again when any tool this build names
  is absent, required or optional, and the attempt is remembered for six hours so a payload that
  genuinely lacks a tool does not download itself on every launch.

## 1.23.27 - December 22, 2026

Apple's own diagnostics session, opened and recorded, never simulated.

- New page "Apple diagnostics", after Bench check. It decides the route Apple's model list gives
  the phone on the cable: iPhone 12 and 13 reach diagnostics mode from the button sequence and
  are then driven from Apple's console in a browser; iPhone 14 and later run the same suites on
  their own screen from Recovery Assistant. The rule is the model, not the chip: an iPhone SE
  (3rd generation) carries the A15 of an iPhone 13 and still takes the browser route.
- The page carries the steps Apple documents, the serial number the program read (editable, with
  a copy button), and one button that opens getsupport.apple.com/self-service-diagnostics in the
  default browser and records that it was opened. Nothing is sent to the phone and nothing is
  written to it.
- Six rows, Apple's suites: Mobile Resource Inspector, display pixels, multi-touch, camera image
  quality, Face ID and speaker audio. Each row says who judges it - the phone or the technician -
  and each row starts as not run. Passed and issue found are the technician's answers about what
  Apple showed, stamped with the time he gave them. The program does not run the tests and cannot
  read Apple's result, and the page says so in words above the rows.
- The internet requirement is on the card: the phone joins Wi-Fi and Apple runs the tests, so a
  bench with no connection cannot start a session, and the page says that before the steps.
- The answers stay on this computer in apple-diagnostics.json, by serial number, and nothing is
  exported: this is the technician's screen, not a customer document.
- Apple's console route is the Self Service Repair diagnostic, which Apple lists in 37 countries;
  the route on the phone itself is not part of that programme. Whether a session opens where the
  technician works is not something this program can establish, and it does not claim to.

## 1.23.26 - December 22, 2026

- The device card now keeps a mode history: every mode the phone was seen in, in order, with the
  moment this program saw it, and the PWND marker when the phone announced one. One line per
  change, not one per check, so a phone that sits in Normal for an hour is one line.
- The times are the program's own clock and the card says so: the probe runs every few seconds,
  so a transition is stamped when it was noticed, never presented as the phone's own instant.
  The list lives for the run and starts again with the program.
- Two column labels that were written into the page as English literals are catalogue keys now,
  and the accessory table's row ids are ids rather than words: the page carries no English
  sentence of its own, which the key test checks.

## 1.23.25 - December 22, 2026

- The engine payload carries one GPL-2.0 program, ideviceinstaller, and the notices said it was
  not shipped. It is shipped, it works, and the notices now say so: the licence text travels in
  the installer and inside the payload archive beside the binary.
- Every release that ships that binary now also ships its complete corresponding source, built
  from the pinned upstream revision and refused unless the checkout is at that revision, with the
  build flags that produced the binary. The notice also makes the written offer, good for three
  years, so the source stays obtainable after a release scrolls off the page.
- The two sentences that told the technician the tool was left out of the build are gone: the
  Apps page now says the engine has no ideviceinstaller only when that is true.

## 1.23.24 - December 22, 2026

- SysCfg page: a second card, the accessory table. Fifteen rows - Wi-Fi, Bluetooth, cellular,
  serial, mainboard, battery, both cameras, screen, MtSN, Touch ID serial, Touch ID, Lattice,
  DistSens, Radar - each with the SysCfg key it maps to where the mapping is documented, and the
  value this phone reports for it. A component whose identity does not live in SysCfg carries no
  key rather than a guessed one.
- The read column fills from one read of the phone in normal mode, shared with the map card, so
  the same key cannot show a value in one card and a dash in the other. Four rows fill on a
  trusted phone; the rest stay dashes because that mode cannot reach them.
- Two columns are deliberately empty and the page says why: the code column, because the code in
  the commercial tools is read from that phone rather than being a constant, and the factory
  column, because that value belongs to the tool maker's database and this program does not have
  it. Nothing is invented to fill them.
- The unbind control sits in the layout disabled, with one line saying the write channel is not
  established yet, so it does not read as a control that failed. The page carries the warning in
  the technician's own sense: do not unbind a part that is not original.
- The SysCfg read now runs in normal mode over the same trusted USB connection the rest of the
  program uses, and the Diags serial client is removed with its port picker.

## 1.23.23 - December 22, 2026

The SysCfg page reads the keys from the phone.

- New: on the SysCfg page, choose the Diags port and read the keys off the phone. The phone in
  Diags presents a serial console; the program opens it at 9600 8N1, sends `syscfg list` and
  `syscfg print` for each key, and shows the answer in a column of its own, marked as read from
  this phone.
- A key the phone does not answer is empty - not a zero, not a dash that would read as a value.
  A key the phone does not list is not asked for. The IR camera, the Face ID module and the
  ambient light sensor are not SysCfg keys, and the page says so rather than reporting a failure
  for a part this console cannot reach.
- New: save the whole answer to a file - the port, the time, every value, every key that did not
  answer, and the raw list. That file is the backup a write will be required to take first.
- Read only, and read only by construction: the console client can send the two read commands and
  refuses anything else. There is no write control and no unbind control in this build.

## 1.23.22 - December 21, 2026

The SysCfg map has its own page, and the NAND buttons carry no numbers.

- New: SysCfg_Component_Map, a reference page beside Purple (Diags). The twenty SysCfg keys with
  what each means, its type, the UI field it corresponds to, how strong the evidence is and the
  caveat that goes with it. It prints no value beside a key, because this program has not read
  one, and the page says so rather than leaving an empty column to be misread. LCM#, whose type
  the workbook marks uncertain, stays marked uncertain.
- The page states the boundary the workbook states and no more: the map covers the devices that
  support Purple/Diags mode, the boot evidence in the file is one device (iPhone12,1 on CPID
  8030), and the file says the boot image is not generalised. It prints no support list the file
  does not carry.
- Changed: the four package buttons on the NAND page read BGA60, BGA70, BGA110 and BGA315 with
  no count beside them; the row count stays in the line above the table.
- Fixed: the NAND legend said the three marks were in the model column; they are in the device
  columns, and it says so in both languages.
- Fixed: the SysCfg card repeated the page heading and its subtitle; it starts with the boundary
  line now.

## 1.23.21 - December 21, 2026

The NAND page shows his workbook by package, from the copy he signed off.

- New: four buttons on the NAND page - BGA60, BGA70, BGA110, BGA315 - and pressing one shows the
  rows in his P13_Disk workbook that carry that package: model, manufacturer, capacity, die mark,
  the package as written, the NAND ID where the row has one, the twenty generation columns, and
  the compatible-models string after them. The buttons carry their counts: 62, 38, 158 and 115.
- The table is generated from the workbook itself by tools/build_nand_packages.py, and the
  workbook ships beside it so the table can be rebuilt and checked: 377 rows, 255 with a NAND ID,
  294 with a compatible-models string, 271 with a die mark. A package string belongs to its base:
  BGA110-S4E, BGA110-S5E and BGA110-S5E(Thick) are BGA110 rows, BGA315-S5E and BGA315-S6E are
  BGA315. Two rows say BGA52 and two have no package at all, so 373 of the 377 rows are under a
  button; those four are counted in the file, not drawn under any of them.
- Three states stay three: √ supported, × not supported, and · for a cell the workbook leaves
  empty. An empty cell never becomes ×, and a row with no NAND ID shows a dash instead of one.
- The workbook is reproduced exactly as he sent it, including the two places he flagged in his own
  review: SDSEEGGKH carries S5E in the die column against a package that says S4E, and
  H23BFG8127AEQ-BC has no package. Both are shown as the file has them. The table is built from
  the copy he signed off, the one that carries KLBIGAN5EBF1V3A1 after his Samsung correction.
- The Chinese manufacturer names never reach the page: the row carries a key and the catalogue
  holds the name in every language.
- This build also carries 1.23.18 and 1.23.19: the details panel taking the whole page, the value
  beside its label, the ECID hex under its decimal in Arabic, the details page as a report table,
  EID and SEID gone because no source provides them, the customer wallpaper, the Recovery exit
  button, the startup language fix and the Updates page fix.

## 1.23.19 - December 21, 2026

The NAND page shows his workbook by package.

- New: four buttons on the NAND page - BGA60, BGA70, BGA110, BGA315 - and pressing one shows the
  rows in his IPhone_Disk workbook that carry that package: model, manufacturer, capacity, die
  mark, the package as written, the NAND ID where the row has one, the twenty generation columns,
  and the compatible-models string after them. The buttons carry their counts: 66, 39, 161 and 123.
- The table is generated from the workbook itself by tools/build_nand_packages.py, and the
  workbook ships beside it so the table can be rebuilt and checked. A package string belongs to
  its base: BGA110-S4E, BGA110-S5E and BGA110-S5E(Thick) are BGA110 rows, BGA315-S5E and
  BGA315-S6E are BGA315. The two BGA52 rows and the two rows with no package belong to none of
  the four buttons and are counted, not dropped: 389 of 393 rows are under a button.
- Three states stay three: √ supported, × not supported, and · for a cell the workbook leaves
  empty. An empty cell never becomes ×, and a row with no NAND ID shows a dash instead of one.
- The Chinese manufacturer names never reach the page: the row carries a key and the catalogue
  holds the name in every language.
- This build also carries 1.23.18: the details panel taking the whole page, the value sitting
  beside its label, the ECID hex under its decimal in Arabic, the details page as a report table,
  EID and SEID gone because no source provides them, the customer wallpaper, the Recovery exit
  button, the startup language fix and the Updates page fix.

## 1.23.18 - December 21, 2026

The details panel takes the page, and a value sits with its label.

- Fixed: the details panel sat in the narrow column and left an empty band down one side, which
  reads as a page that failed to lay out. An open details or diagnostics panel now spans the whole
  width between the nav and the window edge, in either direction, and the cards from the side
  column become a row beneath it.
- Fixed: the value column started at the far edge of the row. The label column is a fixed 210px -
  the longest label the page has - and the value begins immediately after it, so label and value
  read as one line and the rest of the width is space at the end of the row. The copy control sits
  beside the value it copies instead of in a column of its own.
- Fixed: the ECID's hex line was a block-level left-to-right run inside a right-to-left row, so in
  Arabic it landed on the opposite edge from its decimal. It now hangs under the value at zero
  offset in both languages.
- This build carries everything in 1.23.17 as well: the details page as a report table of four
  named groups, a value cell that holds a value or a dash and never a sentence, EID and SEID gone
  because no source this program reads provides them, the customer's own wallpaper read from
  SpringBoard, the Recovery exit button with lighter card buttons, the startup boxes speaking the
  chosen language, the Updates page opening with content, and the sidebar line removed.

## 1.23.17 - December 21, 2026

The details page reads as a report, and the card does more of the work.

- New: the device details page is a report table, not four columns of label/value pairs. Four
  named groups - identity, radio and network, activation and region, hardware and storage - with
  the values in one column down the page, identifiers monospaced and never wrapped, a hairline
  between rows and every second row shaded so a serial can be followed across the width.
- Changed: a value cell holds a value or a dash. A cell with no reading is a dash, and the reason
  is the cell's tooltip and the log; the repeated "not available in this mode" sentence that filled
  thirty cells is gone from the table. A boolean the phone answers is yes or no in the reader's
  language, and a boolean it did not answer is a dash - never a made-up no.
- Changed: EID and SEID are no longer rows, because no source this program reads provides them.
  Neither is in a lockdown domain and the Secure Element is not a service the device speaks over
  USB, so a row for them could only ever be a dash the technician has to explain.
- New: the device card shows the customer's own wallpaper, read from the phone's SpringBoard
  service over USB and never written. It is our own code with no new dependency; the picture is
  optional, and the card draws the plain phone when the read does not answer.
- New: the device card can take the phone out of Recovery and reboot it, and says what happened.
  The button is there in Recovery and DFU only. The card's buttons are lighter and the exit button
  takes its own line, so the card is no taller than before.
- Fixed: the boxes shown before the main window opens speak the language already chosen, so an
  Arabic or English machine no longer gets a Russian dialog on startup.
- Fixed: the Updates page opens with its content instead of an empty panel.
- Fixed: the sidebar no longer carries the "update-only workflow" line.
- New: the Arduino page says what Stop does - it stops the app and closes the port while the board
  keeps running.

## 1.23.16 - December 20, 2026

The row he selected stays readable.

- Fixed: the selected row in the NAND matrix keeps its R and F marks legible. In the light theme
  the selection is a pale blue tint instead of the dark navy, so the dark green and dark red
  marks read on it.
- Fixed: in the dark theme the selected row keeps its navy and now draws those marks light, so
  the same row reads in either theme. The row is selected exactly when the technician is trying
  to read those marks.
- New: the board page reports the payload OUT codes the sketch never checks. The overwrite and
  payload loops print the status of every packet and never read it, so a run whose packets came
  back non-zero still ends with `Done!`; that run now ends not confirmed, with a step naming how
  many of how many, and never claims the phone was pwned. The success line says where the proof
  is: a pwned phone answers with the serial `PWND:[checkm8]` in pwned DFU.
- New: his two notes about the board wait for the port. The sketch is uploaded by hand in the
  Arduino IDE, and the TX LED has to blink after Start, else the board is unplugged and plugged
  back in; both are shown once a port is chosen, not on a page where nothing has been chosen.
  The port list now loads when the page opens, and it opens on "Choose a port".
- Fixed: on the Arabic page the Latin words in the board sentences came out in the wrong order. `Done!`, `PWND:[checkm8]`, `payload`, the COM port and the model id are now each wrapped in an explicit left-to-right isolate, so the word reads left to right, the Arabic around it keeps its own direction, and the sentence's full stop stays at the end of the sentence. The same run keeps the token on one line, so a serial is never read as `PWND:` at the end of one line and `[checkm8]` at the start of the next. The log block is Latin from its first line to its last and stays left to right as a whole.
- Fixed: a run whose packets came back non-zero no longer opens with `Done!`. The sentence now opens with the pwn being unconfirmed, keeps the fact that the sketch finished inside it, and puts the `PWND:[checkm8]` check next, because on a bench the first word of the line is the one that gets read.

- New: the device details card is a table, not a list of labels and values. Four columns a technician names out loud - identity, radio and network, activation and region, hardware and storage - each with its own tint, so a group is found by looking instead of by reading every label. Every field that was on the card is still on it. Identifiers are monospaced and never wrap: a column too narrow for one scrolls the table sideways rather than splitting a serial, and the columns follow the reading direction, so the first one is the first one read in Arabic and in English alike.
- Fixed: a boolean on the details card was printed as the phone's own `true`/`false` in every language. It is a word in the reader's language now, and a boolean the phone did not answer is a dash rather than an invented No. The same pass keeps a None, a null or an empty list off the card, and prints the activation constant as a word instead of `Activated`.
- New: a third theme, Violet, taken from the two dashboard screenshots he sent. Page `#0B1121`, card `#191F2F`, line `#333A55`, accent `#FF5C9E`, and the violet-to-pink primary gradient `#6C13FB` to `#FE357B`. The theme button cycles light, dark and violet; light and dark are unchanged.

- Fixed: a page that painted nothing. The shared render function read its values with no guard - `s.paths.ipsw`, `s.lines.forEach` and two dozen more - so one missing value threw and every panel painted after that line stayed empty. The pages were always there; a hole in the state stopped them. Each value now arrives as an empty shape, each renderer is called on its own so one failure cannot take the rest, and a renderer that still throws writes its name and its error to the log, which is the only place a windowed build can say it.

- Fixed: the pages below Purple came up empty. A stray closing tag in the Purple page's markup closed the main column early, so the fifteen sections from Settings to the end of the sidebar were parsed as children of the page body and laid out underneath the window frame. They were always there and always painted - the window never showed them. The sections are inside the column again, and a test now holds that structure and that an opened page starts at the top of the column instead of below it.

- New: the Purple page's intro is four numbered steps instead of one comma-run sentence - the phone in DFU, the UART cable to the computer, iBSS and iBEC from the folder or from the IPSW, then Diags - and the note that the images are signed by Apple stands under them as one sentence of its own.
- Fixed: on the Purple page the chosen folder and the chosen IPSW are status pills under the buttons that chose them, each showing the name it was picked by instead of a full path, with the full path on the pill's own tooltip. The two "not chosen" lines that sat at the bottom of the card with no field beside them are gone; a folder or an IPSW that was chosen but cannot be used keeps its value on the pill and puts the reason in the log, where explanations belong. The page title is printed once instead of twice, the boards card is titled for the device it asks for, its picker no longer repeats its own prompt as a label and again inside the field, and the two short cards sit side by side so the page reads as panels instead of empty strips.
- Fixed: the parts page opened with a bare dash where the state of the read goes. Nothing is drawn there until a read has something to say.
- Fixed: the caveat that a verdict of genuine or replaced needs the maker's factory archive is a line in the log now, not a sentence on the card a customer reads. The page keeps the reassurance that the phone's history stays on this computer.
- Fixed: the two checkboxes on the Purple page say what they do. The first was `boot-args usbserial=enable (changes NVRAM)`, a verb with no subject, and is now `(written to the phone's NVRAM and kept after a restart)` - what it turns on and the fact that the change stays. The second said it allowed a substitution and that something was marked on a line, without saying which line: it now says the Diags image may come from another board and that this board's row carries a warning. Neither promises the change can be undone: the exit button clears boot-args only when its own record carries this phone's ECID.
- Fixed: a borrowed Diags row named its donor twice - once in a warning pill and again in the sentence beside it. The pill is gone and the sentence carries both facts in the warning colour: which board the image came from, and that it was not tested on a phone. No sentence explains why the app had to borrow.

## 1.23.15 - December 20, 2026

The window draws its page from a file, and says so when it cannot.

- Fixed: the window page is written to a file and opened by URL instead of being handed to
  WebView2 as one string. A string becomes NavigateToString, which refuses a page near 2 MB and
  fails with no error anyone can see; the page is 1,397,410 characters, 2.79 MB as UTF-16, and
  the window opened empty. A file has no such ceiling.
- Fixed: a page that never reaches the renderer is said out loud. The window reports the failure
  on screen and writes the reason to %LOCALAPPDATA%\HDRecovery\webview.log, so an empty frame
  is never the only thing a technician has to send.

## 1.23.14 - December 20, 2026

A window that opens. The runtime it draws with, and the self-test that should have said so.

- Fixed: a window with nothing in it. The app now checks for Microsoft Edge WebView2 Runtime before
  it creates the window and says what is missing in a dialog, naming
  MicrosoftEdgeWebView2RuntimeInstallerX64.exe, instead of opening an empty frame. WebView2 does not
  raise when it cannot start: pywebview logs one line and the frame stays empty, so nothing was ever
  shown and nothing was ever written down.
- Fixed: Setup no longer blames the internet. When the runtime is missing it installs it from a copy
  beside the setup, or from the copy the offline setup carries, silently and with no network; if
  neither is there it names the exact file to copy in and stops. It used to offer a download page,
  which on a machine that is online but missing the runtime reads as "there is no internet".
- New: `BUILD_SETUP.cmd /offline` builds a setup that carries Microsoft's Evergreen standalone
  installer inside it (about 150 MB), for a machine with no internet at all.
- Fixed: the self-test now reports the renderer, the WebView2 runtime version and the pywebview
  version, fails when the runtime is missing, and assembles the window page from the shipped
  ui.html. A green self-test beside a blank window is what cost an hour.
- Changed: pywebview is pinned to 6.2.1. It was `>=5.4,<7`, so every build could ship a different
  renderer with no code change between them.
- Added: pywebview's own error line goes to `%LOCALAPPDATA%\HDRecovery\webview.log`. A windowed
  build has no console, so that line, the only thing WebView2 says when it cannot start, was being
  dropped.

## 1.23.13 - December 20, 2026

From a phone in DFU to the Diags image, on the route he runs on his bench.

- New: a device picker above the board table, grouped into phones and iPads, named the way a
  technician says them (iPhone 6, iPhone 6s Plus, iPhone 7, iPhone X, iPad Air 2, iPad mini 4).
  Each entry shows its board and chip; choosing one selects that board's row. A device whose
  board this build does not carry is still listed and marked "not in the table". The five iPads
  his folder carries that no public list names are named as he named them, with their model
  numbers, and the two dies of the A9 in the 5th Gen iPad (J71S/J71T) are two boards that each
  say which die they are.
- New: a Purple mode page. It reads the board the phone reports in DFU (CPID, BDID, MODEL,
  PRODUCT, ECID), reads the folder of images he points at, and shows one row per board with what
  that board can do. A board with no image in the folder says so; a partial set names the file it
  is missing; a board this build's Apple table does not carry is a row named by its file.
- New: stage 1 and stage 2 come from the IPSW when the folder has none. The manifest's own
  identity for the board names `iBSS` and `iBEC`; the page says which iOS version it sent, so a
  version that hangs can be swapped for another. The Diags image still comes from the folder,
  because an IPSW does not carry one.
- New: the diag chains are ordered by die, then by board, with the CPID per board from Apple's
  own board identities. N69 is the S8003 part, so it takes N71m and N66m first and N69u (the same
  board, other die) after them; N71m and N66m take each other's die before their own board's
  other die. Every borrowed row keeps its reason and "not tested".
- New: a borrowed diag takes stage 1 and stage 2 from the oldest IPSW chosen for that board,
  even when the folder carries its own, and the page shows the diag's build and date beside the
  stage 1's. A gap of three years or more is a warning; a payload with no date is reported as
  unmeasurable rather than guessed.
- New: an exit control on the Purple mode page. It reads the phone rather than trusting the last
  run, clears the boot-args only when its own record names this phone's ECID (otherwise it says it
  left them alone), restores `auto-boot true`, sends `reboot`, and reads the phone again to say
  what it answered. A phone that does not answer gets the manual combination for its own board,
  and a board with no recorded combination is told so rather than given a generic "hold Power".
  It never claims the phone is out of purple because a command returned without error.
- New: the upload, step by step, with a result and a reason for each: iBSS, the wait for
  recovery, iBEC/iBoot, `boot-args usbserial=enable` (optional, it changes NVRAM), the Diags
  image, `go`, and what the phone reports afterwards.
- New: a borrowed Diags image, under his rules. When a board's own diag is missing, the row may
  borrow one: D101 takes D10's, D20 and D21 take D2X's, N66m and N71m take N66's and N71's, N69
  takes N69u's. A borrowed row is its own state: a "diag from X" pill, the reason in the sentence
  (same chip family, or the same board with another die), and "not tested". A switch turns it off,
  and with it off the program refuses rather than substituting. The log records the loan before
  the first byte is sent.
- The image classifier reads the build banner as well as the 4CC: the A12/A13 diags are wrapped
  as `ibec`, and a plain four-character read would have sent them as stage 2. A file named iBEC
  that carries a factory banner now lands in the diag slot, and the row says which piece decided.
- Purple mode is not a jailbreak and this page carries no exploit wording: the images are
  Apple-signed and a DFU bootrom takes them for its own board. The checkm8 words stay on the
  Arduino page.
- No image is in this build, and no UnlockTool file; a test pins that the packaged-file list
  carries none. The IM4P type inside each file is read before it is sent.
- Not proven: no phone was connected and no Windows machine ran this. `docs/purple-mode.md`
  records exactly what is unproven.

## 1.23.12 - December 20, 2026

Two verdicts before the phone is taken in, side by side at the top of the details page.

A technician asks two questions before he accepts a device: is it managed, and is its IMEI
registered. Both answers already existed on this page, in two cards further down. The strip
puts them where the decision is made, and each cell opens the card it came from.

- New: «Проверка перед приёмкой», two cells above the groups. Both are built from what the
  cards below computed - the same management read, the same تليفوني record - so the strip is
  never a second opinion.
- MDM: supervised with the organization named, supervised with the organization not published,
  not supervised, or unknown when the read failed. Unknown is never a No, and "not supervised"
  says the management profile could not be read rather than implying a clean bill.
- تليفوني: the status a technician recorded - registered, not registered, looked at and not
  decided - or that nothing is recorded yet. There is no API for that service and the strip
  says so in the line under the word; no cell can show a tick nobody typed.
- When the IMEI on the cable is no longer the number in the record, the cell leads with that and
  carries the 90-day warning, because that is the fault that costs a customer his signal.
- Every state is a word, a colour and a sentence, and the word is what changes colour: amber for
  supervised, red for a moved number or an unregistered one, green only for a status the
  technician typed, grey for not supervised and for nothing recorded yet.

## 1.23.11 - December 20, 2026

The page says whether the phone is managed, and who to ask about it.

A customer arrives with a phone that shows an enrollment banner, or a technician needs to know
before he sells it. The card answers what the phone answers, and names the only route there is.

- New: a ninth group, MDM and management. Supervision is read from the phone's own answer -
  `com.apple.mobile.chaperone` / `DeviceIsChaperoned` - and the row prints that path under the
  value, like every other row on the page.
- The organization, its identifier and the enrollment identifier are shown when the phone
  carries them, each with the exact key it came from.
- Kept refused, with where the value lives: the management profile list is served by the
  MCInstall service, and this build has no client for it. The rows say the profile list is on
  the phone - Settings → General → VPN & Device Management - rather than printing a No this
  program did not read. No enrollment identifier is not the same as not enrolled, and the card
  never says it is.
- A call that does not answer is reported as a call that did not answer, so a cable problem
  never becomes "not managed" on a customer's phone.
- One line for the customer, copyable: supervised by whom, and that only the organization can
  release the device, through Apple Business Manager. When the read failed, the line claims
  nothing.
- Detection only. Nothing in this release removes, defeats or works around an enrollment, a
  supervision flag or a profile, and a test fails the build if any call in that module is not a
  read-only query.
- Fixed: a details group whose id had no colour printed an invisible white title on white. The
  header band now has one for the new group.
- Fixed: a row carrying a sentence broke words in half ("profil / e") because the value cell
  broke anywhere. Long serials still break; prose now breaks at spaces.

## 1.23.10 - December 20, 2026

The page can hand over the registry it read.

Every row on the device details page already names the entry and key behind it. That name is
only useful if the technician can open the same entry, so the page now writes it to a file.

- New: «Сохранить IORegistry в файл», beside Copy all and Read again. It writes the whole
  registry as the relay answers it, then every entry the page reads, by name, as `key = value`
  lines nested the way the registry nests. Nothing is truncated, and nothing on the phone
  changes.
- The file is named after the serial and the moment - ioregistry-<serial>-<YYYYMMDD-HHMMSS>.txt,
  in the app's own logs folder - so two dumps never overwrite each other. After a press the page
  shows the size, the name and the folder, with two buttons: copy the path, open the folder.
- A call that fails is written in the file as the reason it failed, so one bad call does not
  cost the rest; the whole-registry request is the one that comes back empty on newer iOS. If
  nothing answered at all, no file is left behind and the card says why.
- Fixed in the build: a verified release now marks itself latest. The workflow published every
  release as a prerelease, so releases/latest kept serving an older version, and the download
  page an older Setup, until someone ticked the box by hand.

## 1.23.9 - December 19, 2026

The rows that pointed at a node now read it, and name the entry they read.

Nine rows on the device details page answered with one sentence: the value lives in an
IORegistry node this build does not read. That sentence was the program admitting it had not
looked, and it was wrong in both directions: two of those values are not in a node at all, and
several are published where the same relay can read them.

- New: a probe that reads each entry once and answers every row that needs it. A row that read
  a value now carries the entry and the key beside it, so a technician can open the same entry
  himself; a row that read nothing names the entries it asked, which is a different sentence
  from a row nobody asked.
- Read now, each with its source: the NAND cell width (TLC) from ASPStorage
  default-bits-per-cell, the partition scheme from PartitionType, the radio the phone is
  registered on from ActiveWirelessTechnology, the IMSI from the phone's own carrier block, the
  SIM tray constant, the telephony capability, the Wi-Fi module from the controller entry, and
  the component serials the camera node publishes. A serial is taken only from a key that ends
  the way the phone ends a serial key and names the part, so the IR camera and the dot
  projector no longer compete for the same key.
- Kept refused, with where the value actually lives: the Wi-Fi serial number is factory data on
  the NAND, read with a programmer or from a dump. The row says that instead of claiming a node
  it never asked, and the vibrator and cover codes name the entries that did not have them.
- Fixed: the region row showed the region the phone was sold in. RegionInfo (VC/A) is the sales
  region and the phone's own Locale (en_EG) is the region it is set to; each has its own row
  with its own name.
- Fixed: the hardware-version row showed the board's name. HardwareModel (D53gAP) is the board,
  and the hardware version is the SoC's own chip id, which every other tool prints as the hex
  CPID (8101 on this model). Two rows, two names.
- New: three facts Apple publishes about the model rather than about this phone - screen size,
  screen resolution and the release date - from a model table that carries the page each row
  was read from. They are labelled as model facts. The manufacturing date stays refused: that
  one is Apple's record for this serial.
- Investigated, not tuned: the charge-cycle count and the battery's health. Two counters exist
  on one phone - the entry's top level and the pack's own BatteryData - so both are read, and
  when they disagree the row keeps the number it showed and names the other one. The phone's
  own maximum-capacity percentage now has its own row beside the capacity ratio, which is what
  two tools showing 100% and 91% on the same battery are actually reading.
- Fixed: the jailbreak row said the same thing as a field the phone withholds. It says not
  checked now and names the read that would settle it, and it never prints No.

## 1.23.8 - December 19, 2026

The two numbers in the warning are labelled, not joined by an arrow.

- Fixed: the board-swap warning printed the old and the new IMEI on one line with an arrow
  between them. In an Arabic paragraph the reader starts from the right, so he met the new
  number first and then an arrow pointing away from it, and the pair could be read backwards.
  Each number is now its own labelled row - «الرقم القديم» and «الرقم الجديد» - with its own
  copy button, under an «IMEI 1» and an «IMEI 2» heading, in the same three cells as the rows
  above it. A number he has to copy no longer shares a line with a neutral character.
- Checked while there: no path in the program can print a date in the future. Every date on the
  card is the moment a read happened, written by the machine's own clock as it happened. The
  screenshots for 1.23.7 were rendered from a fixture whose second read was dated a month ahead,
  which is what made one date look impossible; that fixture now starts in November and ends
  today, so the evidence cannot show a date the program could not have written.

## 1.23.7 - December 19, 2026

The card that tells a technician the phone he is about to hand back may lose its signal.

- New: an IMEI registration card on the Device Details page. It reads IMEI 1 and IMEI 2 from
  the phone, each with its own copy button, and a button that opens NTRA's «تليفوني» page in
  the browser. The program does not query the service: it has no public API, and a guess
  dressed up as a check is worse than a row that says who did the checking.
- New: the board-swap warning, which is the reason for the card. The IMEI the phone reports is
  compared with the IMEI recorded for the same serial the last time it was on this bench. When
  they differ, the card says so above the rows with both numbers, and cites Apple's page on the
  90 days (support.apple.com/en-us/124645, published 14 December 2026): the customer has 90
  days from the moment the Egyptian SIM is activated on the network to register the new number,
  and if it is not registered the status bar shows "No Service".
- New: the status is the technician's answer and never the program's. Registered, not
  registered or not checked is stored per serial number with the moment he set it, in
  %LOCALAPPDATA%\HDRecovery\imei-registration.json, and the card prints that path. A record
  with no answer says so rather than defaulting to registered, and a status set before the
  number changed is marked as belonging to the old number instead of being shown as the
  current one.
- Fixed: a note under a row on the details page ran on inside the value cell in the value's own
  weight. It is its own line in the small grey type now, and it reads in the direction of its
  own first letter, so an Arabic note is not laid out as if it were Russian.
- Fixed: a row whose value is not meant to be pasted somewhere else offered a copy button for
  it. A refused row keeps its empty third cell, so the column stays straight.

## 1.23.6 - December 19, 2026

The NAND table says its status in the page's language.

- Fixed: every row's status column, the status filter and the open row's own header line printed
  the sheet's English word "Expected" inside an Arabic page. It reads متوقع now, and the one row
  the sheet marks as a class C candidate reads غير مؤكد — مرشّح من الفئة C. A status word this
  table does not know is printed exactly as the sheet has it rather than guessed at; brands,
  capacities, types, modules and part numbers stay Latin, because they are identifiers.
- Checked while there: the other word-shaped values in that table are brands (SK Hynix, Samsung,
  SanDisk, Toshiba/KIOXIA, YMTC) and types (S3E to S6E), which are names and stay as they are.

## 1.23.5 - December 19, 2026

The version row asks the phone a second time instead of leaving the question open.

- Fixed, as far as a reading can: when the iOS version arrives from the global answer without
  its separator, the domains that own that key are asked directly, and a dotted answer there is
  taken as the phone's own. Nothing rebuilds the number: a dot this program invented would turn
  27.2 into 2.72 on a bench tool. The row names the domain it read when the second question is
  the one that answered.
- Checked and ruled out, so it is written down rather than assumed: the formatter prints the
  string verbatim, the parser turns a dotted answer into a dotted string, no code in this tree
  replaces, splits, parses or rebuilds the version, and the 1.23.1 row was the raw value too.
  What is left is what the engine's ideviceinfo prints for that key on his machine, and the
  second question is the way to settle it without asking him to run anything.

## 1.23.4 - December 19, 2026

The details page drawn right: every row fills its three cells.

- Fixed: on the new details page a row with a note, and a row with no value, each left the grid
  one cell short, so every row after the first of them slid a column to the left and the labels
  were squeezed into a sliver at the edge. The note now sits inside the value's own cell and a
  refused row keeps an empty third cell, so the page is one straight column all the way down.
  Found by rendering the whole page and looking at it, not by reading the code.
- Fixed: a failed update download says what failed. Every network failure - no DNS, a refused
  or reset connection, a certificate that did not verify, an HTTP status, a timeout, a body that
  stopped short, a file over the ceiling, a full disk - arrived as the single word
  download_failed with nothing behind it. Each kind has its own code, its own sentence in all
  seven languages, and the exception's own name and text beside it.

## 1.23.3 - December 19, 2026

The page that shows the whole phone at once, and the five faults the screenshots found.

- New: one Device Details page. Every field the other tools show is on one screen, grouped in
  their order - identity, dates, battery, SIM, baseband, radio, processor and storage, parts -
  each group with its own colour. Every value copies with one press, and one button copies the
  page. A field the phone does not give keeps its row and says why: not published over the
  cable, a record in Apple's database rather than a reading, an IORegistry node this build does
  not read, or MobileGestalt, closed since iOS 17.4. No row is hidden and no value is invented.
- Fixed: the diagnostics list drew a dash for the display serial and both camera serials it had
  just read, while the verdicts card beside it printed them.
- Fixed: one page printed two sizes for one phone. The verdicts card divided by 2^30 while the
  diagnostics list and the device card print decimal gigabytes, so the same phone read 59.6 GB
  on one row and 64.0 GB on the row above it.
- Fixed: two check names reached an Arabic screen as the raw words "user" and "statistics".
- Fixed: seven labels on the details panel were English inside an Arabic page: Model number,
  Modem firmware, Wi-Fi address, Bluetooth address, Time zone, Hardware model, Password
  protected. They are translated in all seven languages now.
- Fixed: the TrueDepth note - this row is the FrontIR module, not a second reading - was drawn
  under the LiDAR row too, where it named the wrong module above the right serial.
- Fixed: the baseband serial is base64 as the phone sends it. The card printed 7hb2yQ== where
  every other tool prints ee16f6c9, which is exactly the bytes that string carries. It is
  decoded now, on the parts page and the radios card.
- New: ECID is shown in both spellings, the decimal the phone answers with and the hex every
  other tool prints, so the two screens can be read against each other.
- New: the logic board serial is asked for in the lockdown cache before the parts row says the
  key did not answer, and the row names the source it came from.
- Not fixed, and said plainly: the iOS version can still print without its separator. The
  page prints what the phone answered; the value the phone returns is what has to settle it.
- Known and unchanged: the engine payload still contains ideviceinstaller.exe, the GPL tool the
  apps card says cannot ship. That decision is open and this build does not change it.
- Engine payload: openssl moves from 4.1.1-2 to 4.1.1-3, the revision the package mirror serves
  now. The payload lock is updated in the same commit, so what ships and what is pinned agree.

## 1.23.2 - December 19, 2026

The build that makes the program read the phone again, and says what it is doing while it does.

- Fixed: the engine download that never started. The function that builds the download address
  used a name the program never defined, so every attempt died before the first byte and the log
  showed a line of Python instead of a reason. It now downloads. This is the "engine is
  downloading, 0.0 MB" line that sat there for a day: it was never slow, it was dead.
- Fixed: the firmware page said the connected model could not be read while the device card beside
  it was reading the same phone. The page asked for the model under one of the two names the phone
  answers with; it now accepts either, and when it truly cannot read the model it names what it
  read and in which mode.
- Fixed: the device card's storage figures. One phone read as 51.6 GB on the card, 55.4 GB on the
  storage card next to it and as a raw byte count in the details panel. All three now print the
  same number, and the charge row carries its percent.
- Fixed: the log in Arabic. Every line was drawn as one piece of text, so a phone name or a path
  inside an Arabic sentence reordered the whole line and it read broken. Each Latin run is now
  isolated, the way the rest of the page already did it.
- Fixed: the NAND matrix drew an unknown cell as nothing, while its own legend promised a dash. An
  unknown cell now shows the dash, so a row of unknowns reads as unknown rather than as a column
  the page failed to fill. The header row also stays visible while the body scrolls, and a click on
  a row opens that code's own answer: what it is, and the model families it fits by name, grouped
  as reads and formats, reads only, not compatible, and unknown.
- Fixed: two strings that never reached the translation file, so they stayed English and Russian
  inside an Arabic page: the raw-key card's "Device verdicts" title, and the display card's notice
  that carries the meaning of the U, M and D markers.
- Fixed: a click that answered with silence. Cancelling the folder picker or declining the owner
  confirmation on the backup and copy buttons returned nothing at all, so the button looked dead.
  Each now says what happened in the log.
- Fixed: the parts page said the phone gives none of these numbers. What is closed on iOS 17.4 and
  newer is MobileGestalt, which is where the logic board's own serial lives; the battery, camera,
  panel and baseband serials come over lockdown and are read. The card now says which is which.
- Fixed: the diagnostics page carried the error guide's subtitle in its header, and its model list
  only loaded after a second press. Both corrected.
- Fixed: two internal names that were never defined, so the IORegistry dump button and opening a
  panic report answered with a line of Python. A test now fails the build if any module uses a
  name it never bound.
- New: ECID is on the identity card as a reading of its own, with a second question to the phone
  when the first answer does not carry it. EID and SEID are not readings this program can make, and
  the rows now say so in their own words - the eUICC and the Secure Element - instead of
  "unavailable in this mode".
- Not fixed, and said plainly: the iOS version can still print as 272 instead of 27.2. The value
  reaches the page without its separator and nothing here removes it; what the phone answers to a
  direct question will settle whether the phone or the read is responsible.
- Known and unchanged: the engine payload still contains ideviceinstaller.exe, the GPL tool the
  apps card says cannot ship. That decision is open and this build does not change it.

## 1.23.1 - December 19, 2026

The updater that could not download, the firmware page that only took a journal's answer, and the
NAND page that now carries his own sheet.

- Fixed: the update that installs itself. The download never started: the function it called was
  not in the program, so every press failed at once and the page showed nothing but a code. It now
  downloads with a bar that moves from the bytes that arrive, says in the technician's language
  what stopped it and the error behind it, keeps its buttons where they were, and continues a
  broken transfer from the byte it stopped at instead of pulling the eighteen megabytes again. A
  second press while a download runs is refused instead of starting a second one.
- New: the firmware page picks the build. Under the phone's model it lists the iOS builds that
  model can take, each with its version, its build and whether Apple still signs it, and downloads
  the one he chooses. When there is no phone or no engine, the reason appears next to the button
  instead of in the log card on another page.
- New: the NAND table answers from his own sheet: 309 parts, the codes that answer under more than
  one spelling, SDSBFBG16 at 128 GB, and one part recorded as known with its capacity not yet
  settled, which the page says in those words instead of showing a figure nobody confirmed.
- New: the NAND_Query compatibility matrix sits under the part lookup on the same page: 454 rows, a
  column per model family, R and F in each cell, with his search and four filters, a sticky header
  and the part column pinned, so he no longer opens a separate page to ask whether a chip fits.

## 1.23.0 - December 19, 2026

One build with everything the last few weeks produced: the check-parts screen and the per-part
records, the model and schematic pages, the Arduino board page, the Boot RAM disk, the combined
report, the capability matrix, the battery readings on iOS 27, the new palette, and a storage
figure that finally describes the same volume Windows and 3uTools describe. The engine is checked
for the tools this build spawns, and every sentence the log cards show is read in the language the
technician chose.

- New: a check-parts screen laid out the way a bench report reads, one row per part, each with its
  own status and the evidence behind it. A part that did not answer says which source was silent
  rather than showing a zero, and the screen says in plain words that a part answering is not the
  same as a part being healthy: that needs the factory value from the NAND, which no cable reads.
- New: a record card for each part group - battery, display and touch, cameras, audio, radios,
  sensors, SoC and storage - so a part's own numbers are read on their own card, and a card that
  cannot answer says what to do on the phone instead.
- New: a model pick-list read from the kit's supported-models table, and a board pane beside it
  where the technician loads his own schematic picture and places the part positions on it. The
  positions are kept on this computer only.
- New: the Arduino board page. Five chips are named with the board and model each needs, and the
  four that checkm8 cannot touch say so in one line before he picks them: checkm8 stops at A11, so
  an A12, A12X, A12Z or A13 board needs the usbliter8 route instead, and the page says which.
- New: Boot RAM disk, with a capability table per chip family, an IPSW reader and a state reader,
  so the page says what this boot can do before anything is tried.
- New: a combined report for one phone - a session folder and a document with four sections, each
  one saying whether it was read - and a file name that names the phone, its serial and the time,
  `iPhone-13_A1B2C3D4E5F6_2026-12-17_0815.pdf`. A section that came from another phone carries a
  red pill and cannot pass quietly.
- New: the approved capability matrix on the diagnostics page, row by row, each row saying whether
  it can be read in the current mode. A row the phone did not answer names the source that was
  silent or the key that was missing, and the rows a computer cannot produce give the device step
  instead: the pixel and touch tests, the Face ID test, the sensor values, the button checklist,
  the benchmark, the thermals and the screen capture.
- Fixed: battery cycles, capacity and health on iOS 27. The parser no longer assumes the flat keys
  it used to: every dictionary in the entry is searched, each number keeps the path it was found
  at, a capacity at or below 100 is kept as a percentage and never as milliampere-hours, and a
  gas-gauge capacity that disagrees with the design capacity is refused and named instead of shown.
  The card shows the key each number came from, so a figure that looks wrong can be checked.
- New: the poster palette, and light as the default theme. Both themes are the same blue and cyan
  family, and every page added in this release was coloured with the same rule rather than left in
  the old violet.
- Fixed: the storage figure disagreed with Windows and 3uTools. Free space is now the file
  system's own figure (`AmountDataAvailable`) and the capacity is `TotalDataCapacity`, so both
  numbers describe the same volume; the phone's own "available" estimate is read as its own field
  and shown beside it as the space it would reclaim. A full phone now reads as full instead of
  looking half empty.
- Fixed: the service watch and the log pane offered a log with no log reader behind it on a
  machine whose engine came from the 1.13.0 payload. That payload carried no
  `idevicesyslog.exe` and no `iboot_console.exe`, and it answers the same version check as the
  current one, so nothing ever replaced it: `--version` was the only question the app asked.
  Preparing the engine now downloads the payload again when a tool this build spawns is missing,
  and names the tool when it cannot.
- The payload's contents are named once, in `engine/payload.txt`. The engine build stages exactly
  that list and proves every executable in the zip runs with no MSYS2 on the path; the app asks a
  folder on disk whether those tools are there; a test fails when the code spawns a tool the list
  does not name.
- Fixed: the service watch card printed its explanation in Russian in every language, because the
  sentence was a literal in `servicewatch.py`. Thirty-nine strings the program handed the page
  without a lookup are catalogue keys now, with translations in all seven languages: the log
  pane's fourteen, the three panic-format notes, the console's port note, the command table's ten
  summaries, the "already running" box, the NAND and serial refusals, the engine's own repair
  messages, and the sensor table's iBoot note.
- New: a test fails the build when a Russian literal or an English sentence sits in a runtime
  module outside the catalogue, so the next one fails in CI instead of in a screenshot. The
  sentence checks walk every module in the app, not the six they used to name.

## 1.22.0 - December 18, 2026

The device details page carries the cellular rows the phone's own About screen shows, and says
plainly which of them this program cannot read over USB.

- ICCID, MEID, IMEI 2, the carrier bundle with its version and the SIM's MCC-MNC are read from
  the same single `ideviceinfo` answer the card already used: `IntegratedCircuitCardIdentity`,
  `MobileEquipmentIdentifier`, `InternationalMobileEquipmentIdentity2`,
  `CarrierBundleInfoArray` and `MobileSubscriberCountryCode`/`NetworkCode`. No extra process.
- EID and SEID are named as not readable over USB, with the reason: no lockdown domain carries
  EID, the only key that ever answered for it (MobileGestalt `MobileEquipmentInfoCSN`) has been
  closed since iOS 17.4, and SEID belongs to the Secure Element.
- The carrier lock row is the device's activation policy, which lives in CommCenter and has no
  lockdown key. A SIM the phone refuses (`SIMStatus` operator, network, service-provider,
  corporate or operator-subset locked) fills the row; `Ready` never claims "unlocked", because a
  reported iPhone SE printed Ready while its own About screen said SIM locked.
- Wi-Fi and Bluetooth addresses print in upper case, as the phone shows them, on the device page
  and the parts page alike.

## 1.21.1 - December 18, 2026

The NAND page works on an installed copy again, and the build now refuses to ship an exe
that is missing a file the program opens.

- The 1.21.0 exe was packed without `data/nand_lookup.json`: the NAND table was added to
  the repository but not to the list of files the build puts inside the exe, so every
  capacity read on an installed copy stopped at "[Errno 2] No such file or directory" on a
  temporary `_MEI...` folder. The NAND table, the panic reference with its corrections, and
  the iBoot panic reference now ship inside the exe.
- The list of files the program opens at runtime has one home now, `resources.py`. The
  packaged self-test walks it inside the exe, and a new test compares it with the build's
  own list in both directions, so a table added to the code and not to the build stops the
  build before PyInstaller starts. The four tables lost in 1.18.x went missing this way.
- When a data file is missing or unreadable anyway, the NAND page says so in the language
  the technician chose, with the path it looked in, instead of printing the exception.

## 1.21.0 - December 18, 2026

The diagnostics screen becomes the eight cards the approved matrix describes, and each one keeps
the same rule: a value only where the phone answered, with the node and key it came from.

Setup can now put the Apple drivers on a clean machine itself, and the engine moves to a
libplist that carries the parser hardening. The recovery method, the patch and the flags
are unchanged.

- Eight cards on the diagnostics page, one per matrix card, each with its own read button:
  battery, display and touch, cameras, audio, radios, sensors and buttons, storage, and SoC, RAM
  and performance. Each is printed in the matrix's row order with the mode letter it carries.
- A row that did not answer says which source was silent or which key was missing, and never
  shows a zero or a blank that reads like a reading.
- The rows a computer cannot produce say so and give the device step instead: the pixel and touch
  tests, the Face ID test, sensor values, the button checklist, the benchmark, thermals, and the
  screen capture that needs the developer service.
- Battery: twelve rows with the matrix's caveats - health labelled computed with both capacities
  beside it, temperature left raw because two sources disagree about the unit, and a
  trusted-battery flag of 0 reading "not verified" rather than "failed".
- Display and touch: the panel serial, the authentication result with the matrix's meaning for 1
  and 0 and where that sentence comes from, the driver and touch nodes as presence only, and the
  touch chip's keys offered as candidates.
- Cameras: serials by position from the camera nodes, the phone's own flags printed raw, and no
  original-or-replaced verdict anywhere.
- Audio: the amplifier node as presence only, and the on-device test named for every other row.
- Radios: Wi-Fi and Bluetooth addresses, the baseband section, the SIM state, the relay's Wi-Fi
  group as raw pairs, and cellular signal and GPS named as unmeasurable with the device step.
- Storage: total and free space with the four keys behind them, the NAND group as raw text
  because its structure is undocumented, and the NAND maker and wear rows stating why they are
  not here.
- SoC: chip and board identifiers and the iOS build, with RAM, load, benchmark and thermals saying
  what they cannot do and where the number would have to come from.
- The fault analyzer card reads a log as an iBoot panic, an iOS panic or neither, and shows what
  the panic reference says about the block's own code.
- The Arduino checkm8 page lists the COM ports, sends the sketch's five model strings, and shows
  the sketch's own steps as they arrive.
- The MID table build refuses a workbook whose headers moved, naming the sheet and the header it
  lacks instead of writing a short table under a fresh hash.
- A check-parts screen laid out the way the bench report reads: a status per part with a separate
  Note column, colour on the status cell alone so an outlier is what catches the eye, and the
  strings the phone returned in a monospace table underneath, so an odd serial can be read
  character by character. The Note carries what the older columns carried: the serial, the node or
  lockdown key it came from, our own first sighting with its date, and, for the factory value, the
  sentence saying where that value lives and that it is not obtainable from the phone. There is no
  MSG or Normal, because that needs a comparison against an archive we do not have - the report
  itself prints factory NA beside result Normal for two addresses, which is exactly how a blank
  comes to read as a match. Cellular is three rows: modem, SIM, and the sentence that a Wi-Fi-only
  model has neither. There is no RFFE register dump in this build, and the caption under the raw
  table says so instead of printing rows nobody read.

- The board pane beside the tables holds the technician's own schematic file. He loads a picture and
  clicks once on each part's position; the click is stored against that exact picture, by name and
  byte size, so the next run opens with the markers already in place. A picture that already
  carries a small JSON of positions is read as a fallback, and a JSON without a picture is refused
  rather than guessed at. Each marker is numbered to match its row and coloured by that row's
  status. No schematic art ships with the app - Apple's board drawings are not ours to distribute,
  and a drawing of our own would be wrong for every model we did not draw. A part with no position
  yet gets no marker and its row says so, because a marker at a guessed spot points a technician at
  the wrong component.

- A model pick-list on the diagnostics page, read from the kit's supported-models table. A tier one
  model is selectable and resolves to its board, its model numbers and its files; a tier two row is
  listed with the reason it cannot be chosen, that the pwn is where it stops and there is nothing to
  send after it; a model that is not in the table is absent, with no nearest-match fallback
  anywhere in the resolution path, because a wrong board sends the wrong images to a phone. The
  list is a file the app reads - `supported-models.json` in its data folder, or the published
  document until that file exists - and with neither present the card says the list is not
  installed and offers nothing rather than falling back to a list typed into the program.

- Under the status table the card says, in plain words, that the status is whether the part
  answered and not whether it is healthy: MSG and Normal need a factory value from the SysCfg block
  on the NAND, and that cannot be read over the cable. A real per-part verdict needs a NAND
  comparison, and there is none in this build.

- Setup offers an "Install Apple iPhone drivers" step, on by default. It installs Apple
  Mobile Device Support from Apple's own iTunes package without installing iTunes, and the
  Apple USB driver from the Microsoft Update Catalog, which is the part that makes a phone
  in recovery or DFU mode visible to the engine. It asks for administrator approval, writes
  every step to %ProgramData%\HDRecovery\logs, and puts back what it changed if it fails.
- The driver package is checked before it is used: its INF has to carry the DFU and recovery
  device IDs and the WinUSB binding, and the download has to match the pinned hash. The step
  ends as ready, as not installed with the reason, or as failed with the log path, and Setup
  finishes in all three cases.
- Declining the approval, having no internet, or running on 32-bit Windows skips the step and
  says which of those it was. The same script is installed under the program folder, so it
  can be run again later as administrator without reinstalling.
- The engine payload moves to libplist 2.8.1-1, which is what MSYS2 builds now: it carries
  the fixes for a heap overflow on string copy, a use-after-free and double frees in the XML
  error paths, and a node budget in the binary parser.

## 1.20.0 - December 16, 2026

Three things a technician asked for, and one rule applied to all of them: the program shows
what the phone said and never a value it invented.

- Self-update: a new installer is downloaded and checked, then it waits. Nothing installs
  until the technician presses install, and a file that failed its check never offers one.
- Panic Analyzer reads an iBoot panic as well as an iOS panic, and says plainly when a log
  is neither, instead of reading it as something it is not.
- Panic Analyzer shows what the panic reference says about the block's own code: every
  meaning with its layer, scope and source file, one per line, and no choice between them.
  A code with no record says so, and a case bound to one model is never printed as the
  meaning of the code.
- The boot terminal reads a live serial port: the COM ports on the machine, open at 115200,
  the stream as it arrives, and the same parser a saved file gets. Nothing is written to the
  port and the modem lines are left as they were found.
- Repeated signatures before a panic block are shown once with the count, and the saved file
  is the raw stream exactly as it arrived.
- The terminal lifts what the log said about itself (board, SoC, iBoot build tag, ECID,
  serial, battery voltage, power source, boot and panic counters) and names the fields the
  log did not print.
- A port that is missing, held by another program, closed mid-stream, or open with a silent
  phone says which of those it is, and every control on that row follows that state.
- The port row carries the eight rates, 115200 by default, and the field still takes a typed
  one. The saved capture records the rate it was taken at, and whether you chose it or the
  search found it.
- A rate search runs only when you press it. It opens the port once per rate and keeps the
  one whose text looks like a phone's own console: the markers iBoot prints, the printable
  ratio, and the garbage a wrong rate makes. If nothing reads, the port stays at 115200 and
  the page says no rate produced readable text. The page also says, before it starts, how
  long the pass takes and that a reopen can drop DTR and a phone wired to reset can restart.
  A pass can be stopped: it ends after the rate it is reading, and the port stays closed.
- A stack frame is labelled as a place in the code, not as a cause: an address names a
  function only with the symbol table for that exact build.

## 1.19.0 - December 16, 2026

Two pages for the bench: what the phone reports about its own parts, and a console into its
bootloader.

Device verdicts (diagnostics page)

- One row per item, in the order the reference tool lists them: storage, display, battery, usage
  logs, user, statistics, and the rest. A row says Normal only when the numbers behind that word
  were read; otherwise it names what the phone did not report.
- Battery carries the cycle count, the capacity it was designed for against the capacity it holds
  when full, and its temperature, read from the phone's own power and battery entries.
- Panel and camera serials are read from single IORegistry entries, which is the route that still
  answers on iOS 17.4 and later. A node that does not answer is reported as absent for that
  generation, with the names that were asked, and the row says whether the relay answered "no such
  entry" or did not answer at all.
- A Face ID card guides the power-button sequence and records what the technician saw. This program
  does not measure that result and does not claim one.
- A Watch services switch records the phone's own service lines while another program runs its
  test, so the Face ID channel can be proven on real hardware.

iBoot console over USB

- One line at a time, sent to iBoot over USB, with the phone's reply shown as it arrived.
- Sends through a companion tool built against the same libirecovery the engine uses, because the
  usual command sends the line and exits without reading the answer.
- Every state that stops a send is named before it happens: not connected, Normal mode, DFU, Debug
  USB (KIS), and an engine without the console tool. A reply that does not arrive says so, with the
  length of the window it waited.
- The four commands iBoot receives through a different request are named in the panel, and so is
  the one thing Windows cannot tell apart: a rejected command and a USB fault arrive as the same
  code, so only the reply text distinguishes them.

## 1.18.5 - December 16, 2026

Device verdicts, and the readings behind them.

- A diagnostics page row for each item the reference tool lists, in its order: storage, display,
  battery, usage logs, user, statistics, and the rest. A row says Normal only when the numbers
  behind that word were read, and names what the phone did not report otherwise.
- Battery carries the cycle count, the capacity it was designed for against the capacity it holds
  when full, and its temperature, from the phone's own entries over the diagnostics relay.
- Panel and camera serials come from single IORegistry entries, which is the route that still
  answers on iOS 17.4 and later. A node that does not answer is reported as absent for that
  generation, with the names that were asked, and the row says whether the relay answered "no
  such entry" or did not answer at all.
- A Face ID card that guides the power-button sequence and records what the technician saw. This
  program does not measure that result and does not claim one.
- A Watch services switch that records the phone's own service lines while another program runs
  its test, so the channel can be proven on real hardware.

## 1.18.4 - December 16, 2026

The model line beside a capacity no longer claims more than the record does.

- A row lists a model only where the record ties that model to that exact part and capacity. A
  64 GB APN therefore shows "same package generation BGA315; the capacity a given model
  shipped with varies" instead of a list of iPhone 14 models, none of which shipped with 64 GB.
- When a cited document is the family datasheet rather than the code's own, the page says so
  and names the document number.

## 1.18.3 - December 16, 2026

NAND Device Information, a page of its own: the part number printed on the flash chip in, the
capacity out, or the reason there is none.

- One search field, then result rows in the shape the reference dashboard uses: the code, an
  arrow, the capacity in bold, then one supporting line with vendor, package, family and the
  model range, and the confidence in plain words under it.
- A bare device code answers the bench question (K5A4 gives 256 GB), and the record's full
  markings carrying that code are listed under it, each with its own capacity and confidence.
- A 12-character marking is read by its device code, and it carries the package and model line
  of that generation with it. A short marking whose package the record does not confirm says
  so instead of leaving the line blank.
- Every family keeps its own table: 5A4 is 256 GB in Kioxia S5E and means nothing in S6E. The
  SanDisk suffix, SK hynix HN3, Samsung KLB and the THGB/THGJ families are read at their own
  positions.
- A code no rule covers, or one the record lists as unverified, comes back with no capacity and
  the reason. The capacity it would have had is shown as exactly that, not as an answer.
- What fits is stated as the same package generation and a supported capacity, never as
  guaranteed compatibility, and every answer lists its sources.
- The record behind it holds 52 sourced code rows. The letter rules were tested against real
  codes before they were adopted: Toshiba/Kioxia is read at the 8th character (5=4 GB through
  3=1024 GB), legacy SK hynix at the 5th (1=128 GB, so the sources' "G" is rejected), SanDisk
  from the capacity printed on the part, and Samsung at the 4th character. The community
  "7th letter" rule for Samsung is not used: its own examples are explained by the 4th.
- An Apple APN read off a boardview resolves through its vendor part number to the marking and
  the capacity, so a boardview answers without a photo of the chip.

## 1.18.2 - December 15, 2026

The boot page in every language, and the boot verdict's own claim.

- The boot page showed Russian in all seven languages: the phone's mode, the stage, the
  counts of lines held back, and the kind tags beside each line were the reader's own
  Russian passed straight to the screen. They are read through the catalogue now, and a
  test holds those five places there.
- The verdict above the line list said the record held no failures while the list under it
  labelled a failed write and a watchdog restart as failures. It now says what is true of
  the record: no failure stopped this boot. Those lines keep their label.
- The boot reader's account of its own corpus is now the measured one: 13 captures and
  3463 lines rather than 40 and 7153, with each bucket's count re-measured by a test.
- The panic reader's sample report is committed with its incident id and crash reporter
  key replaced, so its tests run on a clean clone instead of erroring on a file the
  repository's ignore rule kept out.

## 1.18.1 - December 15, 2026

Wording and screenshot corrections to 1.18.0.

- The four checks that are not written yet say that, instead of saying a diagnostics session
  is needed. A check that has not been implemented is a different thing from a check the
  session cannot reach.
- With nothing attached the identity rows say there is no phone connected, not that this mode
  cannot read them.
- Jailbreak, ID lock, manufacturing date and warranty say this program does not read them at
  all, so the sentence cannot be read as something plugging the phone in would fix.
- A storage-repair sentence computed from one log is cleared when the chosen log changes.
- A panic row that repeated the crash type is dropped.

## 1.18.0 - December 15, 2026

The device page becomes the Information page, the panic page reads a report for the customer,
and the storage-full repair is offered only when the log shows the failure it exists for.

Device page
- Identity rows for what the phone reports: iOS version, serial, IMEI, model identifier, model
  name, sales region, activation. A value this mode does not carry says so; jailbreak, ID lock,
  manufacturing date and warranty are not readable by this program at all and say that instead
  of borrowing a neighbour value.
- Battery and storage cards with rings: the charge and the free share of storage, the rows
  beside them, and a Details panel with every field that was read.
- A charge strip with the percentage and the charge state, and a plain statement that the
  charge rate is not readable in this build rather than a number that was not measured.
- Device checks: a run that reports each check as it finishes, a check that cannot run saying
  so with its reason, and a line stating that the list is a reference and not a verdict.
- A reading that succeeded once stays on screen when a later refresh fails, marked stale with
  the reason, instead of being wiped to dashes.
- A button that saves the IORegistry as an analysis aid: read only, nothing changes on the phone.

Panic page
- A verdict line above the fields, taken from the panic signature the log states, with the
  matched text quoted beside it, and a second line carrying what the sources say to do. Where
  the sources' action depends on a service the log does not name, the page says there is no
  action yet instead of printing a conditional line as a fix.
- Codes in the report are looked up model first. A code whose meaning depends on the model
  comes back as not covered for that model with the candidates named in the sources' own
  words; a code the sources disagree about comes back with both sides.
- A paste box for reports that arrive as messages: the text is read by the same reader and
  shown in the same panel as a file.
- A report for the customer: the reading, what to do about it, then the log as an appendix,
  saved as plain text with no paths and no internal ids.

Restore
- A storage-full repair is offered only when the selected log shows the preallocation failure
  against the cryptex image and a verified plan is in place. The error number alone is not a
  diagnosis, the confirmation is permission on top of a passed check, and the card names the
  data risk before anything is written.

## 1.17.1 - December 15, 2026

Fixes to the panic page after the first real reports were read with it.

- Long values in the report panel wrap instead of running off the right edge. The cause line
  of a watchdog report is the case that showed it.
- A row called Code printed the caller address a second time. The address now keeps its own
  row, and no error code is claimed: these reports do not carry one.
- Above the fields, a verdict in plain words, taken from the panic signature the log itself
  states, with the matched part of the log quoted beside it. A watchdog report reads as the
  system stopping responding and the phone shutting itself down, with the log naming no
  service, software first, and no part ruled out. A report that fits no known pattern says
  there is no known match rather than borrowing a sentence. No reading names a part or
  suggests replacing one.

## 1.17.0 - December 15, 2026

The panic page now lists the reports and opens one, instead of sending a technician to a
file.

- A list of every report already copied from the phone, each row with the date and time as
  the report prints it, the crash type the log states, and how many times an identical
  panic appeared. Two reports count as the same only when the log's own type and reason
  match, so nothing is merged that the reports do not say is the same.
- "Refresh from the phone" reads the phone's report folder when it is pressed and rebuilds
  the list; while it runs the list says it is reading. Nothing is deleted from the phone.
- Opening a row shows the crash time, the type, the reason, the code, and the panic text
  exactly as written, with buttons to copy or save it.
- The reason is the log's own words: a panic() line carries its message, a Debugger message
  is the reason when it is more than the bare word "panic", and otherwise the first line
  that is not one of the header's labelled fields is taken verbatim. No phrase of ours is
  used, and no diagnosis of a part is offered. A field the report does not carry is named
  as absent instead of being blanked or guessed.
- A report opened from disk still works through the same reader and shows the same fields.

## 1.16.1 - December 14, 2026

The device card now reads the phone in Recovery and DFU, and a defect in the previous
build's chip row is fixed.

- In Recovery and DFU the card shows what the phone itself prints through libirecovery:
  mode, model, product type, chip from CPID, board class and BDID, ECID, bootloader tag,
  and the chip parameters the phone reports. Rows that need a booted phone, such as iOS
  version, build, storage, battery, cycles and UDID, stay on the card and say they are not
  available in this mode instead of disappearing.
- Values the card derives say so on the row: the chip is marked as coming from CPID, and
  the model name is the phone's own name first, with the name table only as a fallback and
  marked when it was used. Nothing is filled in for a field the phone did not print.
- Fixed a defect that was in 1.16.0: the chip row on the normal card printed
  "[object Object]" instead of the chip name, because the chip lookup had started returning
  the name with its source and the card assigned the whole answer to the row. It now shows
  the name, and a test pins the row to a string.
- A read that fails says why on the card, in the tool's own words, rather than showing an
  empty card.

## 1.16.0 - December 14, 2026

A page that shows the part serial numbers the phone itself reports, on the iOS versions
that still report them, and says plainly where it stops.

- New Parts page: one row per part the phone names, with the serial exactly as the phone
  reported it. It never says a part is original or replaced: that verdict needs the
  manufacturer's factory archive, which this program does not have and cannot build from
  the phone, so the words do not appear anywhere in the page or the notes.
- iOS 17.4 and later return nothing for this request: the phone answers
  MobileGestaltDeprecated, and the page says that in those words instead of showing an
  empty table. The request itself is one diagnostics_relay query, and nothing is written
  to the phone.
- A part the phone does not name is stated in one sentence under the table, and a phone
  that answers nothing at all gets one line saying so, rather than a row of empty cells
  for every part.
- The first visit to a phone is remembered locally, keyed to its UDID, so a later visit
  can say a serial is not the one seen before and print the old serial with the date it
  was read. Nothing about a part leaves the computer.
- The identity card on the overview points at Settings, General, About, Parts and Service
  History, where iOS shows its own verdict, and says that this program does not read that
  screen.

## 1.15.0 - December 14, 2026

The update badge now has to earn itself: a release can only advertise to a
technician when its checksums are signed by a key this build ships.

- Before the app says a newer version exists, it fetches that release's
  SHA256SUMS.txt and SHA256SUMS.txt.minisig and verifies them against the embedded
  primary and standby keys, the same check the installer hash comparison uses. An
  unsigned release, a wrongly signed one, or tampered checksums produce no badge
  and no message at launch.
- The badge names the version it found. The release address is in its tooltip and
  on the Updates page, which keeps the button that opens the release page.
- The Updates page says which key signed the release it is offering, so a release
  signed by the standby key during a rotation is visible as such.
- A newer release that fails the signature check is named as such on the Updates
  page rather than being reported as "up to date", which is what the app would have
  said before.
- The app still never downloads and never installs anything. The check is one
  listing, and when a release is actually newer, two small files.

## 1.14.0 - December 14, 2026

The phone's own system log, read over USB while it is running, and a serial panel
that says why it is silent instead of going quiet.

- New: the system log pane reads the phone's log through idevicesyslog and
  os_trace_relay. It needs a booted, unlocked phone that trusts this computer, and
  it needs no exploit and no extra cable. The pane always shows how many lines have
  arrived and how long ago the last one was, so a phone that is connected and quiet
  reads as connected and quiet rather than as a blank window.
- The log pane names its own failures: a locked phone, a phone asking whether to
  trust this computer, no phone on USB, a phone older than iOS 9, a refused log
  service, and log data this build could not decode are six different sentences.
- New: the serial panel names the USB-UART bridge behind each COM port (FTDI,
  Silicon Labs, WCH, Prolific) and refuses to call anything a bridge that is not
  one, so a virtual port cannot pass as a cable.
- The serial panel says what each silence means: no COM port at all, a port that is
  not a bridge, a bridge with nothing received, and the hexadecimal output that
  iBoot has produced since iOS 9 by design. A phone does not print to a COM port
  without a DCSD-class cable, and the panel says so instead of waiting.
- Fixed in the shipped engine: idevicerestore's baseband signing loop kept the
  signed file indices in a fixed array of sixteen with no bound check, and read a
  dictionary key five bytes from the end before checking its length. Neither is
  reachable with today's element table, and both are closed now: the loop stops with
  a readable error instead of running past the array, and a short key is skipped.
- The engine payload now carries idevicesyslog.exe.

## 1.13.0 - December 14, 2026

Signed releases, an engine archive that two builds reproduce byte for byte, and
an iBoot console that only offers what an ordinary recovery device accepts.

- Every release publishes SHA256SUMS.txt.minisig and hd-recovery.pub. The app
  verifies that signature before it trusts any hash from the checksums, both
  when it checks an installer and when it downloads the engine.
- The app carries a primary and a standby release key. A release signed by the
  standby must carry a new key set signed by that standby, and the app replaces
  the whole set; a release signed by the primary changes nothing, so an old
  release replayed later cannot hand out new keys. The standby private key is
  deliberately not in CI, so rotating needs the owner's approval.
- The engine archive is reproducible: two builds of one commit produce the same
  bytes. SOURCE_DATE_EPOCH pins the build clock and the engine version listing no
  longer prints file times.
- The iBoot console offers setenv, getenv, saveenv and reboot, the four commands
  libirecovery itself sends in recovery, and only in Recovery mode. Commands that
  need a pwned device are gone from the panel.
- Fixed: the installer check could never have succeeded. release_sums() raised
  NameError on every call, so "verify installer" always ended in the checksums
  error whatever file was chosen.

## 1.12.9 - December 14, 2026

- The engine payload streams to a temporary file and is hashed as it arrives, instead of
  being held whole in memory: a 512 MB download no longer costs a gigabyte of memory.
- Firmware downloads and every redirect they follow pass one gate, checked against the
  Apple CDN, and that gate has tests now: only https Apple hosts, no credentials in the
  URL, no redirect leaving the CDN.
- The engine archive is unpacked only into its own folder, checked by path rather than by
  matching the start of a string, with a test for the sibling folder that a prefix check
  let through.
- The build workflow may write to the repository only in the job that publishes, and every
  action it uses is pinned by commit SHA with the tag in a comment.
- The window's security policy no longer allows eval, and the integration test fails if it
  returns and loads the page once on a context that does not bypass the policy.
- The User-Agent carries the real version everywhere, the official repository is written
  down once in core.py, and the ipsw.me catalogue is one helper instead of two copies.

## 1.12.8 - December 14, 2026

- The five states are drawn as the phone actually shows them: a home screen with wallpaper,
  status bar, app icons and a dock for Normal mode; the iTunes note and a Lightning cable
  for Recovery; a black screen for DFU. The state is named once, in English, under the
  drawing, in the order Waiting Phone, Connecting, Recovery Mode, DFU Mode, Normal Mode.
- "No device" is now "Waiting Phone", which is the wording he chose.
- The pill beside the drawing is a connection indicator: a USB mark and USB, or a port mark
  and the port name when the phone is on the box's serial line. It never repeats the mode.
- The card says why its rows are dashes, and tells a phone in another mode, where its
  details are not read at all, from a normal-mode read that has not landed.
- The program and the installer are published under Hamedo dev.

## 1.12.7 - December 14, 2026

- Replaces 1.12.6, which is withdrawn: that build was packaged without four of the tables
  the program reads, so the device card could never fill and the device names and iBoot
  codes had nothing to look in. The four tables ship here, and the self-test now names every
  table by the module that opens it instead of a hand-written list.
- A locked screen and a refused pairing are told apart from the code the tool prints, read
  from libimobiledevice's lockdown.h rather than guessed, and each says what to do on the
  phone. Any other failure keeps the tool's own words and the code.
- A failed engine download ends as a failure instead of reporting that the operation
  completed, and it is tried three times.

## 1.12.6 - withdrawn

- Published, then withdrawn the same morning: the packaged exe was missing device_names.json,
  device_ids.json, chip_names.json and iboot_codes.json. Nothing was left downloadable under
  this number.

## 1.12.5 - December 14, 2026

- An iBoot console over USB: one command at a time to a phone in Recovery or DFU, with the
  phone's own answer under it, including a rejection. The panel says plainly when there is
  nothing to send to, and that this is the USB console and not the box's UART or syscfg path.
- The device card draws the phone in five states, and names the state under the drawing in
  English in every build.
- libirecovery needs no new notice entry: the payload already carried irecovery.exe and
  libirecovery-1.0.dll built from source at d767ca5, which is what the console starts.

## 1.12.4 - December 14, 2026

- A phone in Normal mode is read, not just named: model, identifier, chip, iOS version and
  build, serial, storage, battery and UDID, from the phone through the engine that ships.
- The name comes from a table with a source you can check: ipsw.me's device list, read on
  14 December 2026 and cross-checked against Apple's own identify page. A model the table
  does not carry shows its identifier and chip with no name at all, never a guessed one.
- An untrusted phone gets its own sentence, every row stays on the card with a dash, and the
  card says when some fields were not reported. The battery cycle count is a dash because
  the engine does not report it.

## 1.12.3 - December 14, 2026

- Preparing the engine shows bytes of the total, a percentage only when the server states a
  size, and the phase it is in: downloading, checking the checksum, unpacking. The line stays
  on the page after it finishes.
- A failed download is drawn in red, names the phase it stopped in, and gives advice that
  matches that phase.
- A folder that holds engine files but does not verify is downloaded over, not compiled.

## 1.12.2 - December 14, 2026

- Preparing the engine twice no longer tries to compile anything: a ready engine is never
  rebuilt, and the source build is only offered when the engine itself is unusable.
- A configured engine folder that no longer holds an engine gives way to the engine the app
  downloaded, which it adopts and says so in one line.

## 1.12.1 - December 14, 2026

- The recovery engine is no longer built on the technician's machine: HDRecovery-engine.zip
  ships with the release, the app downloads it, checks it against SHA256SUMS.txt and unpacks
  it into its own folder. MSYS2, a compiler and an hour of waiting are no longer part of
  preparing a phone.
- The download happens once; after it the app works without a connection.
- Preparing the engine says what it is about to do, and the source build stays as a separate,
  separately asked fallback.

## 1.12.0 - December 13, 2026

- The fuse check comes before Apple: a development-fused chip stops the run before the
  signing request and the card names the state it read.
- The panic card names the mode the phone is actually in, reading it when the card opens,
  and a pwned phone is shown as a qualifier on DFU rather than a fourth mode.


## 1.11.14 - December 13, 2026

- Eight sentences the program handed back to the window were literals, five Russian and
  three English, so an Arabic interface printed a Russian refusal. All eight go through
  the translator now, and a test keeps the class closed: every string returned as an
  error or a note has to be a catalogue key.
- The Errors page answers a query that matches nothing with the query itself, instead of
  asking the technician to enter a code he has just entered.
- A panic-full's socId is read out of the report and shown as what the report states, so
  the page no longer asks a question the file already answered.
- An SMC panic prints its board inside the panic string. The board is read from there and
  the page names the model Apple's own file puts with it, and says nothing when Apple has
  never named that board.
- iBoot panic codes are decimal. A 0x value is a number out of a panic-full report, and
  the field says so and refuses it instead of reading 0xBE as 190.
- The chip and board table is Apple's own BuildManifest, read from each model's signed
  IPSW: 46 models, iPhone8,1 to iPhone19,2. iPhone16,3 and iPhone16,4 are absent because
  the catalog gave no usable answer for them, not filled in.
- A reading Apple's own file contradicts is replaced by Apple's, not stood beside it. A
  CPID Apple has never read keeps both sheets, because there nothing has been proven.
- The data folder is moved to its new name once, at startup, so an install made before
  the rename keeps its history. Nothing is deleted, and a failed move leaves the old
  folder exactly where it was.
- The program is proprietary now, with its own licence: Copyright (c) 2026 Hamedo Dev.
  All rights reserved. The technician may install it and use it for the repair work he
  does; it may not be sold, copied on, or handed to anyone else.


## 1.11.13 - December 13, 2026

- The model field of the panic analyser takes a chip (A15), a T number (T8110), a CPID
  (0x8110) or a family (iPhone 13). A ProductType says plainly that the sheets carry no
  ProductType numbers and offers those four forms instead of a guessed chip.
- The model table is built from both workbooks and stays split by sheet, because they
  disagree on CPID from A14 up. A contested CPID shows both readings with the sheet each
  came from, and neither is chosen.
- With the model field empty, a capture's own CPID is used and the page says which model
  it took, so the technician can correct it.
- Arabic: the evidence line for a source with no verification status reads بلا حالة موثّقة.


## 1.11.12 - December 13, 2026

- The panic analyser answers iBoot panic codes from the two workbooks: type a code
  and a model, and every reading is shown with its source and its evidence status.
  None of them is chosen for the technician.
- The model is part of the key, not a filter applied afterwards. A reading written
  for A16 / A17 Pro / A18-A19 is not given as an answer for an A15: it keeps its
  meaning and its scope, is marked not for this model, and loses its circuit and
  its repair step, because an action written for another chip is a wrong answer.
- With no model given, the readings are grouped by the scope each one carries and
  none is presented as general.
- Nine codes the two files disagree on are marked as conflicts, and the real device
  cases are shown beside the table rows instead of being folded into them.
- The 76 UART panic phrases and the A11-A19 boot-stage file:line map are carried as
  their own tables, not as device cases.
- Arabic: every field on its own row with its label holding the start of the row,
  English source notes isolated in their own left-to-right block, and the first log
  line and the status bar note are translated instead of staying English.


## 1.11.9 - December 13, 2026

## 1.11.11

- The boot terminal can now read a UART cable directly: pick the COM port, 115200
  8-N-1 by default, connect, and the same panic card and sensor table fill in as
  the lines arrive. The file source stays, and neither one is required.
- Nothing is sent to the phone. The port is opened for reading and there is no
  write in the code at all.
- DTR and RTS are left exactly as they were found, and the panel says what it
  found. When the port already carries 115200 8-N-1, no settings are written to
  the port at all: connecting is just an open.
- A port held by another program, a port that is not there, and a port that closes
  under the reader each read as one plain line naming the port.
- The release notes carry an Arabic warning: if the phone reacts when Connect is
  pressed, that is the thing to report.


## 1.11.10

- The boot terminal names the cause of an iBoot panic: the driver the trace ends in
  and the frame printed with the panic, with the full block beside them.
- A capture that never printed the failure counters no longer shows zeros; it says
  the capture carries none.
- A sensor listing becomes a per-sensor table with a state each, and every sensor
  the phone reports as not installed is a finding of its own.
- A watchdog restart is a watchdog reset, not a panic.
- Shown, held back and folded lines now add up to the whole capture.
- The Restore page carries the same terminal in a side panel that remembers whether
  it is open.
- The Panic Analyzer finishes the job when it copies the logs off a phone: it reads
  the newest report straight away and offers the one before.
- A panic log the tables cannot answer says so in plain words instead of showing an
  empty card, and the internal JSON under the card is gone.

A boot terminal that reads the phone's own console while it boots or restores.

### Boot terminal
- A read-only page beside Commands follows the file the adapter writes during a boot or a restore and classifies every line. The header gives the first failure with its code, how many failures there were, and how many lines were held back as noise out of how many. On a real restore capture that reads 900 shown of 1845, with 0x0634 fdr_recover named as the first failure.
- It reads a file. It does not open the serial port and does not drive the recovery tool, so nothing on this page can change the phone.
- The classification comes from 13 real captures in the repository, with their sources recorded beside them, and 36 tests built on them.

## 1.11.8 - December 13, 2026
A phone the reference has never seen no longer gets another model's part.

- If the phone's model is not in the workbook, the panic page now says so and shows only what the code itself carries. Before this, an unknown model inherited the rows of a series it did not belong to, with a confidence label, which is the one answer worse than no answer.
- An unmapped bit keeps the workbook's own guidance for it.

## 1.11.7 - December 13, 2026
The English guidance in an unmapped panic card reads in order in Arabic.

- 1.11.6 added the workbook's own action and traces to the card for an unmapped bit, but they sat in a right-to-left line, so the sentence came out in two swapped halves. They keep their own direction now.

## 1.11.6 - December 13, 2026
An unmapped panic bit keeps the guidance the workbook gives it, and the history block aligns with the page.

### Panic sensors
- The upper Duo bits (0x1000000 to 0x80000000) are in the workbook without a named component. The tool used to answer only that the bit was not mapped; it now shows what that row says, so a technician is told to check the hinge and secondary display flex on a Duo instead of stopping at an unknown bit.

### Alignment
- The maintenance history sits with the page direction, right in Arabic like the rest of the text, instead of hugging the left edge.

## 1.11.5 - December 13, 2026
Sizes match the phone, the pages read as sentences, and Arabic keeps its numbers in order.

### Sizes
- App and backup sizes are measured the way the iPhone's own Settings measures them, so Photos reads 12.9 GB here where it reads 12.9 GB there, not 12.0.

### Risk marks
- Overview carries the same mark as Recovery: the button on that page starts the restore from there, it does not send you to another page to do it.

### Pages that answer in words
- The maintenance history lists each session as a line with its date, the verdict in your language and the folder underneath, instead of printing the raw data. The updates page shows the release check and the installer verdict as lines. The JSON is still what the export button writes.

### Arabic
- A found log row keeps its date day before time and its path whole, with the leading slash where it belongs.
- The history verdict and the installer signature state are translated instead of appearing as raw English.
- The console lists its commands in English in every language, as its verbs already are, and the page says so.

## 1.11.4 - December 13, 2026
The log card keeps its lines left to right in Arabic.

- A Latin log line no longer has its closing period moved to the front in a right-to-left page. The card was inheriting the page direction; it now pins its own, the way the dashboard log already did.

## 1.11.3 - December 13, 2026
A read-only Apps page: what is on the phone, and how much space each app uses.

### Apps page
- Every installed app is listed with the space it takes, biggest first, user apps and system apps together and the system ones marked. The phone answers through its installation_proxy service, the same one iTunes uses for app management, and the numbers are the StaticDiskUsage and DynamicDiskUsage it reports. A figure the phone does not report is shown as zero, never guessed.
- Nothing on this page installs, upgrades, removes or changes anything, so it carries no risk mark in the sidebar. The page says so in its own words and the exported result carries the same statement.
- The tool that reads the list is new in the engine. An engine built before this version answers with the existing "no tool, prepare the engine" message, and Prepare/check on an engine that is already ready now builds the missing optional tool instead of stopping at "engine ready". The restore engine itself is not touched, and a failed optional build leaves it working: the build script reports the failure and finishes.
- The page is translated in all seven languages, and its styles use the palette variables only, so light and dark are covered by construction rather than by a second rule.

### Sidebar
- A label never breaks inside a word now. Making the sidebar scroll in 1.11.2 let the scrollbar narrow the items enough that Russian "Восстановление" split across two lines. The sidebar keeps a width that holds its longest word in every one of the seven languages, the scrollbar's space is reserved so items do not change width between states, and the page gives up the space instead of the words.
- The theme is applied from storage in the page head, before the first paint, so a light-mode launch no longer shows the top bar in dark for a moment.

## 1.11.2 - December 13, 2026
Two fixes a user could see. Nothing else changed.

- Light theme was broken on the Backups page and in every other component that had been styled for the dark palette alone: the nine backup type chips kept a dark background while their text turned dark too, and the backup password field was a dark bar on a white card. Each of those components now has both palettes, and a contrast sweep of every page in both themes reports no text pair under AA.
- The sidebar did not fit the default 1400x900 window: its items measured more than the 768px panel, so from Firmware Center down, and the version and engine block, could not be reached. The window is the frame now and the sidebar scrolls inside it, with every item and the version block reachable at 1400x900 and at 1024 height.

## 1.11.1 - December 13, 2026
One fix. The language list opened with the Arabic row's code on the opposite edge from the other six.

- Each row used to carry its own direction, so the row for Arabic read AR on the left while RU, EN, ZH, ES, PT and VI sat on the right. The row is a grid now: every name sits on the list's start edge and every code on its end edge, in both directions. Nothing else changed.
- The published checksum file is written with LF line endings, so sha256sum -c runs clean outside Windows. 1.11.0 shipped it with CRLF.

## 1.11.0 - December 13, 2026
The language switcher is one button, the update check is the user's to switch off, and the published checksum file lists everything it publishes.

### One language button
- The top bar used to carry seven segments, one per language. It now carries the current language and a chevron; the list opens with all seven, each written in its own script and its own direction.
- The list is keyboard operable: Tab reaches the button, Enter or Space opens it on the current language, the arrow keys move, Home and End jump, Enter selects, Escape closes and returns focus to the button, and Tab leaves it closed rather than trapping focus.
- It is positioned with logical insets, so in Arabic it hangs off the button's own edge with nothing clipped, and the bar does not shift when the interface changes direction.
- The choice is stored the same way the language always was, in preferences.json, and the button reads the right code after a restart in every one of the seven languages.

### The update check is the user's to switch off
- A setting turns the check off for shops that work offline on purpose. It survives a language change: preferences.json is merged now instead of being overwritten with the language alone.
- The badge never appears while a phone is connected or a job is running. The check itself stays quiet and cheap; it is the notice that waits until the bench is free.
- A downloaded installer can be compared with the checksums published for its release. The app still never downloads an installer and never runs one: the comparison reads the file the technician already saved.

### Fixed
- SHA256SUMS.txt listed only the installer. It now lists both published artifacts and is generated from the files the release actually ships, so it cannot drift back to a subset, and the build fails if an artifact is missing from it.
- The language list printed the language name in the code column for Chinese and Arabic, so the row read the name twice. Both now show ZH and AR, and a test fails the build if any language's code field is not a code.

## 1.10.0 — December 12, 2026
The interface says what each page does to the phone, reads properly in daylight, and stops moving when nothing is happening.

### Risk classes in the sidebar
- Every page carries one of three classes, taken from a table that says what that page does to the device rather than where it sits in the menu: it only reads, it changes the device and the technician can undo it, or it wipes.
- A page that only reads carries no mark at all. A page that changes the phone gets an amber triangle, and Recovery, the page that erases, gets a red square. The shape carries the class as well as the colour, so the marks survive a colour-blind technician and a printed screenshot, and the footer key names all three with the same shapes.
- Settings, Firmware, Firmware Center, Updates and Smart Diagnostics are read-only: they select, download, verify or check, and write nothing to the phone. Device Toolbox and Commands change the phone, because the toolbox enters and leaves Recovery and restarts it, and the console can start a restore through the same gate.
- The restore and standard-update buttons take the destructive treatment, and the agreement dialog turns red when it is asking about a restore. The gate itself is unchanged: the same consent, the same version check, the same disabled state until the plan is ready.

### Light theme
- A second palette for workshop daylight, designed rather than inverted: white paper, the same violet accent, the same hierarchy, and status colours darkened so they read on white.
- Every text pair clears WCAG AA in both themes, measured rather than judged. The lowest is red on a card at 5.7:1 in dark and 7.0:1 in light.
- The change and wipe marks are graphics that carry meaning, so they are measured too and darkened for the light theme, where the dark-theme amber would have been 1.9:1 on white.
- A toggle in the top bar switches theme and remembers the choice.

### Motion that comes from the device
- The phone avatar used to float and its ring used to glow on a 4.5 second loop whether or not anything was connected. That is gone.
- The avatar now reads the same state object the rest of the dashboard reads. Idle is still. A connected phone pulses slowly. A restore sweeps the ring from the real progress value and prints that percentage under the phone. A passed check settles once and turns the ring green. An error turns the edge red and stops. An unknown state stays still rather than inventing a movement.
- The ring says one thing per state: absent when nothing is happening, dim when a phone is merely attached, a progress sweep while a restore runs, green after a check passes, absent on an error.
- A panel enters over 180ms when a device connects, and new log lines fade in. Neither delays a click.
- Reduce motion is honoured from the system preference on first run and can be turned off with a button that remembers the choice.
- The entrance timing during a real restore has not yet been measured on hardware, so no figure is quoted here.

### Interface
- A test now fails the build when a non-ASCII string reaches the interface without going through the catalogue. It found a Russian button label and a Russian log line that had been typed straight into the source.

## 1.9.0 — December 12, 2026
Seven interface languages, and the panic result reads in the one the technician chose while the workbook's English stays beside it.

### Seven interface languages
- Spanish (neutral Latin American), Portuguese (Brazilian) and Vietnamese join English, Arabic, Russian and Chinese. Arabic stays the only right-to-left language.
- The language control is one segmented group instead of seven loose buttons: it holds seven chips in a single row at 296px, and no chip wraps at 1024px wide.
- Every one of the 1111 interface strings is present in all seven languages. `test_localization.py` now takes its language list from the catalogue, so a language that is declared but not filled fails the build, and a Spanish or Vietnamese panel can never fall back to Russian or Chinese.

### The panic result in the interface language
- The component, the action, the traces and the series note are shown in the interface language, with the workbook's English on a muted line directly under each one, readable at a glance and never behind a hover.
- The English is never replaced: the payload keeps the workbook wording in `component`, `action`, `traces` and `notes` and carries the localized value beside it in `component_l10n` and friends, so the export carries both fields and a technician can still search the term he knows from the schematic.
- Identifiers are never translated and never duplicated: part numbers, refdes, trace names, hex codes and their decimal values stay exactly as the workbook wrote them.
- The 233 translatable rows of the review table are filled in all seven languages; the 13 identifier rows are marked as identifiers.
- A new check fails the build when a translation drops an identifier the English carries, when a row is missing a language, or when an identifier row is translated at all.

# Changelog

## 1.8.0 — December 12, 2026
The panic panel stops calling a reworded row a contradiction, and the Russian interface stops speaking English.

### Panic sensor panel
- A part the workbook writes two ways is no longer reported as two readings. "Charging circuit / PMIC path" and "Charging Circuit / PMIC" are the same part, as are "Gas gauge" and "Gas Gauge / Battery Data", "Battery data" and "Battery Data (+ Extra Line)", and "Wireless charging flex (back glass)" and "Wireless Charging Flex" on a 17 Series. Those codes now answer instead of telling the technician his own workbook disagrees with itself.
- The comparison ignores case and a trailing qualifier; a reading that names a different part still counts as different, so 0x200000 still shows Face ID / TrueDepth against Wireless Charging, and a code with no model in the log still refuses to answer.
- Where two rows agree, the one with the workbook's stronger label is shown, and the longer wording when the labels tie.
- The code and its decimal render as one left-to-right phrase, so the header keeps "0x600000 · 6291456" in Arabic instead of flipping the pair.

### Russian interface
- WORKSPACE, Smart Diagnostics, Panic Analyzer, Device Toolbox, Firmware Center, the LOCAL / UPDATE badge, the update-only line, the masthead and the engine credit carry Russian values now, and the panic panel is called Анализ паники in the sidebar and the heading.
- The sidebar is wide enough for the longest Russian label and never splits a word mid-letter: Восстановление stays on one line.
- The result text stays English as written in every interface language. Only the chrome is translated.

### Packaging
- No new files.

## 1.7.1 — December 12, 2026
Three things a technician would have seen in the first second, fixed.

### Version in the window
- The footer and the About line printed a version number copied into the page, which could lag behind the build. They now read the version the packaged application reports, so the window and the release page cannot disagree. A test fails the build if a version number appears in ui.html again.

### Language of generated sentences
- The panic hints and the closing note are generated by the app, not taken from the workbook, and they kept whatever language they were produced in. They are stored as catalogue keys now and translated when the panel is drawn, so a language switch reaches them. A test scans the whole panic view in each of the four languages and fails on text in another script.

### Arabic layout
- Every workbook string in the sensor panel now renders as one isolated left-to-right phrase: the component, the action, the traces, the model series and the code with its decimal. A model name is no longer split into pieces and reversed, and an English sentence keeps its full stop and its brackets.
- The bidi test now also fails on a run of two Latin words sitting unisolated inside right-to-left text, which is what the digit scan could not see.
- The panic panel has one Arabic name in the heading and the sidebar: محلّل الأعطال.

### Packaging
- No new files. test_panicsensors and the panic table were already in 1.7.0.

## 1.7.0 — December 12, 2026
The panic analyzer reads the sensor table, and says nothing where the workbook contradicts itself.

### Panic Analyzer
- Sensor codes from a panic log are mapped to a component for the model series: 0x600000 on a 17 Series is the tail flex cable, on an 18 / Duo it is the charging flex and barometer with the U4400 traces named.
- The iPhone 18 and Duo rows are in, including the upper bits 25 to 32 that the workbook marks as not mapped: those show as not mapped and name no component.
- Every row keeps the workbook's own label: High, Medium, Reference, or Unclassified where the workbook has no label. Nothing is inferred.
- The layer is decided before anything is mapped. A sensor-array bitmask (hex or the large decimal), an iBoot panic number and a named sensor such as mic1 are three different tables. An iBoot number is never read as a sensor code, and a log carrying both answers each layer separately.
- Where the workbook gives a code two readings, the panel says so and shows neither as the answer, naming the series it belongs to. The same holds where a code is model-dependent: the row is shown as a caution, not as a component.
- thermalmonitord is contested between the panic workbook (a flex or sensor path) and the RFFE workbook (the PA and envelope tracker path). Both readings are shown; neither is chosen.
- The 18 / Duo mapping sheet has no confidence column, so those rows carry the explicit Unclassified label rather than a blank slot.

### Packaging
- test_panicsensors joins the build's test list, and panic_sensors.json is bundled with the other data files.

## 1.6.0 — December 12, 2026
The backup reader covers the data a technician actually asks for, and shows what it would give before it writes anything.

### Backup reader (Backups tab)
- Nine data types now: photos and videos, WhatsApp, SMS and iMessage, call history, Safari history, notes, calendar, and the accounts and contacts from 1.5.0. One checkbox per type, in that order on screen.
- The schemas follow iLEAPP's current modules rather than the older script: ChatStorage.sqlite (ZWAMESSAGE, ZWACHATSESSION, ZWAMEDIAITEM with ZMEDIALOCALPATH), sms.db (message, handle, chat), CallHistory.storedata (ZCALLRECORD), History.db (history_items, history_visits), NoteStore.sqlite (ZICCLOUDSYNCINGOBJECT plus the zlib-compressed body in ZICNOTEDATA), Calendar.sqlitedb (CalendarItem), and the image and video files under CameraRollDomain.
- The estimate comes before anything is written: items and size for each type and in total, with the missing files named. Nothing is created until the export button is pressed.
- The export writes one folder per type inside one job folder in the reports folder, a JSON file per type, and reports every type as exported, skipped with the reason, or failed with the reason.
- Progress runs while it works, and a long media export reports the file it is on.
- From iOS 16 a message body often sits in attributedBody as a typedstream blob instead of the text column. Those rows say their body is there rather than showing as an empty message.
- Read only: each reader asks the database what it holds, a database without the table it needs is refused rather than half-read, and nothing here touches a plan, a signing check or a restore.

### Packaging
- test_backup_types joins the build's test list. The packaged self-test checks that the type table is complete and that the window offers every type.

## 1.5.0 — December 12, 2026
The accounts and contacts stored on the device, and a command line for the app's own verbs.

### Accounts & Contacts (Backups tab)
- New section in the Backups tab: point it at a local iPhone backup and it reads the account usernames (the Gmail, iCloud or Hotmail address) with their account type, and the contacts with their names, phone numbers and emails. Nothing is read until the button is pressed.
- A backup made by this app is encrypted, so the section asks for the backup password. The password unlocks the backup keybag in memory, is never stored and never leaves the machine. A wrong password is reported as a wrong password, not as an empty phone.
- The decryption is the app's own: the backup keybag, the two-stage PBKDF2 the backup password goes through, RFC 3394 key unwrapping and AES-CBC in backupcrypto.py, pinned to the published FIPS-197 and NIST vectors. No third-party cryptography package is added.
- A file missing from the backup is named with its reason, so a protected file never reads as "this phone has no contacts".
- Read only: no plan, no signing check, no preflight and no restore path is touched. The answer is written to the reports folder on this computer and nowhere else.

### Commands tab
- New sidebar page: the app's own operations as typed commands, with help listing every command and its parameters and a scrollback of what ran and what came back.
- The commands are the app's verbs, not a shell: help, status, device, log, errors, plan, signing, backup, accounts, restore. Nothing here starts a process or hands text to the operating system.
- Each command calls the same method the matching button calls, so a typed command and a click cannot drift apart; restore from the console goes through the same owner confirmation dialog as the button.

### Packaging
- test_backupdata and test_console join the build's test list, and the packaged self-test now loads the backup reader and the console command table.

## 1.4.3 — December 12, 2026
Log check: paste a restore log and see where it stopped.

### Log check view
- New sidebar page next to Errors, plus a "paste a log instead" link on the Overview log panel. Paste a full idevicerestore, iTunes or 3uTools log and the view walks its checkpoint lines in order.
- The stop point is the last real failure, not the last line: a FAILURE line that carries result=0 did not fail, and the cleanup checkpoints (0x0647, 0x0648, 0x06C2, 0x06C6, 0x067C, 0x1613) print the previous failure's message again, so they are marked as a replay and never become the stop point.
- The 3uTools "Congratulations! Flashing completed successfully" line after a real failure is reported as a trap, not as success.
- The stop point names the checkpoint code, its log identifier, the workbook's reading of it, the result it ended on and the restore error the workbook links to it, with a button that hands that error to the Errors view.
- 0x1001 and 0x2001 mean two different things each and are shown with both readings instead of one guess.
- The device and firmware the log names (ProductType, build, iOS version, ECID) are shown above the steps.
- Identifiers stay byte for byte in every language; only the prose is translated, into ru, en, zh and ar. Every entry says whether it is an identifier, an identifier with a gloss, or prose, and a workbook reading that describes a failure is not shown next to a step that did not fail.
- Read only: nothing here touches a plan, a signing check or a restore.

### Packaging
- error_codes.json and checkpoints.json are now bundled into the Windows build. They were missing from the PyInstaller data list, so the Errors view and the log check had no data in the packaged EXE. The packaged self-test now loads both files and fails the build when either one does not answer.

## 1.4.2 — December 12, 2026
The Errors cards say where each entry came from.

- Every card carries a source line: the file and sheet the row was read from, the workbook's own label (SOURCE, FIELD, HIGH, MEDIUM, MODERN, COMMUNITY, FIELD CASE) and what that label means in words, for example "written in the reference, not confirmed by a measurement".
- The workbook says on its methodology sheet that it is an independent diagnostic aid and not official Apple documentation, so every card says that too. No row is given provenance it does not have.
- Entries whose reading comes from the panic review instead of the workbook name error_codes_review.json and say it is not the workbook. Rows taken from the quick-lookup sheet, which has no confidence column, show the file and the sheet and no label rather than an invented one.
- A closing line on each card marks the blocking / informational flag as the app's own reading of the row, not a workbook label.
- Display only: no change to parsing, to the data, to the restore path or to the version.
- The release workflow now refuses to publish a version that already has a tag. It stops the publish step with a message naming the version, publishes nothing, and fails the run, so one version number can never point at two different builds.

## 1.4.1 — December 12, 2026
Corrects the panic entries in the Errors view and closes the hex hole in the parser.

### iBoot panic numbers
- 109, 190 and 224 now carry the readings the panic review left standing instead of a bare boundary note. 190 shows AOP / sensor hub with its A16-and-newer scope, and NAND only as "also seen labelled NAND", never as the headline. 224 shows PMIC / i2c0 against the one real case (iPhone 7, d10ap, literal "iBoot Panic :224", i2c0 failure plus PMU setup write failed). 109 shows NAND as recognised but not verified, with no model or log text behind it. 79, 258 and 2321 stay bare boundary entries.
- A DDR-training reading for those three numbers is rejected and recorded in error_codes.json under meta.panic_review.rejected. It comes from a decimal and hex mix-up in the newer source file, which pairs 109 with 0x204, 190 with 0x208 and 224 with 0x20A, while 109 is 0x6D, 190 is 0xBE and 224 is 0xE0. The DDR readings belong to a hex-coded registry, not to these decimal codes.
- Panic readings live in error_codes_review.json, apart from the workbook, and each one carries its own confidence line.
- The parser now reads the way the log prints a panic ("iBoot Panic :224") without turning timestamps into codes.
- The English card for a panic number showed an internal label instead of the sentence; it now reads as written, and a test fails if an internal token ever reaches a card again.

### A hex number is not a decimal code
- Hex literals are dropped before any lookup, so 0x226 is never read as 226 (it is 550) and 0xE0 is never read as 224. A test pins the rule together with the decimal and hex pairs the source got wrong.

## 1.4.0 — December 12, 2026
Read-only restore error code reference.

### Errors view
- New sidebar page next to Panic Analyzer. Paste a code (4013, -100, -9800, 1600) or a whole log line: every code in it is extracted, and versions, sizes, ECIDs, hex addresses and percentages are ignored.
- Per code the view shows the ranked candidate domains with the context that separates them, the technician action, the "do not assume" line, the progress stage and the source confidence.
- Where the workbook documents competing readings (4013, 4014, 4015, 14, 9, 56, 3, -10, 1110, 1113, 53, 75) every candidate is shown with its own context; nothing is collapsed to a single hint.
- Each code is flagged blocking (a hardware candidate is listed, so a blind retry burns time and can cost a board) or informational (environment, software, server, signing).
- Data comes from `error_codes.json`, built by `tools/gen_error_codes.py` from the technician workbook: 94 codes, 49 of them with competing candidates. No row is typed by hand.
- The view is read only. It never gates a restore and does not change how the standard update or the restore preflight decide; test_errors.py checks that the module cannot reach the restore path and that a lookup leaves the plan and the window state untouched.
- Destructive 3uTools steps (DFU, erase, Fix Flash) are not carried over as instructions: the safe part of the same instruction is kept and every replacement is recorded in `error_codes.json` under meta.sanitized. iBoot panic numbers (79, 109, 190, 224, 258, 2321) are recognised and named as a different layer instead of being given restore advice.
- Every sentence in the data file is a key in translations.json, so the view answers in Russian, English, Chinese or Arabic; test_localization.py now fails if the data file carries a string the catalogue does not.

## 1.3.0 — December 12, 2026
First release with the Apple signing gate and one catalogue for every visible string.

### Apple signing check before a restore
- The preflight now asks Apple's own signing server (TSS) whether it still signs the selected build for the connected iPhone, using that IPSW's BuildManifest and the device ECID, and blocks the restore when Apple says no. Until now the only signing evidence was the IPSW.me catalog row, which is cached and can lag a revocation.
- The check runs twice: in the preflight the technician reads and approves, and again in the last revalidation immediately before the engine starts, so a revocation between the two still blocks the run.
- A failed or unreachable TSS check blocks the restore with a readable reason instead of letting the engine discover it after the device has been worked on.
- Firmware Center "Check IPSW" now reports the live TSS result for the connected device, and the dashboard shows the signing state next to the IPSW.
- No device write, no ticket stored, and nothing sent beyond the ECID, board and chip IDs from the manifest, and random nonces for the single request.
- New test_tss.py unit tests (15, no network); the packaged self-test also covers the request shape. Version string unchanged.

### Every visible string comes from the catalogue
- No user-visible text is left in code. All 137 message strings in core.py, extensions.py, tss.py and app.py now go through the translator at the point they are raised or logged, and every interface string lives in translations.json. Russian is the source text (the key); English, Chinese and Arabic carry a value for every key.
- translations.json now also declares the languages themselves (code, name, short label, `lang` tag, text direction). The language buttons in the window, the language list in the app and the RTL switch are read from that file, so adding a language is a data change: append it to `languages`, fill its values in `strings`, and the interface shows it.
- A language that is missing a single value fails the build: test_localization.py checks completeness, checks that every string the code shows and every Russian text node in the interface exists in the catalogue, and checks that adding a language needs no code change.
- Agreement text falls back to English when a new language has no agreement file yet, instead of failing.
- Diagnostic hint tables (error codes, panic markers) were moved to the same catalogue.

## 1.2.2 — maintenance preview
- Official GitHub repository configured. Startup and manual release checks include published previews and stable releases with installer and SHA256 assets. Numeric version comparison, localized status and official release page action. No automatic download or execution.
- The update check does not alter recovery plans or device state.
- Windows UTF-8 and Python SHA256 build fixes retained.
- Cryptex algorithm and engine build script unchanged.
- Native Windows build/acceptance and real-device GUI recovery remain pending for this version.

## 1.2.1 — public preview candidate
- Boosty and Sberbank donation options, four interface languages.
- Single-instance guard and packaged self-test before installer compilation.
- Retained original Cryptex recovery algorithm and engine build script.
- Source publication fixes: explicit UTF-8 in the version test, Python SHA256 helper instead of PowerShell Get-FileHash, documentation and proposed MIT license. These are source-package/build changes after the author's first 1.2.1 binary build; a fresh build is needed for the updated documents to be embedded. No change to device recovery code.
- Native Windows compilation and packaged self-test were reported successful by the author; real GUI recovery and clean-install acceptance are still pending.

## 1.2.0
- Smart Diagnostics, Panic Analyzer, Device Toolbox, Firmware Center, encrypted backups, Standard Update, local service history and manual update checking.

## 1.1.x
- Russian, English, Simplified Chinese, Arabic and optional donations.

## 1.0.0
- Installer build, removed demo mode, retained local diagnostics and recovery workflow.
