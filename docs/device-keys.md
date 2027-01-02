# The device identity keys: what answers in Normal mode, and what does not

A list of keys was proposed for the device page, taken from `ideviceinfo`,
`ideviceinfo -q com.apple.mobile.battery` and `idevicediagnostics ioreg AppleSmartBattery`.
Every key in it was checked against the tools' own source and against dumps printed by real
phones, on 2026-12-30. This page is the result: what each key is, where it lives, which builds
print it, and which of the claims around it are wrong.

The rule the page follows is the program's own: a value is what the phone answered. A key the
phone did not print is "the source answered without this key", never "the part is missing" and
never a zero.

## The three commands, as the tools actually define them

| command | what it really does |
| --- | --- |
| `ideviceinfo` | one request, every key the phone chooses to print in the global lockdown answer. `-x` prints the same answer as an XML property list instead of the key/value form, which is easier to parse and is what the tool's source does with `plist_to_xml`. |
| `ideviceinfo -q <domain> [-k <key>]` | the same request, narrowed to one domain. The domains `ideviceinfo` knows are listed in its own source, and a domain name it does not know only earns a warning. |
| `idevicediagnostics ioreg [PLANE]` | the IORegistry **by plane** (`IODeviceTree`, `IOPower`, `IOService`). The argument is a plane name, not a node name. |
| `idevicediagnostics ioregentry [KEY]` | **one entry by node name** (`AppleSmartBattery`, `AppleARMPMUCharger`, `ASPStorage`). This is the command that reads a battery node; `ioreg AppleSmartBattery` asks for a plane called `AppleSmartBattery` and gets nothing. |

`ioreg` by plane stopped working at iOS 9.1 and `ioregentry` was added in its place; the
`AppleARMPMUCharger` node stopped answering around iOS 12, and from iPhone 8 the battery node is
`AppleSmartBattery` (libimobiledevice issues 660 and 823, and the commit that added `ioregentry`).

## The keys, checked

`exists` means the key is really in that answer; `carries` is what the value is; `builds` is
where a dump was found that prints it.

### The global lockdown answer

