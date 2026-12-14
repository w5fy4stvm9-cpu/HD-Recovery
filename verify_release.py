"""Verify a published SHA256SUMS.txt against the key embedded in this build.

Used by CI after signing, and usable by hand on a release someone downloaded:

    python verify_release.py release/SHA256SUMS.txt
    python verify_release.py release/SHA256SUMS.txt release/SHA256SUMS.txt.minisig

Exit code 0 means the file is signed by a key this build trusts. Anything else
prints the reason and exits non-zero. --require-key-set additionally fails when
the embedded key set has no standby, which is what the publish job checks.
"""

import sys
from pathlib import Path

import minisign
import signing


def main(argv):
    want_keys = "--require-key-set" in argv
    args = [a for a in argv if not a.startswith("--")]
    if not args:
        print(__doc__.strip())
        return 2
    path = Path(args[0])
    signature_path = Path(args[1]) if len(args) > 1 else Path(str(path) + ".minisig")
    key_set = signing.embedded_key_set()
    if want_keys:
        signing.require_complete_key_set(key_set)
    try:
        signature = minisign.Signature.from_file(signature_path)
        role, key = signing.verify_manifest(path.read_bytes(), signature, key_set,
                                            subject=str(path))
    except (minisign.MinisignError, signing.SigningError, OSError) as exc:
        print("NOT VERIFIED: %s" % exc)
        return 1
    print("verified by the %s key %s" % (role, minisign.short_id(key.key_id)))
    print("trusted comment: %s" % signature.trusted_comment)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
