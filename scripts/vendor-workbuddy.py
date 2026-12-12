"""Rebuild the offline browser bundle from the pinned official npm tarball."""
import hashlib
from pathlib import Path
import re
import sys
import tarfile

ROOT = Path(__file__).resolve().parent.parent
ARCHIVE_SHA256 = "40a15b75a553992b02b1ed059ccbb7ad3501bb09c061f35328dd6baf3ff5688d"


def remove_between(js, start, end):
    """Remove one known section of this exact SDK version, retaining its end marker."""
    if js.count(start) != 1:
        raise ValueError("Unexpected SDK layout")
    before, section = js.split(start)
    return before + section[section.index(end):]


def browser_bundle(archive):
    if hashlib.sha256(archive.read_bytes()).hexdigest() != ARCHIVE_SHA256:
        raise ValueError("Unexpected WorkBuddy Cloud SDK 0.1.4 archive digest")
    with tarfile.open(archive, "r:gz") as pkg:
        notices = pkg.extractfile("package/LICENSE").read().decode()
        js = pkg.extractfile("package/lib/index.global.js").read().decode()

    # PS5 uses OAuth/PKCE in a browser. Remove the WeChat-only platform adapter,
    # its login route, constructor hook and callback methods together.
    js = remove_between(js, 'var He="', 'function xe(r)')
    js = remove_between(js, 'loginWorkBuddyMiniProgram:', 'signOut:"/v1/user/signout"')
    js = remove_between(js, 'workBuddyMiniProgram;', 'workBuddyExchanges=')
    js = remove_between(js, ',s.workBuddyMiniProgram&&', '}async getAccessToken()')
    js = remove_between(js, 'async signInWithWorkBuddyMiniProgram(', 'async signInWithPassword(')
    js = remove_between(js, ',workBuddyMiniProgram:t.workBuddyMiniProgram', '});let s=we(')
    if re.search(r'miniprogram|wx[0-9a-f]{16}', js, re.I):
        raise ValueError("Mini Program code remains in the browser bundle")
    header = "/*! @tencent-ai/workbuddy-cloud-sdk 0.1.4, browser only (scripts/vendor-workbuddy.py)\n"
    return (header + notices + "*/\n" + js).encode()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python3 scripts/vendor-workbuddy.py workbuddy-cloud-sdk-0.1.4.tgz")
    bundle = browser_bundle(Path(sys.argv[1]))
    (ROOT / "web/workbuddy-sdk.js").write_bytes(bundle)
    print(hashlib.sha256(bundle).hexdigest(), " web/workbuddy-sdk.js")
