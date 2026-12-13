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
a small trailing manifest. From iOS 13 the payload is LZFSE; on iOS 12 it is stored as it is.

Inside, Apple writes each property as a 32-bit length word with the top bit set, followed by
exactly that many bytes: the property path, NUL-terminated. The tool accepts a word only when
the length it states is exactly the printable NUL-terminated string that follows it, so a value
cannot pass for a key. `syscfg/MLB#/0x20,zeroes/0x20` is a key; `macaddr/wifiaddr,syscfg/WMac/6`
is a compound value and is not counted.

Regenerate with:

    make -C ../lzfse && PATH=... # Apple's lzfse decoder, a build tool only
    python tools/syscfg_fields.py syscfg/plan.json --out syscfg

`plan.json` is the record of what was read: one entry per IPSW, with the model, the iOS version
and the build.

## The lists

| board | chip | models Apple puts with the board | iOS | build | property keys | SysCfg fields |
|---|---|---|---|---|---|---|
| n61ap | A8 | (iPhone7,2 is the IPSW's model; `device_ids.json` starts at iPhone8,1) | 12.5.8 | 16H88 | 56 | 47 |
| n71ap | A9 | iPhone8,1 | 15.8.8 | 19H422 | 70 | 61 |
| n71map | A9 | iPhone8,1 | 15.8.8 | 19H422 | 70 | 61 |
| d10ap | A10 | iPhone9,1, iPhone9,3 | 15.8.8 | 19H422 | 86 | 72 |
| d101ap | A10 | iPhone9,1, iPhone9,3 | 15.8.8 | 19H422 | 86 | 72 |
| d10ap | A10 | iPhone9,1, iPhone9,3 | 13.7 | 17H35 | 77 | 63 |
| d101ap | A10 | iPhone9,1, iPhone9,3 | 13.7 | 17H35 | 77 | 63 |
| d20ap | A11 | iPhone10,1, iPhone10,4 | 13.7 | 17H35 | 79 | 63 |
| d201ap | A11 | iPhone10,1, iPhone10,4 | 13.7 | 17H35 | 79 | 63 |
| d22ap | A11 | iPhone10,3, iPhone10,6 | 16.7.16 | 20H392 | 90 | 78 |
| d221ap | A11 | iPhone10,3, iPhone10,6 | 16.7.16 | 20H392 | 90 | 78 |
| d22ap | A11 | iPhone10,3, iPhone10,6 | 14.8 | 18H17 | 88 | 76 |
| d221ap | A11 | iPhone10,3, iPhone10,6 | 14.8 | 18H17 | 88 | 76 |

One file per board and iOS version, named `<board>_<ios>.json`, each carrying the model, the iOS
version, the build and the IPSW it was read from. `index.json` is the same table in one file.

## What the numbers say

- **The field set grows with the chip.** 47 fields on A8, 61 on A9, 72 on A10, 78 on A11.
- **It moves between iOS versions on the same board.** On d10ap, iOS 13.7 has 63 fields and
  15.8.8 has 72: ten appear (`ARNC`, `AROC`, `ARXC`, `ARXN`, `GRNC`, `GRXC`, `GRXN`, `MdlC`,
  `rpcp`, and `CFG#/0x40,zeroes/0x40`) and one goes (`CFG#/0x20,zeroes/0x20`). On d22ap,
  14.8 has 76 and 16.7.16 has 78, adding `Coor` and `rpcp`. So a list belongs to a board *and*
  a build, not to a board alone.
- **The two dies of one chip carry the same list.** n71ap and n71map are identical, as are
  d10ap and d101ap, and d22ap and d221ap. They are still kept as separate files, because a
  board is a board and the next build may not agree.
- **One IPSW can carry several boards.** The 13.7 `iPhone_4.7_P3` restore carries d10ap,
  d101ap, d20ap and d201ap, so the model an IPSW is named for is not the model a board belongs
  to. Every file records both.
- **30 fields appear on all four chips**, and 112 appear somewhere in the four.

## What this is not

- Not DTS and not FDT. There is no `0xd00dfeed` anywhere in these payloads, so `dtc` cannot
  decompile them and Apple publishes no `.dts` source. This is Apple's own serialization, and
  the lists above are its key records.
- Not values. Only the field paths are decoded. What each field holds, and which ones the
  purple-mode tools write, is a separate question and is not answered here.
- Not a live device. Everything here is Apple's signed IPSW. Nothing came from the device tree
  dump that started this, which is Apple's data in a file with no licence.

## Limits

Two iOS versions for A10 and A11, one for A8 and A9, one model per chip. Older or newer builds
of the same board may carry a different set, as the 13.7 to 15.8.8 comparison shows.
