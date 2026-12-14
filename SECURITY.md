# Security and privacy reports

Report suspected unsafe restore behavior, accidental data exposure, or integrity failures without uploading private data. If GitHub private vulnerability reporting is enabled, use the repository Security tab. Otherwise open an issue requesting a private contact channel without including exploit or personal details. Stop using the affected operation until it has been investigated. Only the author's official release assets should be treated as official builds.

## Verifying a release

Every release publishes two files besides the builds: `SHA256SUMS.txt`, which
names the SHA-256 of each asset, and `SHA256SUMS.txt.minisig`, the minisign
signature over that file. The signature is Ed25519 in minisign's prehashed
(`ED`) form and is made with the release key whose public half is
[`hd-recovery.pub`](hd-recovery.pub) in this repository.

Check the signature first, then the files:

    minisign -Vm SHA256SUMS.txt -p hd-recovery.pub
    sha256sum -c SHA256SUMS.txt

`-Vm` verifies the signature and prints the trusted comment, which carries the
version and the signing date. `sha256sum -c` then checks the downloads against
the signed list. Do not run an installer whose hash is missing from that list.

The app runs the same check itself, without downloading anything: it fetches
the checksums, verifies the signature against the key built into it, and only
then compares the hash of the file you selected. It never downloads or runs an
installer on its own.

## Release keys

| role | key id | state |
| --- | --- | --- |
| primary | `C39E1E2D27E2CB19` | in use since 2026-12-14 |
| standby | `5F7ED70D472ED3C0` | in use since 2026-12-14, signs nothing yet |

Neither private key is in this repository, in any branch, in any build output,
or in any log.

The primary private key exists as the encrypted `MINISIGN_SECRET_KEY` Actions
secret of this repository, which only the publish job can read, plus one
encrypted archive in the owner's Drive.

The standby private key is deliberately **not** in CI. It exists in two places
only: the owner's password vault and one encrypted archive in the same Drive
folder as the primary backup. If it were also an Actions secret, a compromise
of the build environment would hand over both halves of the key set and the
rotation guard below would protect nothing.

What that means in practice: **a rotation cannot be performed from CI alone.**
It needs the standby private key restored from the vault, which happens with
the owner's approval, on a machine he controls. That is the intent, not a gap.

**Rotation.** A release signed with the standby key must also carry a new key
set: `hd-recovery-keys.txt` (a new primary followed by a new standby) and
`hd-recovery-keys.txt.minisig`, signed by the standby. The app verifies the new
set with the standby it already trusts and then replaces its whole key set,
never appends to it. A release signed with the primary never changes the key
set, so an old release replayed later cannot hand out new keys.

**Where rotations are announced outside the app:** the release notes of the
rotating release, and the table above in this file. A rotation that is not
announced in both places is a reason to stop and ask before installing.
