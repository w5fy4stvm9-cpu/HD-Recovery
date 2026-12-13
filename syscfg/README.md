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

Inside, Apple writes each property as a 32-bit length word with the top bit set, followed by
exactly that many bytes: the property path, NUL-terminated. The tool accepts a word only when
the length it states is exactly the printable NUL-terminated string that follows it, so a value
cannot pass for a key. `syscfg/MLB#/0x20,zeroes/0x20` is a key; `macaddr/wifiaddr,syscfg/WMac/6`
is a compound value and is not counted.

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
| d10ap | A10 | iPhone9,1, iPhone9,3 | 15.8.8 | 19H422 | 86 | 72 |
| d101ap | A10 | iPhone9,1, iPhone9,3 | 15.8.8 | 19H422 | 86 | 72 |
| d22ap | A11 | iPhone10,3, iPhone10,6 | 14.8 | 18H17 | 88 | 76 |
| d221ap | A11 | iPhone10,3, iPhone10,6 | 14.8 | 18H17 | 88 | 76 |
| d22ap | A11 | iPhone10,3, iPhone10,6 | 16.7.16 | 20H392 | 90 | 78 |
| d221ap | A11 | iPhone10,3, iPhone10,6 | 16.7.16 | 20H392 | 90 | 78 |

One file per board and iOS version, named `<board>_<ios>.json`, each carrying the model the IPSW
is for, the models Apple's own table puts with the board, the iOS version, the build, the member
path and the moment it was read. `index.json` is the same table in one file.

## What the numbers say

- **The set grows with the chip.** On the newest build read for each: 47 on A8, 61 on A9, 72 on
  A10, 78 on A11.
- **It is stable inside an era and moves at an iOS transition, not at every build.** n61ap is 47
  on 11.4.1, on 12.4.1 and on 12.5.8, the same 47 fields each time. n71ap and n71map are 52 on
  11.4.1 and 12.4.1, then 61 on 15.8.8.
- **The move is the same one on A9 and on A10**, which is what makes it an iOS change rather
  than a chip change: ten fields appear (`ARNC`, `AROC`, `ARXC`, `ARXN`, `GRNC`, `GRXC`, `GRXN`,
  `MdlC`, `rpcp`, and `CFG#/0x40,zeroes/0x40`) and one goes (`CFG#/0x20,zeroes/0x20`), on both
  chips, at the boundary between the iOS 12/13 builds and the iOS 15 one. The A8 never received
  it, because the A8 stops at iOS 12.
- **A11 shows the tail of the same story.** On d22ap, 14.8 already carries most of those ten, so
  14.8 to 16.7.16 adds only `Coor` and `rpcp`.
- **The two dies of one chip carry the same list in every build read.** n71ap and n71map are
  identical, as are d10ap and d101ap, and d22ap and d221ap. They are still kept as separate
  files, because a board is a board and the next build may not agree.
- **One IPSW can carry several boards.** The 4.7-inch restores carry three or four boards each:
  11.4.1 and 12.4.1 carry n61ap, n71ap and n71map; 13.7 carries d10ap, d101ap, d20ap and d201ap;
  15.8.8 carries n71ap, n71map, d10ap and d101ap. So the model an IPSW is named for is not the
  model a board belongs to, and every file records both.
- **30 fields appear on all four chips**, and 112 appear somewhere across them.

## What this is not

- Not DTS and not FDT. There is no `0xd00dfeed` anywhere in these payloads, so `dtc` cannot
  decompile them and Apple publishes no `.dts` source. This is Apple's own serialization, and
  the lists above are its key records.
- Not values. Only the field paths are decoded. What each field holds, and which ones the
  purple-mode tools write, is a separate question and is not answered here.
- Not a live device. Everything here is Apple's signed IPSW. Nothing came from the device tree
  dump that started this, which is Apple's data in a file with no licence.

## Limits

Three builds for A8, three for A9, two for A10 and two for A11, one model per chip. A board that
was never shipped on any of those models is not here at all, and a build older or newer than the
ones listed may carry a different set, as the 12/13 to 15 comparison shows.
