# Real panic reports

Two `.ips` files a technician sent from his own bench on 16 December 2026. They are here
because they are the first real Apple reports this program was run against, and the sample that
shipped with it before (`tests/panic-full-ios11.ips`) has a shape no phone writes: its kext
block sits at column 0, and the iOS read path never set the state the page asks for. Both bugs
survived every fixture until these two files arrived.

- `panic-full-2026-10-11-032433.0002-b4fa4618.ips` — iPhone12,1, iOS 18.3.2 (22D82), kernel
  lock assertion (`Gate used is invalid ... @locks.c:2022`). Carries a 302 KB stackshot and a
  full `binaryImages` list.
- `panic-full-2026-06-23-210037.0002-38238ee9.ips` — iPhone17,1, iOS 18.1 (22B83), SMC panic
  (`SMC PANIC - ASSERT: target/d93/target.cpp:195`).

Neither carries a serial number, ECID, IMEI or UDID: both were checked before they were added,
and the only identifiers in them are the incident UUID and the fileset kernelcache UUID, which
belong to the firmware and the report rather than to the phone.

Nothing here is edited. A fixture that has been reshaped tests the shape we edited it into.
