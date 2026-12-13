# SysCfg fields in Apple's own device tree, per board

Every IPSW carries the device tree iBoot loads, as `Firmware/all_flash/DeviceTree.<board>.im4p`.
The SysCfg fields a board has are named in it, which is what the purple-mode tools address.
This folder is the list of those names per board, read out of Apple's signed IPSWs.

Reference only: nothing in the program reads these files yet.

## Where the numbers come from

`tools/syscfg_fields.py` reads the zip tail of an IPSW and then only the one member, by HTTP
range requests, the same way `device_ids.json` reads a BuildManifest: 3 to 4 requests and a few
hundred KB per IPSW, never the whole file. The member is a DER SEQUENCE holding the strings
`IM4P` and `dtre`, an `EmbeddedDeviceTrees-<version>` name, an OCTET STRING with the payload, and
a small trailing manifest. From iOS 13 the payload is LZFSE; before that it is stored as it is.

Inside, Apple writes each string as a 32-bit length word with the top bit set, followed by
exactly that many bytes ending in NUL, and every SysCfg field in the tree is one of those
strings, `syscfg/MLB#/0x20,zeroes/0x20` among them. The tool accepts a word only when the
length it states is exactly the printable NUL-terminated string that follows it, so a number
cannot pass for a string, and a path inside a longer value, like
`macaddr/wifiaddr,syscfg/WMac/6`, is not counted as a field of its own.

Regenerate with:

    make -C /path/to/lzfse && export PATH=/path/to/lzfse/build/bin:$PATH
    python tools/syscfg_fields.py syscfg/plan.json --out syscfg

`plan.json` is the record of what was read: one entry per IPSW, with the model, the iOS version
and the build.

## The lists

