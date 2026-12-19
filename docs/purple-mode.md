# Purple mode: the route, and what this build drives of it

His route, in his words: the phone goes into DFU, is connected with a DCSD cable or any cable
that carries UART, and a press puts it in purple mode; from there SysCfg is read and written,
Wi-Fi is done, and the software is erased and restored, all without lifting the NAND.

His correction, which this build follows: **purple mode has nothing to do with checkm8.** The
images are Apple-signed, and a DFU bootrom takes an Apple-signed stage 1 for its own board, so a
phone that was never pwned is the normal case. The exploit words belong to the Arduino page and
do not appear on this one.

## What this build does

1. **Read the phone.** `irecovery -q` in DFU gives CPID, BDID, ECID, MODEL and PRODUCT. The mode
   is the word the bootloader printed, never a guess from a USB PID.
2. **Read the folder he chooses.** `purple.scan` walks it once and groups the files by the board
   token in each name: `iBSS.<board>.img4`, `iBEC.<board>.img4` or `iBoot.<board>.img4`,
   `diag.<board>.img4`, and `ibss.raw` with `diag.img4` under a board folder. The longest
   matching token wins, so `N71m` is used for N71MAP and `N71` for N71AP.
3. **Take stage 1 and stage 2 from the IPSW when the folder has none.** `purple.ipsw_images`
   finds the `iBSS` and `iBEC` members the manifest's own identity for this board names, matched
   on `Info.DeviceClass` (the same word the phone prints as MODEL). The extracted files are
   written under the program's data folder, never into his folder and never into the repository,
   and their IM4P type is read back before use. The page says which version it sent, so a
   version that hangs mid-chain can be swapped for another on the next attempt.
4. **Show every board.** Apple's own rows out of `device_ids.json` for A9 to A13, the three A7/A8
   iPhone boards his folder carries, and a row for any file token no board matched. A board with
   no image says so; a partial set names what is missing and what the IPSW will supply.
5. **Drive the upload.** iBSS, wait for recovery, iBEC/iBoot, `boot-args usbserial=enable` and
   `saveenv` (optional, it changes NVRAM), the Diags image, `go`, and what the phone says
   afterwards. Each step reports its own result and the reason it failed.

Before anything is sent, the IM4P type inside each file is read. A file that calls itself `diag`
is not sent as stage 1, and a file that calls itself `ibss` is not sent as the Diags image. A
file that names no type (his `iBoot.D20.img4` says `none`) is sent, and the step says so.

The Diags image is never taken from an IPSW, because it is not in one: it comes from the folder
or the run cannot start.

## The two dies of one chip, and why the board code carries a letter

His source (19 Dec 2026): A9 is the one generation built on two processes, S8000 by Samsung at
14 nm and S8003 by TSMC at 16 nm. In the iPad 5th Gen (iPad6,11 / iPad6,12) Apple put the letter
in the board code itself, `J71sAP` / `J71tAP` for Wi-Fi and `J72sAP` / `J72tAP` for cellular, so
that iBSS, DeviceTree and kernelcache are steered to the right die definitions inside one shared
IPSW. The same split appears as `N71` / `N71m` on the iPhone 6s and `N66` / `N66m` on the 6s Plus.

Two consequences this build follows:

* `J71S` and `J71T` are two boards in the table and two entries in the picker, never one device.
  The IPSW is matched on the identity whose class starts with the connected board's code, so
  `j71s` finds `j71sap` and never `j71tap`, and the exact class wins when both exist.
* A board whose code carries the letter says which die it is: `J71S` shows A9 · Samsung S8000
  (14 nm) with CPID 0x8000, `J71T` shows A9 · TSMC S8003 (16 nm) with CPID 0x8003.

The folder's own images agree with the family and the year but not with the die: `iBSS.J71S`
says `iBootStage1 for ipad6f, Copyright 2007-2017` and the two files differ, but neither names
its process. The die attribution rests on his source above.

## Which diag a board may borrow, and in what order

A board with no diag of its own borrows one, and the order is by die first, then by board.
The die is the CPID the bootrom prints, taken per board from ipsw.me's device data, which reads
Apple's own board identities (fetched 19 Dec 2026):

