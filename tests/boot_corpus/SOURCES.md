# Where these captures came from

Each file here is the phone's own console output, captured by someone on a real
device. None of it was written for this test. `bootlog.py` is proved against these
files and `test_bootlog.py` re-counts what each one holds, so the parser is tested
on the format the phone actually prints, not on a sample written to match it.

| File | Source | What it proves |
| --- | --- | --- |
| `iboot-n71map-recovery.log` | https://gist.github.com/yarshure/70c45d3b187df1b991c3af228646b10e | An iPhone 6s Plus on iOS 10: the iBootStage2 banner, the serial fields, the `Boot Failure Count` line, the display and USB lines, the recovery prompt and its help list. The capture starts in the phone's root shell, so it also shows a shell session above the boot. |
| `irecovery-n61-remote-boot.log` | https://pastebin.com/UJP55EKi | The same banner format for a Remote boot (n61, iOS 12), and iRecovery's own preamble, which is the tool talking and not the phone. |
| `restore-iphone11-ramdisk.log` | https://gist.github.com/yarshure/fdfc692b56c66f44a29403b3f9adcd9f | An iPhone 11 restore ramdisk: 70 `CHECKPOINT BEGIN` / 67 `END`, a warning, two failures, the step table echoed back after every checkpoint, ASR progress and the connection-retry triplet. The only capture here with the ramdisk's clock on each line. |
| `dcsd-ios4.2.1-iphone3g-boot.log` | https://github.com/kurtbain250/DCSD-UART/blob/master/iOS%204.2.1%20iPhone%203G%20Boot%20UART | The old banner (`:: iBoot for n82ap`), NAND and FTL lines, and no `hash:line` trace at all, so a rule that assumes the trace exists would be wrong. |
| `dcsd-ios6.1.3-iphone4s-boot.log` | https://github.com/kurtbain250/DCSD-UART/blob/master/iOS%206.1.3%20iPhone%204S%20Boot%20UART | `LLB found invalid memory signature, Rebooting` and `Boot Failure Count: 1`. |
| `dcsd-ios8.0-iphone4s-restore-iboot-ibec.log` | https://github.com/kurtbain250/DCSD-UART/blob/master/iOS%208.0%20to%207.1%20iPhone%204S%20Restore%20iBoot%20+%20iBEC%20UART | `iBoot not saving panic log.`, a boot failure counter that climbs, and an iBoot handover to iBEC. |
| `dcsd-ios9.1-iphone5s-boot.log` | https://github.com/kurtbain250/DCSD-UART/blob/master/iOS%209.1%20iPhone%205S%20Boot%20DCSD | 124 trace lines against 36 that carry something: the noise ratio on a normal boot. |
| `dcsd-ios11.1.2-iphonex-boot.log` | https://github.com/kurtbain250/DCSD-UART/blob/master/iOS%2011.1.2%20iPhone%20X%20Boot%20DCSD | The worst ratio in the corpus: 444 lines, 39 worth reading. |
| `dcsd-ios11.3.1-iphone6s-boot.log` | https://github.com/kurtbain250/DCSD-UART/blob/master/iOS%2011.3.1%20iPhone%206S%20Boot%20DCSD | A short boot whose serial line carries an empty ECID. |
| `dcsd-ios11.3.1-iphone6s-power-down.log` | https://github.com/kurtbain250/DCSD-UART/blob/master/iOS%2011.3.1%20iPhone%206S%20Power%20Down%20DCSD | A power-down: no banner, `Starting power-off simulation`, `power button press detected`. A capture that is not a boot. |
| `dcsd-ios12.1.2-iphone6s-boot.log` | https://github.com/kurtbain250/DCSD-UART/blob/master/iOS%2012.1.2%2016C101%20iPhone%206S%20Boot%20DCSD | The same phone on the next build, so the banner fields can be compared across versions. |
| `dcsd-ios12.1.3-iphone6s-boot.log` | https://github.com/kurtbain250/DCSD-UART/blob/master/iOS%2012.1.3%20iPhone%206S%20Boot | A full boot: image table, battery, display init, autoboot delay, and the handover. |
| `panic-report-xnu-3789.log` | https://gist.github.com/yarshure/7557b85eea1ca12b886dd1c9ce69c190 | A panic report from a Mac rather than a phone. It is here to prove the parser does not call every panic a boot: no banner, no stages, mode `panic`. |

Every file was compared against its URL again on 15 Dec 2026: each one matches the
source byte for byte, except the pastebin capture, which is stored here with LF line
endings instead of the CRLF it serves (the parser normalizes both).

## What the corpus does not hold

No capture here comes from a phone in DFU mode, and that absence is the protocol's,
not a gap in the search. The public account is that DFU-like bootloaders (SecureROM,
WTF, LLB, and iBSS after iOS 5) do not read NVRAM, so they never reach the code that
would enable the UART, and a patched iBSS "doesn't talk much" either:
https://nyansatan.github.io/dfu-uart/ — so a DFU console that prints nothing is the
expected reading, not a fault the terminal should report.

No capture here comes from a phone in Recovery over USB either. The USB recovery
console is a command prompt that answers what is typed into it; it is not a stream of
the phone's own log. The live sources this program has are a UART cable and a file
another program writes.

## What the `hash:line` trace is

The most common line in the corpus, `d64e4ac4ef51039:2227`, is counted as noise and
never shown. The public account of the format: from iOS 9, RELEASE iBoots replaced
their log strings with a hash of the file name and line number of the `printf()` that
printed them, and a mapping back needs a table this program does not carry
(https://nyansatan.github.io/iboot-log-deobfuscation/, and the monitor that does it,
https://github.com/NyanSatan/polinaserial). No line in this corpus decodes to a known
file and line, so the format is cited here and not claimed as proved.

## Licence

None of these sources carries a licence. The files are device output, kept here as
test evidence with the URL beside each one, and every one can be fetched again from
that URL. If the corpus is ever redistributed on its own, cite the sources above.
