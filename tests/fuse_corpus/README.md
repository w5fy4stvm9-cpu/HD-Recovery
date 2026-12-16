# Fuse dumps

## soc-properties-8030.txt

A real `soc --properties` dump from a T8030 (A13), as printed by the tool on the phone.

Origin: the gist yarshure/8030.txt, dated 2 June 2021. The user's session fetched it and sent
it to us on 2021-06-02's page; we did not re-fetch it ourselves, so this file is that text as
it arrived, unedited.

What it is here for: the key spellings (`fuse-rev`, `security-epoch`, `security-domain0/1`,
`production-mode`, `board-id`, `primary-cpu`) and the noise families (`*-io-leakage-bin-fuse`,
`*-ids-bin-fuse`, `dram-memory-revid1/2`, `bin-cut-info-change-flag`, `gpio-iol-*`). A guess at
those names would have missed `prod-id:1` with no space after the colon and the trailing spaces
on several values.

What it is NOT: reference values. Every number in it is one unit's readings. Nothing in the
program compares another phone's dump against this file, and `test_fuseread.py` fails the build
if any of its distinctive values appear in `fuseread.py`.