| board | chip | models Apple puts with the board | iOS | build | property keys | SysCfg fields |
|---|---|---|---|---|---|---|
| n61ap | A8 | (iPhone7,2 is the IPSW's model; `device_ids.json` starts at iPhone8,1) | 11.4.1 | 15G77 | 55 | 47 |
| n61ap | A8 | " | 12.4.1 | 16G102 | 56 | 47 |
| n61ap | A8 | " | 12.5.8 | 16H88 | 56 | 47 |
| n71ap | A9 | iPhone8,1 | 11.4.1 | 15G77 | 60 | 52 |
| n71map | A9 | iPhone8,1 | 11.4.1 | 15G77 | 60 | 52 |
| n71ap | A9 | iPhone8,1 | 12.4.1 | 16G102 | 61 | 52 |
| n71map | A9 | iPhone8,1 | 12.4.1 | 16G102 | 61 | 52 |
| n71ap | A9 | iPhone8,1 | 15.8.8 | 19H422 | 70 | 61 |
| n71map | A9 | iPhone8,1 | 15.8.8 | 19H422 | 70 | 61 |
| d10ap | A10 | iPhone9,1, iPhone9,3 | 13.7 | 17H35 | 77 | 63 |
| d101ap | A10 | iPhone9,1, iPhone9,3 | 13.7 | 17H35 | 77 | 63 |
| d20ap | A11 | iPhone10,1, iPhone10,4 | 13.7 | 17H35 | 79 | 63 |
| d201ap | A11 | iPhone10,1, iPhone10,4 | 13.7 | 17H35 | 79 | 63 |
| d22ap | A11 | iPhone10,3, iPhone10,6 | 12.0 | 16A366 | 79 | 68 |
| d221ap | A11 | iPhone10,3, iPhone10,6 | 12.0 | 16A366 | 79 | 68 |
| d331ap | A11 | iPhone11,2, iPhone11,4, iPhone11,6 | 12.0 | 16A366 | 78 | 69 |
| d331pap | A11 | iPhone11,2, iPhone11,4, iPhone11,6 | 12.0 | 16A366 | 78 | 69 |
| d10ap | A10 | iPhone9,1, iPhone9,3 | 15.8.8 | 19H422 | 86 | 72 |
| d101ap | A10 | iPhone9,1, iPhone9,3 | 15.8.8 | 19H422 | 86 | 72 |
| d53gap | A14 | iPhone13,2, iPhone13,3 | 14.1 | 18A8395 | 85 | 70 |
| d53gap | A14 | iPhone13,2, iPhone13,3 | 15.5 | 19F77 | 86 | 71 |
| d53gdev | A14 | (dev board, not in `device_ids.json`) | 15.5 | 19F77 | 86 | 71 |
| d53pap | A14 | iPhone13,2, iPhone13,3 | 15.5 | 19F77 | 86 | 71 |
| d53pdev | A14 | (dev board, not in `device_ids.json`) | 15.5 | 19F77 | 86 | 71 |
| d22ap | A11 | iPhone10,3, iPhone10,6 | 14.8 | 18H17 | 88 | 76 |
| d221ap | A11 | iPhone10,3, iPhone10,6 | 14.8 | 18H17 | 88 | 76 |
| d22ap | A11 | iPhone10,3, iPhone10,6 | 16.7.16 | 20H392 | 90 | 78 |
| d221ap | A11 | iPhone10,3, iPhone10,6 | 16.7.16 | 20H392 | 90 | 78 |

One file per board and iOS version, named `<board>_<ios>.json`, each carrying the model the IPSW
is for, the models Apple's own table puts with the board, the iOS version, the build, the member
path and the moment it was read. `index.json` is the same table in one file.

## The A14 column was checked against something we did not produce

Every column in this folder rests on the same parser reading Apple's file, so a fault in the
parser would be invisible: it would agree with itself everywhere. Two rows have an independent
check, against device-tree dumps of the same boards made from live devices by someone else and
published as text. Neither dump is in this repository, and neither was used as a source for a row.

- **iPhone 12, A14.** The dump is iOS 14.0 (its own time-stamp says Wed Sep 30 02:13:54 PDT 2020),
  so it is compared with our 14.1 read, not with 15.5. It lists 70 non-MAC paths and our 14.1 row
  has the same 70. Every one of its 70 is in ours, and ours has nothing it does not.
- **iPhone XS Max, A11.** iOS 12.0. It lists 69 and our d331ap row for 12.0 has 69: the same 69.

Where the two sides could have diverged and did not: the dumps carry seven MAC paths
(`syscfg/BMac/6`, `syscfg/EMac/6`, `syscfg/EMc2/6`, `syscfg/WMac/6` and their `,zeroes/6` forms)
that are not standalone fields in either tree. In the dumps they appear only inside a longer
value such as `macaddr/wifiaddr,syscfg/WMac/6`, and in Apple's file they are not separate strings
either, so both sides leave them out of the count. Ten more paths that sit inside longer values in
the dumps are standalone fields in Apple's iBoot tree, and both counts include them.

Nothing from those dumps is in this repository: no path list, no URL, no author, no fixture. Only
path names were compared, no number was read out of them, and the tool that made them is not part
of the program.

## What the numbers say

- **The number is a property of the board and the build, and no single rule predicts it.** Within
  one board, a later iOS adds fields: the X goes 68 on 12.0, 76 on 14.8 and 78 on 16.7.16, and
  the A10 goes 63 on 13.7 to 72 on 15.8.8. At one era, a newer chip has more: on iOS 12 the 6 has
  47, the 6s has 52, the X has 68 and the XS Max has 69. But neither rule holds everywhere: the
  A8 stays at 47 across every build it has, and on iOS 15 the A14 has 71 while the A10 has 72.
- **So both of the easy sentences are wrong.** "More on a newer chip" fails at iOS 15, and "more
  on a newer iOS" fails wherever a board never got a later build. What the data supports is the
  narrow one: a list belongs to one board on one build, and these are the lists for the builds
  that were read.
- **The set is stable between builds and moves at an iOS transition, not at every build.** n61ap
  is 47 on 11.4.1, on 12.4.1 and on 12.5.8, the same list each time. n71ap and n71map are 52 on
  11.4.1 and 12.4.1, then 61 on 15.8.8. On the A14, 14.1 to 15.5 adds exactly one field, `rpcp`.
- **The move is the same one on A9 and on A10**, which is what makes it an iOS change rather than
  a chip change: ten fields appear (`ARNC`, `AROC`, `ARXC`, `ARXN`, `GRNC`, `GRXC`, `GRXN`,
  `MdlC`, `rpcp`, and `CFG#/0x40,zeroes/0x40`) and one goes (`CFG#/0x20,zeroes/0x20`), on both
  chips, between the iOS 12/13 builds and the iOS 15 one. The A8 never received it, because the
  A8 stops at iOS 12.
- **Boards of one chip agree, with one exception found so far.** n71ap and n71map are identical,
  as are d10ap and d101ap, d22ap and d221ap, and all four A14 boards including the two dev boards.
  The exception is A11: on 12.0 the X (d22ap) has 68 fields and the XS Max (d331ap) has 69, and
  seven fields are only on one of them (`ATGa`, `OOCl`, `SFCl`, `SIFC`, `SpCl`, `THPC`, `TTCL` on
  the X; `CLCL`, `CLOC`, `LSPr`, `MiGa`, `PTPM`, `PrAS`, `SpGa`, `SpTS` on the XS Max). Same chip,
  different board, different set, which is why a board is a board.
- **One IPSW can carry several boards.** The 4.7-inch restores carry three or four boards each:
  11.4.1 and 12.4.1 carry n61ap, n71ap and n71map; 13.7 carries d10ap, d101ap, d20ap and d201ap;
  15.8.8 carries n71ap, n71map, d10ap and d101ap; 15.5 carries four A14 boards. So the model an
  IPSW is named for is not the model a board belongs to, and every file records both.
- **30 fields appear on every board read**, and 130 appear somewhere across the 28 lists.

## What this is not

- Not DTS and not FDT in Apple's file. There is no `0xd00dfeed` anywhere in these payloads, so
  `dtc` cannot decompile them and Apple publishes no `.dts` source. This is Apple's own
  serialization, and the lists above are the SysCfg field paths it carries.
- Not values in the sense of contents. Only the field paths are decoded. What each field holds,
  and which ones the purple-mode tools write, is a separate question and is not answered here.
- Not a live device. Everything here is Apple's signed IPSW.

## Limits

Three builds for A8, three for A9, two for A10, four for A11 and two for A14, one or two models
per chip. The A14 read at 15.5 and the iOS 12 reads are builds Apple no longer signs but still
serves. A board that was never shipped on any of those models is not here at all, and a build
older or newer than the ones listed may carry a different set, as the 12/13 to 15 comparison
shows.