| key | exists | carries | builds seen | verdict |
| --- | --- | --- | --- | --- |
| UniqueDeviceID | yes | the UDID, 40 hex characters, derived from the chip | iOS 6 to 15 | confirmed |
| UniqueChipID | yes | the ECID, **decimal** (1707430441053478). Recovery mode prints the same number in hex | iOS 6 to 15 | confirmed |
| SerialNumber | yes | the device serial | all | confirmed |
| MLBSerialNumber | yes | the logic board's serial | iOS 6, 10, 12.4, 13.3.1, 15.7.1 | confirmed, version-dependent: not in every build's global answer, and MobileGestalt (the other route) closed at 17.4. The lockdown cache can still carry it |
| ProductType | yes | the model identifier (iPhone13,2) | all | confirmed |
| HardwareModel | yes | the board name (D53gAP, N69AP) | all | confirmed |
| HardwarePlatform | yes | the chip family (t8030, s8003) | iOS 6 to 15 | confirmed |
| DieID | yes | the die's own identifier. On some generations it prints the same number as UniqueChipID, on others a different one | iOS 6 to 15.7.1 | confirmed |
| WiFiAddress | yes | the Wi-Fi MAC | all | confirmed |
| BluetoothAddress | yes | the Bluetooth MAC | all | confirmed |
| BasebandSerialNumber | yes, cellular models | the modem's serial, as base64 of its bytes | iOS 6 to 15.7.1 | confirmed |
| BasebandVersion | yes, cellular models | the modem firmware version | iOS 6 to 15.7.1 | confirmed |
| EthernetAddress | yes | the Ethernet MAC, which is the Wi-Fi address plus one | iOS 10, 13, 15.7.1 | confirmed, and not worth a row of its own |
| FirmwareVersion | yes | the **iBoot** version (iBoot-7459.140.15), not the iOS version | iOS 6 to 15.7.1 | confirmed |
| WirelessBoardSerialNumber | yes | the wireless module's board serial (62532703AD) | iOS 12, 13.3.1, 15.7.1 | confirmed |
| ChipSerialNo | yes | the baseband chip serial, the same bytes as BasebandSerialNumber | iOS 12, 13.3.1, 15.7.1 | confirmed, a duplicate of BasebandSerialNumber |
| CertID | yes | the baseband certificate id, the same number as BasebandCertId | iOS 10 to 15.7.1 | confirmed, a duplicate |
| FusingStatus | yes | the SoC's fuse state; 3 on a production phone | iOS 10 to 15.7.1 | confirmed |
| DeviceColor | yes | the enclosure colour as a hex code (#272728) | iOS 10 to 15.7.1 | confirmed |
| DeviceClass | yes | iPhone / iPad / iPod | all | confirmed |
| ProductName | yes | "iPhone OS" | all | confirmed |
| ModelNumber | yes | the part number (MKUQ2) | all | confirmed |
| RegionInfo | yes | the region the phone was sold in (LL/A) | all | confirmed |
| ActivationState | yes | Activated / Unactivated | all | confirmed |
| PasswordProtected | yes | whether a passcode is set | all | confirmed |
| BrickState | yes | whether the phone is in a brick state | iOS 6 to 15.7.1 | confirmed |
| TimeIntervalSince1970 | yes | the phone's own clock, as a Unix timestamp | iOS 6 to 15.7.1 | confirmed |
| BasebandStatus | yes, cellular models | "BBInfoAvailable" when the modem answered | iOS 6 to 15.7.1 | confirmed |
| BasebandChipID | yes, cellular models | the baseband chip's **model** id, the same on every phone of that model | iOS 6 to 15.7.1 | confirmed, and it does not identify a unit |
| BasebandMasterKeyHash, BasebandRegionSKU, BasebandKeyHashInformation, BasebandActivationTicketVersion | yes, cellular models | modem keys and hashes | iOS 6 to 15.7.1 | confirmed, raw evidence |
| InternationalMobileEquipmentIdentity, ...2 | yes, with a SIM | IMEI 1 and IMEI 2 | all | confirmed |
| MobileEquipmentIdentifier | yes, with a SIM | MEID | all | confirmed |
| IntegratedCircuitCardIdentity | yes, with a SIM | the SIM's ICCID | all | confirmed |
| SIMStatus, SIMTrayStatus | yes, cellular models | the SIM's own constants | all | confirmed |

### `com.apple.mobile.battery`

The domain answers **six** keys, and no more: `BatteryCurrentCapacity`, `BatteryIsCharging`,
`ExternalChargeCapable`, `ExternalConnected`, `FullyCharged`, `GasGaugeCapability`.

| key as proposed | verdict |
| --- | --- |
| BatteryCurrentCapacity | confirmed, in this domain |
| BatteryIsCharging | confirmed, in this domain |
| BatterySerialNumber | **wrong domain.** This domain does not carry it. The battery serial is the `Serial` string of the `AppleSmartBattery` entry, and on iOS 17.3 and earlier also MobileGestalt's `BatterySerialNumber` |
| CycleCount | **wrong domain.** It is `CycleCount` on the `AppleSmartBattery` entry, and the pack's own `BatteryData.CycleCount` on newer builds |
| DesignCapacity | **wrong domain.** `DesignCapacity` on `AppleSmartBattery` (inside `BatteryData` on iOS 27), and `DesignCapacity` in the relay's `GasGauge` report |
| NominalChargeCapacity | **wrong domain.** `NominalChargeCapacity` on `AppleSmartBattery`, inside `BatteryData` on iOS 27 |

### The battery node (`ioregentry AppleSmartBattery`)

| key | exists | carries | verdict |
| --- | --- | --- | --- |
| Voltage | yes | millivolts | confirmed |
| InstantAmperage | yes | milliamps, signed: negative while the phone runs on the battery | confirmed |
| Temperature | yes | hundredths of a degree Celsius on `IOPMPowerSource`, `AppleARMPMUCharger` and `AppleSmartBatteryPack`; the unit is not documented for `AppleSmartBattery` itself, and newer builds moved it into `BatteryData` | confirmed, unit version-dependent - this program prints the raw number where the unit is not established |
| AdapterDetails | yes while a charger is connected | Watts, Current, Voltage, FamilyCode | confirmed, and absent with no charger, which is not a fault |

`idevicediagnostics ioreg AppleSmartBattery` is not that read. `ioreg` takes a plane; the entry
comes from `ioregentry`.

### The domains the list did not name

| domain | what it adds |
| --- | --- |
| `com.apple.PurpleBuddy` | `SetupDone`, `SetupFinishedAllSteps`, `SetupState` (`RestoredFromDevice`), `SetupVersion`, `Language`, `Locale`, `deviceType`, `hardwareModel`. A phone sitting at the setup assistant answers here, which is how a restore is confirmed finished |
| `com.apple.mobile.lockdown_cache` | the phone's own cached copies of keys the global answer leaves out (PartitionType, SIMTrayStatus, ProtocolVersion, MLBSerialNumber) |
| `com.apple.disk_usage` | TotalDataCapacity, AmountDataAvailable, TotalDataAvailable |
| `idevicediagnostics diagnostics GasGauge` | CycleCount, DesignCapacity, FullChargeCapacity - the second route to the battery counters when the IORegistry entry does not answer |
| `idevicediagnostics diagnostics WiFi` / `NAND` | the relay's Wi-Fi and NAND reports; the NAND structure is undocumented and is raw evidence only |
| `idevicediagnostics mobilegestalt <keys>` | the part serials (PanelSerialNumber, BatterySerialNumber, MLBSerialNumber, the camera modules) on **iOS 17.3 and earlier**. iOS 17.4 answers `MobileGestaltDeprecated` to every key |

## Part pairing: what a Normal-mode read can and cannot say

**Cannot.** A booted, trusted phone does not answer with the verdict the Settings screen shows.
Apple's own description of Parts and Service History (support 102658) puts the messages on the
device screen, with the information "collected by Apple and stored as part of the device
information maintained for your iPhone". No lockdown key, no domain and no relay request returns
Genuine / Unknown / Unverified / Used. The question "is there any key or service for parts and
service history" has been open on libimobiledevice since 2022 with no answer (issue 1301).

**Where the records actually live.** The pairing data is on the NAND: SysCfg holds the component
serials and the software-behaviour bits, and the tools that display or change it work through a
diagnostic image (Apple-signed Diags) over a DCSD/UART cable, or from a NAND dump - MagicCFG is
the well-known example. Writing it is a diagnostic-mode operation, so the claim that nothing can
write SysCfg in Normal mode is right. iOS 18's Repair Assistant is Apple's own on-device flow for
finishing a repair, and it is the phone doing the writing, not a host tool.

**What a Normal-mode read can say, and this program already does say.** The component serials are
readable, and the authentication result of some components is readable as a raw property on the
component's own node: the display node carries `auth-passed` / `AuthPassed` /
`PrimaryAuthPassed` (mogul-display, roswell, babbage, and the I2C relay on older phones), and the
battery carries `TrustedBatteryEnabled` / `TrustedBatteryAuthPass`. Those are evidence that a
handshake happened, not a verdict about the part, and this program prints them as the raw flag
with that sentence attached.

**What the log families do not carry.** `idevicesyslog` and the analytics collected by
`idevicecrashreport` are diagnostic streams: a sysdiagnose contains an IORegistry dump, so a
component serial can be found in it, but no part-verification verdict is written to them. A
technician reading "unknown part" out of a log that never said it would be the worst outcome this
program could produce, and no such sentence is produced here.

## What this branch adds to the program

Read from the one global answer, so no extra call per key:

| field | key | row on the device page | compared by the record |
| --- | --- | --- | --- |
| `udid` | UniqueDeviceID | UDID | yes |
| `die_id` | DieID | DieID | yes |
| `mlb_serial` | MLBSerialNumber (and the lockdown cache) | Серийный номер платы | yes |
| `wifi_serial` | WirelessBoardSerialNumber | Серийный номер Wi-Fi | yes |
| `battery_serial` | the battery entry's `Serial` | Серийный номер аккумулятора | yes |
| `baseband_serial` | BasebandSerialNumber | Серийный номер модема | yes |
| `iboot` | FirmwareVersion | Версия iBoot | yes |
| `hardware_platform` | HardwarePlatform | Платформа процессора | no, a chip family does not change |

Two sentences on the device page were wrong and are fixed with them: the board serial said the
value is not on the phone after MobileGestalt closed (the phone prints it itself), and the Wi-Fi
serial said the same about a value the phone prints as `WirelessBoardSerialNumber`.

The battery's serial is the one field of the four he named that is not in the identity answer:
it comes from the battery read (`ioregentry AppleSmartBattery`, `Serial`), so it is carried into
the same fields before the record compares them.

### The mode gate

Recovery and DFU have no lockdown, so not one row of this page can be answered there. The page
keeps every row and its label and says, per row, that the request is not available in the current
mode - the same sentence the baseband card uses for a row it cannot measure in the mode the phone
is in. It never says a value is missing, and it never asks the phone: `details_page` returns the
mode page before `ideviceinfo` is spawned. The record does the same: a comparison is a comparison
of Normal-mode readings, so a phone in DFU is told the mode instead of being read and found
empty.

### The charger's numbers

`AdapterDetails` lives inside the battery entry while a charger is connected. `gauge.parse` now
reads `Watts`, `Current`, `Voltage` and `FamilyCode` from that dictionary only - a `Voltage` at
the entry's top level is the phone's, not the charger's - and `power.brief` carries them as
`adapter`, with `present: False` when the phone is on battery. That is a state, not a missing
number. The charging card's two extra lines are not drawn yet: that is a `ui.html` change, and
this sandbox has no browser to verify a page with, so it is left for a pass that can run the UI
tests.

Still not read, with the reason:

* `FusingStatus`, `DeviceColor`, `BrickState`, `TimeIntervalSince1970`, the baseband hashes - real
  keys, none of which a repair bench compares against a second visit;
* `EthernetAddress` - the Wi-Fi address plus one;
* anything behind `com.apple.PurpleBuddy` - the setup state is a state of the phone, not an
  identity, and it belongs to the restore page.

## The ECID, one bit apart

On the bench phone this was found on, the two modes print the same chip differently:

| read | value | as a number |
| --- | --- | --- |
| `ideviceinfo`, Normal mode (`UniqueChipID`) | 3467052660555806 | 0x000C51441A40001E |
| `irecovery`, Recovery mode (`ECID`) | 0x000E51441A40001E | 4030002613977118 |

The difference is exactly 0x2000000000000, which is bit 49. All 48 bits below it are identical.
Two chips cannot share 48 bits, so this is one chip and one bit - and the record must not read
it as a board swap.

What the code does with it:

* the record compares ECIDs as numbers in the form each was printed in (decimal from
  `ideviceinfo`, hex from `irecovery`), and two values that differ only in bit 49 are the same
  chip: no change, no banner;
* when a Recovery read printed the same serial, its ECID is the one the record keeps, because it
  is the bootrom's own word, and the Normal-mode form stays beside it in `ecid_seen` with the
  read that produced each;
* every other difference is still a change, and a serial match with an ECID that differs by more
  than that bit still raises the banner;
* the recovery card carries both values with their sources, so a masked bit and a swapped board
  can be told apart by looking rather than by guessing.

**The cause is not established.** "iOS masks bit 49 in the lockdown answer" is one reading of
the evidence and it is not proven; another is that the Normal-mode reader takes a different field
than the one it names. The cross-check row exists so the next phone that shows this settles which
it is. Nothing in the app prints a cause for the difference.

## Which record a read belongs to

The record used to be keyed by the serial number, and that is exactly the case it could not
show: a phone whose serial was rewritten arrived as a new record instead of as a change. The
match is now two-step, and both steps are needed because each one alone loses the other case.

* **The ECID first.** It is etched in the silicon and never repeats, so a phone whose serial was
  rewritten - a SysCfg edit, an unlink - is still the same phone. The comparison then shows the
  serial and the wireless module's serial as the change.
* **The serial second.** A board swap carries the NAND, and the serial with it, onto a different
  chip, so the ECID is new and the serial is the only thread back to the record the technician
  has been keeping. The comparison then shows the ECID, DieID, the board's serial and the
  wireless module's serial as the change.
* **When the serial is what matched and the ECID it lands on is a different one**, the page says
  so above the comparison, in one neutral line: «تطابق عبر السيريال — الـ ECID مختلف عن السجل
  السابق». That is what a serial moved onto a donor board, or a duplicated serial, looks like
  from here, and this program cannot tell which of them happened - so the line states the match
  and the difference and nothing about the cause.

The dictionary key is an id and nothing more: the serial when it is free, the ECID when two
phones carry one serial and a serial key would keep only the second. Every lookup goes through
the stored fields, so a record file written by 1.27.0 - keyed by the bare serial, with no matcher
behind it - is read without loss: nothing is migrated, no record is moved, and the next save
writes the same key it read.

## Open, and why

* **The charging card's two lines.** `AdapterDetails` is read and carried on the charging
  reading, but the card itself draws four numbers and has no rows for the charger's. Drawing
  them is a `ui.html` change, and it needs a machine that can run the page tests; it is not
  lost, it is one small edit away.
* **`com.apple.mobile.battery` on the newest builds.** The six keys are documented from a dump
  and from the capability matrix; whether a build adds a seventh is not something any source
  read here settles, and a key that does not come back is reported as the source answering
  without it, never as a part that is missing.

## Sources

* `tools/ideviceinfo.c` and `tools/idevicediagnostics.c` in libimobiledevice (the `-x` flag, the
  domain list, `ioreg [PLANE]` against `ioregentry [KEY]`).
* libimobiledevice issues 660 (AppleSmartBattery from iPhone 8), 823 (AppleARMPMUCharger silent on
  iOS 13), 1095 (battery health), 1301 (parts and service history), 1645 (ioregentry node names).
* Dumps printed by phones: libimobiledevice.org's own `ideviceinfo -s` example (iOS 12.4);
  crifan's `ideviceinfo` page (iPhone9,1, iOS 13.3.1); the xojo forum thread (iPhone 5, iOS 10.3);
  BlackRa1n's `lastdevice.txt` (iPhone8,2, iOS 15.7.1); libideviceactivation issue 37.
* stackoverflow 63248185 - the six keys of `com.apple.mobile.battery`.
* pymobiledevice3 issue 794 - a real `com.apple.PurpleBuddy` answer from iOS 17.0.
* Apple support 102658 - Parts and Service History, and where Apple says it is kept.
* The iPhone Wiki, SysCfg - the partition, its keys, and the Diags image that writes it.