| board | platform | CPID |
| --- | --- | --- |
| N71AP (iPhone 6s) | s8000 | 0x8000 |
| N71mAP (iPhone 6s) | s8003 | 0x8003 |
| N66AP (iPhone 6s Plus) | s8000 | 0x8000 |
| N66mAP (iPhone 6s Plus) | s8003 | 0x8003 |
| N69AP (iPhone SE) | s8003 | 0x8003 |
| N69uAP (iPhone SE) | s8000 | 0x8000 |
| J71sAP (iPad 5) | s8000 | 0x8000 |
| J71tAP (iPad 5) | s8003 | 0x8003 |

The letter is not a rule: `m` marks the TSMC die on the 6s and the Samsung die on the SE. So
the table is by board, and the chains follow it:

* N69 takes N71m, then N66m (same die), then N69u (same board, other die), then N71, then N66.
* N71m takes N66m (same die), then N71 (same board, other die).
* N66m takes N71m (same die), then N66 (same board, other die).
* D101 takes D10, D20 and D21 take D2X. Unchanged: same chip, same die.

That puts the die match first and the same board second, which is the reverse of the first
chain for N69 and is reported as a correction rather than changed quietly. Every borrowed row
still carries its reason and "not tested".

## Generations

A borrowed diag comes from an old factory build, and an old DeviceTree or memory map can be
rejected by a much newer stage 1. So when a diag is borrowed:

* stage 1 and stage 2 come from the oldest IPSW the program has been pointed at for that board,
  even when the folder carries its own, and the log records the choice before the first byte;
* the page shows the diag's build and date beside the stage 1's build and date, read from the
  payloads themselves (`N71Casaval17C315aa` / 2015-08-14 against `iBoot-7459.202.8` / 2023-04-01);
* a gap of three years or more is a warning on the page, not a silent choice;
* when either payload prints no date, the page says the distance cannot be measured instead of
  guessing one;
* with no IPSW for the board, the folder's stage 1 is used and the page says the generations are
  not aligned.

"Available" means the IPSWs chosen for this board so far, and the page says how many were
compared. This build does not download IPSWs.

## Getting out again

The page carries an exit control, and it works on a phone this program has never run on in this
session. It reads the phone first, because the run's state in memory is not evidence of what the
phone holds.

In order: clear the boot-args this program set, restore `auto-boot true`, send `reboot` through
`irecovery`, then read the phone again and say what it answered.

* `irecovery` cannot read `boot-args` back, so the program keeps a small record of what it wrote
  (ECID and board) in its own data folder. The clear only happens when that record names the same
  ECID as the phone on the cable. With no record, or a record for another phone, the boot-args
  step is skipped and the page says the program left them alone. It never clears a value it did
  not write.
* A returned command is not an exit. The last step reads the phone again: no answer means the
  reboot was accepted and the page says exactly that, that the phone returning to normal mode is
  not confirmed, since only its screen shows it. A phone still answering in a mode is named with
  that mode.
* When the phone does not answer at all, the page shows the way out by hand for that board's own
  combination: Power+Home on the A7/A8/A9 phones and iPads, Power+Volume Down on the A10, Volume
  Up, Volume Down, then Side held on the A11. A board whose combination is not recorded (the A12
  and later) gets a sentence saying so. It never prints a generic "hold Power".

## What this build does not do

* It does not bundle or copy a single image. `BUILD_EXE.cmd` adds no `.img4` or `.raw` file, and
  a test pins that.
* It does not drive the raw sets: a folder carrying `ibss.raw` instead of an IMG4 is a set for a
  different loader, and the row says so and the start is refused.
* It does not claim a result it cannot see. After `go` the program can only say whether the
  phone still answers as iBoot. Purple mode itself is a screen, and this build has never seen one.
* It does not claim the phone is out of purple mode because `reboot` returned 0. Exit reports the
  reboot as acknowledged, and says the return to normal mode is unconfirmed.

## What is not proven

No phone was connected while this was written, and no Windows machine ran it:

* the DFU field names are read from libirecovery's own output format, not from a live phone;
* the step order is `boot.sh`'s and his A5 readme's, not a bench observation;
* the wait for recovery (25 s) and the upload window (240 s) are limits this build chose;
* whether a given IPSW's iBSS/iBEC boot a given board to Diags is unknown to this build, and
  every row says untested rather than implying otherwise.

The bench session that settles it: one phone, DFU, his folder and one IPSW, watching which step
reports what. `WINDOWS_VALIDATION.md` is where a session like that is recorded.
