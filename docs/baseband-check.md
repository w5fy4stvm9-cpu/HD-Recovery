# The baseband check before a restore (idea 4)

Reads the phone and the catalogue, and changes nothing. It never says the baseband is dead and
never says a restore is forbidden: locking is a verdict, and a cable cannot tell a dead modem
from a key that did not answer.

## What it reads, and from where

`radiosrecord.record(root)` already makes the single `ideviceinfo` call and returns each key with
the key name it came from and an honest state (`read`, `not-reported`, `not-applicable`). The
check reuses that answer: **no extra call to the phone**. Keys used: `BasebandVersion`,
`BasebandStatus`, `BasebandSerialNumber`, `BasebandChipID`, `IMEI`, `ICCID`, `SIMStatus`,
`NoTelephonyCapabilty`, plus the board the plan will use.

## The three rules the card keeps

1. **Not available is not faulty.** `ideviceinfo` answers over a trusted, unlocked link, so in
   Recovery or DFU the keys do not come back. The card says the keys are not available in the
   current mode and, when a reading was taken in Normal mode earlier, shows that reading with
   the time it was taken. A key that did not answer prints "the phone did not answer this key",
   never "the modem is missing" (the rule `radiosrecord` already keeps, carried over unchanged).
2. **Every possibility for 4013 and -1, side by side.** When the failure has happened, the card
   shows the catalogue's own rows: `-1` → «модем (Baseband)», and `4013` → its three domains
   (шлейф динамика / КЗ I2C, NAND, CPU / I2C / U2 / Wi-Fi / модем / USB), each with its own
   confidence word, action and "do not assume". All of them at once, none chosen on its own.
3. **The button stays live.** The alert is red and conditional - "if the restore stops at -1 or
   4013, these lines are what name it" - and it sits above the restore button without disabling
   it. The decision is the technician's.

## Shape

```
basebandcheck.card(root, mode, catalogue, last_reading=None)
  -> {'mode': ..., 'readings': [...], 'mode_note': ..., 'ranges': [...], 'alert': ...}
```

`readings` are lines; `ranges` are the catalogue's rows for -1 and 4013, untranslated data with
their source; `alert` exists only when the restore has stopped on one of those codes. One hook
in `app.py` beside the plan, read only: it cannot start, stop or change a restore.

## Tests

- a key that did not answer is never rendered as a fault;
- in Recovery or DFU the card says so instead of showing a silent phone as a broken modem;
- 4013 shows all three ranges and never one;
- the alert never disables the button (asserted against the page's own markup);
- nothing in the module writes, signals or touches the device.
