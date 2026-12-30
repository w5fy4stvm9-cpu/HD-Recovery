"""Every file the packaged exe opens at runtime, named once.

The PyInstaller command in `BUILD_EXE.cmd` carries its data files as `--add-data`
arguments, and that list is written by hand. It is the whole reason 1.21.0 shipped
without `data/nand_lookup.json`: the NAND page landed with its table in `data/`,
nothing in the build changed, and every capacity read on an installed copy stopped
at `[Errno 2] No such file or directory: ...\\_MEI000020d42\\data\\nand_lookup.json`.
The same omission had already cost `device_names.json`, `device_ids.json`,
`chip_names.json` and `iboot_codes.json` in 1.18.x, and it left
`data/panic_reference.json`, `data/panic_reference_corrections.json` and
`iboot_panic_reference.json` out of the shipped exe too, where those pages answered
as if the record held nothing.

The engine payload has its own list for the same reason, `engine/payload.txt`: the tools the
app spawns from the downloaded engine, read by the engine build and by `core.engine_missing()`.
It is registered here too, so a build that forgets to put it inside the exe fails the self-test
instead of failing a card.

So the list lives here, once, as (folder inside the bundle, file on disk):

  * `selftest.py` walks it inside the running exe, so a file that did not ship fails
    the build instead of a page;
  * `test_resources.py` compares it with the `--add-data` arguments in
    `BUILD_EXE.cmd` and with the paths the modules declare for themselves, so adding
    a table to the code without adding it to the build fails before PyInstaller runs.

A new data file is one line here and one `--add-data` argument in `BUILD_EXE.cmd`,
and the test names whichever side is missing it.
"""
from pathlib import Path

import core as c
import devicenames
import devicetable
import diagnostics_matrix
import errorcodes
import i18n
import iboot
import ibootref
import logcheck
import logintel.links as logintel_links
import mids
import nand
import nandmatrix
import nandpackages
import syscfgmap
import panic_terms
import panicref
import panicsensors


def files():
    """(folder in the bundle, file on disk) for every file the app opens at runtime.

    The folder is the destination PyInstaller takes: '.' for the top level of the
    bundle, 'data' for the tables that sit in `data/` on disk as well. Each path comes
    from the module that opens it, so a module that moves its table moves this entry.
    """
    return (
        ('.', c.BASE / 'ui.html'),
        ('.', i18n.CATALOG),
        ('.', c.BASE / 'release_config.json'),
        ('.', c.BASE / 'build_engine.sh'),
        ('.', c.BASE / 'README.md'),
        ('.', c.BASE / 'agreement.txt'),
        ('.', c.BASE / 'agreement.en.txt'),
        ('.', c.BASE / 'agreement.zh.txt'),
        ('.', c.BASE / 'agreement.ar.txt'),
        ('.', devicenames.TABLE),
        # The capability matrix the diagnostics page reads row by row: without it the
        # page has no rows to show and every row answers as unknown.
        ('.', diagnostics_matrix.DATA),
        ('.', devicetable.DATA),
        ('.', devicetable.NAMES),
        # The three facts Apple publishes about a model, which the details page shows beside
        # the readings from the phone: without the table those rows have no row to read.
        ('.', devicetable.FACTS),
        ('.', iboot.DATA),
        ('.', errorcodes.DATA),
        ('.', logcheck.DATA),
        ('.', panicsensors.DATA),
        ('.', panic_terms.TERMS),
        # The iBoot panic reference is data the app reads, not a workbook the technician
        # keeps: without it that page has nothing to look a code up in.
        ('.', ibootref.data_path()),
        ('data', nand.DATA),
        # The NAND_Query matrix the NAND page draws: without it the page has no rows,
        # which is the fault that cost 1.21.0 its part-number table.
        ('data', nandmatrix.DATA),
        ('data', nandpackages.DATA),
        ('data', syscfgmap.DATA),
        # The MID table the lookup page answers from: without it the page says every code is
        # unknown, which is the same failure as an empty table and looks like an answer.
        ('data', mids.DATA),
        ('data', panicref.DATA),
        ('data', panicref.CORRECTIONS),
        # The link table the log-intelligence lines point into: without it a line can only
        # ever be a reading, because a link with no row is refused by construction.
        ('data', logintel_links.DATA),
        # The generator writes two files and the reader opens both: the table, and the
        # rows it would not put in the table. Only the first one shipped in the batch
        # that added this package, so a packaged build could not answer how many rows
        # were kept out. Named here and in BUILD_EXE.cmd, it ships or the build fails.
        ('data', logintel_links.QUARANTINE),
        # The payload's contents, so a downloaded engine can be checked for the tools the code
        # spawns instead of only for the version it answers.
        ('engine', c.ENGINE_MANIFEST),
    )


def name(folder, path):
    """The file's name inside the bundle, the way the app resolves it at runtime."""
    leaf = Path(path).name
    return leaf if folder in ('', '.') else str(folder).rstrip('/') + '/' + leaf


def add_data():
    """The same list as --add-data arguments, source then destination folder."""
    return tuple((Path(path).as_posix(), folder) for folder, path in files())


def missing():
    """(name in the bundle, path on disk) for every registered file that is not there.

    A file of zero bytes counts as missing: PyInstaller writes the entry either way,
    and a page that opens it gets nothing back.
    """
    gaps = []
    for folder, path in files():
        target = Path(path)
        try:
            present = target.is_file() and target.stat().st_size > 0
        except OSError:
            present = False
        if not present:
            gaps.append((name(folder, path), str(target)))
    return gaps
