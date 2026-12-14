# Part serials: what answers on which iOS, and where each claim comes from

Read on 2026-12-14. Every row names its source. Where the sources disagree, or are
silent, the row says so instead of choosing a side. Nothing here is inferred from the
model number or from the pattern of a key name.

## What the page asks

One request, no jailbreak, nothing written to the phone:

    idevicediagnostics -u <UDID> mobilegestalt <keys>

That is the `MobileGestalt` request on `com.apple.mobile.diagnostics_relay`, the relay
libimobiledevice and every other third-party tool speaks. The phone answers with the keys
it chooses to answer; a key that comes back empty is reported as "the phone did not
report it", never as a missing part.

## Version windows

| iOS | What the page gets | Mechanism | Source |
| --- | --- | --- | --- |
| 17.4 and later | nothing. The relay answers `Status: MobileGestaltDeprecated` to every key, including keys that answered on 17.3 | MobileGestalt, refused by the phone | libimobiledevice issue 1542, opened 2024-03-13 and still open with no workaround: https://github.com/libimobiledevice/libimobiledevice/issues/1542 ; issue 1545 shows the raw plist: https://github.com/libimobiledevice/libimobiledevice/issues/1545 ; pymobiledevice3 CLI docs: "Print MobileGestalt values (not available on iOS 17.4+)": https://doronz88.github.io/pymobiledevice3/latest/cli/diagnostics/ ; Netimobiledevice raises "Failed to query MobileGestalt; deprecated as of iOS >= 17.4" (October 2026): https://github.com/artehe/Netimobiledevice/issues/169 |
| 17.0 to 17.3 | the MobileGestalt serial keys the phone has | MobileGestalt | Every report of the break is dated at 17.4 and none of them describes a failure on 17.3 or earlier. The break is also visible in the source: pymobiledevice3 logs "MobileGestalt deprecated (iOS >= 17.4)" |
| 16 and earlier | the same keys, and this is the range the page is written for | MobileGestalt | No source found that documents a change before 17.4. The IORegistry routes that older tools used had already closed: querying IORegistry by plane stopped working at iOS 9.1 (libimobiledevice commit adding `ioregentry`: "Starting with iOS 9.1, querying IORegistry by plane stopped working"), and `IODeviceTree` came back empty later (issue 1255: https://github.com/libimobiledevice/libimobiledevice/issues/1255). The battery node older tools read, `AppleARMPMUCharger`, stopped answering around iOS 12 (issues 570, 660, 823). This page does not use either route |
| 15.2 and later | not a route for us: the phone shows its own verdict in Settings, General, About, Parts and Service History, as Genuine, Unknown, Used or Unverified | Apple's own screen, read by the user, not by us | https://support.apple.com/en-us/102658 |

## The keys the page asks

Fourteen keys. "Listed by" says which public source names the key at all; the Apple Wiki
list is incomplete and says so at the top of the page, so a key missing from it is not
evidence that the key does not exist.

| Key | What it is | iOS introduced | Listed by | Protected key |
| --- | --- | --- | --- | --- |
| BatterySerialNumber | battery | 12.0 | Apple Wiki list, apple-knowledge, protected-key list | yes |
| PanelSerialNumber | display panel | not stated | apple-knowledge, protected-key list | yes |
| RawPanelSerialNumber | display panel, raw form | not stated | apple-knowledge, protected-key list | yes |
| ScreenSerialNumber | display assembly | not stated | protected-key list only | yes |
| CoverglassSerialNumber | cover glass | 11.0 | Apple Wiki list, apple-knowledge, protected-key list | yes |
| FrontFacingCameraModuleSerialNumber | front camera | 11.3 | Apple Wiki list, apple-knowledge, protected-key list | yes |
| RearFacingCameraModuleSerialNumber | rear camera | not stated | apple-knowledge, protected-key list | yes |
| RearFacingTelephotoCameraModuleSerialNumber | rear telephoto camera | not stated | apple-knowledge, protected-key list | yes |
| RearFacingSuperWideCameraModuleSerialNumber | rear ultra-wide camera | not stated | protected-key list only | yes |
| FrontFacingIRCameraModuleSerialNumber | Face ID IR camera | 12.0 | Apple Wiki list, apple-knowledge, protected-key list | yes |
| FrontFacingIRStructuredLightProjectorModuleSerialNumber | Face ID dot projector | 12.0 | Apple Wiki list, protected-key list | yes |
| MesaSerialNumber | Mesa module | not stated | apple-knowledge, protected-key list | yes |
| JasperSerialNumber | Jasper module | not stated | protected-key list only | yes |
| MLBSerialNumber | logic board | not stated | apple-knowledge, protected-key list | yes |

Sources for the table above:

- Apple Wiki list of MobileGestalt keys, which carries an "iOS introduced" column and a
  banner saying it still needs descriptions and versions filled in:
  https://theapplewiki.com/wiki/List_of_MobileGestalt_keys
- apple-knowledge `_data/mobile_gestalt.yaml`, a machine-readable key list:
  https://github.com/hack-different/apple-knowledge/blob/main/_data/mobile_gestalt.yaml
- The protected-key list, the keys iOS grants only under
  `com.apple.private.MobileGestalt.AllowedProtectedKeys`, which is why every serial key in
  this table is gated: https://gist.github.com/dlevi309/f858012ac73651400a4057f9991ecaef

Every serial key the page asks is a protected key. That does not stop the relay answering
on the versions in the table above, but it is the mechanism behind a phone that names one
part and withholds another.

## What no source tells us, and therefore what the page does not claim

- **No public source says which parts answer on which model.** A phone without a
  telephoto camera cannot report a telephoto serial; a phone without Face ID cannot report
  the IR keys. The page therefore shows what came back and says plainly what did not,
  rather than predicting a list from the model.
- **No public source says when a given part went silent within the working range.** The
  only dated boundary the sources agree on is 17.4, where the whole relay stops.
- **Two key names were corrected on 2026-12-14.** The code used to ask for
  `RearFacingCameraSuperWideSerialNumber` and `RearFacingCameraTelephotoSerialNumber`.
  Both public lists spell them the other way round, and the phone answers to the
  published spelling only, so a telephoto or ultra-wide serial could never have appeared
  even on a phone that reports one. The code now asks for
  `RearFacingSuperWideCameraModuleSerialNumber` and
  `RearFacingTelephotoCameraModuleSerialNumber`, and a test pins both spellings so the
  next edit cannot quietly drift back.
