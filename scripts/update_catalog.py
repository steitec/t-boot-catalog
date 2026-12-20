#!/usr/bin/env python3
"""Updates catalog.json when the upstream projects publish new versions.

sources.json says for each catalog id where to look:
  repo        GitHub project
  tag         pattern of the release tag, group 1 is the version
  asset       pattern of the file in the release (the whole name must match)
  prerelease  true: also take releases marked as pre-release
  member      the asset is a ZIP, take this file from it
  offset      the asset is a merged image, the app starts here
  file, license  name of the hosted file, license for the release notes
Images with member or offset are uploaded to a release of this repository, all others are linked.

A new version is only taken if it is higher than the one in the catalog, the download matches
GitHub's sha256, and the file is an intact ESP32-S3 app image that fits into a slot.

  scripts/update_catalog.py             update catalog.json, upload images
  scripts/update_catalog.py --dry-run   only show what would change
  scripts/update_catalog.py --verify    test the rules: rebuild the current entries, compare the sha256

Needs the GitHub CLI (gh). Exit code 1 if an entry failed; the others are still updated.
"""
import argparse
import functools
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = "steitec/t-boot-catalog"
SLOT_SIZE = 0x500000
ESP32_S3 = 9
PRE = {"pre": -1, "rc": -1, "beta": -2, "alpha": -3}


def version_key(version):
    """Sortable form: 4.41a < 4.41a.12.20, 1.0-alpha.7 < 1.0-beta < 1.0 < 1.0.1"""
    parts = re.findall(r"\d+|alpha|beta|pre|rc", version.lower())
    return tuple(int(p) if p.isdigit() else PRE[p] for p in parts) + (0,)


def app_image(data):
    """Returns the app image at the start of data without padding; ValueError if it is not usable."""
    if len(data) < 24 or data[0] != 0xE9:
        raise ValueError("not an ESP32 image")
    if int.from_bytes(data[12:14], "little") != ESP32_S3:
        raise ValueError("not built for the ESP32-S3")
    pos, checksum = 24, 0xEF
    for i in range(data[1]):
        size = int.from_bytes(data[pos + 4:pos + 8], "little")
        if pos + 8 + size > len(data):
            raise ValueError("image is cut off")
        if i == 0 and data[pos + 8:pos + 12] != b"\x32\x54\xcd\xab":
            raise ValueError("not an app image (no app description)")
        for b in data[pos + 8:pos + 8 + size]:
            checksum ^= b
        pos += 8 + size
    pos = (pos // 16 + 1) * 16
    if len(data) < pos or data[pos - 1] != checksum:
        raise ValueError("wrong image checksum")
    if data[23]:
        if hashlib.sha256(data[:pos]).digest() != data[pos:pos + 32]:
            raise ValueError("wrong image hash")
        pos += 32
    if pos > SLOT_SIZE:
        raise ValueError(f"too large for a slot ({pos} bytes)")
    return data[:pos]


def app_offset(data):
    """Start of the app: T-Boot's installer takes it from 0x10000 if the image is a merged one."""
    return 0x10000 if data[0x8000:0x8002] == b"\xaa\x50" and data[0x10000:0x10001] == b"\xe9" else 0


def find_release(releases, src, wanted=None, newer_than=None):
    """Highest version (or exactly the wanted one) that has the asset: (version, release, asset).

    With newer_than only releases that are higher than this version and were published after it.
    """
    found, since = [], ""
    if newer_than:
        since = max((r["published_at"] for r in releases if not r["draft"]
                     and (m := re.fullmatch(src["tag"], r["tag_name"])) and m.group(1) == newer_than), default="")
    for r in releases:
        m = re.fullmatch(src["tag"], r["tag_name"])
        if not m or r["draft"] or (r["prerelease"] and not src.get("prerelease")):
            continue
        assets = [a for a in r["assets"] if re.fullmatch(src["asset"], a["name"])]
        if len(assets) > 1:
            raise ValueError(f"{r['tag_name']}: several files match")
        if newer_than and (version_key(m.group(1)) <= version_key(newer_than) or r["published_at"] <= since):
            continue
        if assets and (wanted is None or m.group(1) == wanted):
            found.append((m.group(1), r, assets[0]))
    return max(found, key=lambda f: (version_key(f[0]), f[1]["published_at"]), default=None)


@functools.lru_cache(maxsize=None)
def releases_of(repo):
    out = subprocess.run(["gh", "api", f"repos/{repo}/releases?per_page=40"],
                         capture_output=True, text=True, check=True).stdout
    return json.loads(out)


downloads, locks, locks_guard = {}, {}, threading.Lock()


def download(asset):
    """Downloads an asset once, even if several entries use it, and checks GitHub's sha256."""
    url = asset["browser_download_url"]
    with locks_guard:
        lock = locks.setdefault(url, threading.Lock())
    with lock:
        if url not in downloads:
            with urllib.request.urlopen(url, timeout=60) as r:
                data = r.read()
            if asset.get("digest") and asset["digest"] != "sha256:" + hashlib.sha256(data).hexdigest():
                raise ValueError("download does not match GitHub's sha256")
            downloads[url] = data
        return downloads[url]


def build(entry, src, wanted=None):
    """Returns (new entry, release, hosted image or None), or None if there is nothing newer."""
    releases = releases_of(src["repo"])
    if not find_release(releases, src, wanted):
        raise ValueError("no matching release found, check sources.json")
    found = find_release(releases, src, wanted, None if wanted else entry["version"])
    if not found:
        return None
    version, release, asset = found
    data, name = download(asset), asset["name"]
    hosted = "member" in src or "offset" in src
    if "member" in src:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            names = [n for n in z.namelist() if re.fullmatch(src["member"], os.path.basename(n))]
            if len(names) != 1:
                raise ValueError(f"{len(names)} files in the ZIP match: {names}")
            data, name = z.read(names[0]), os.path.basename(names[0])
    data = data[src.get("offset", 0):]
    image = app_image(data[app_offset(data):])
    if hosted:
        data = image
        name = src.get("file", name).format(version=version)
        url = f"https://github.com/{REPO}/releases/download/{entry['id']}-{version}/{name}"
    else:
        url = asset["browser_download_url"]
    new = dict(entry, version=version, size=len(data), url=url,
               sha256=hashlib.sha256(data).hexdigest(),
               changelog=f"Upstream release {release['tag_name']}")
    if len(data) - app_offset(data) > SLOT_SIZE:
        raise ValueError(f"too large for a slot ({len(data)} bytes)")
    return new, release, data if hosted else None


def upload(entry, src, release, data):
    tag, name = f"{entry['id']}-{entry['version']}", os.path.basename(entry["url"])
    notes = (f"{entry['name']} {entry['version']} for the LilyGO T-Deck. App image taken unchanged from the "
             f"upstream release, without bootloader and partition table.\n\nLicense: {src['license']}\n"
             f"Source code: https://github.com/{src['repo']}/tree/{release['tag_name']}\n"
             f"Upstream release: {release['html_url']}\n\n"
             "This build is hosted by the T-Boot catalog, not by the upstream project.\n")
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, name)
        with open(path, "wb") as f:
            f.write(data)
        exists = subprocess.run(["gh", "release", "view", tag, "--repo", REPO], capture_output=True).returncode == 0
        if exists:
            cmd = ["gh", "release", "upload", tag, path, "--clobber", "--repo", REPO]
        else:
            cmd = ["gh", "release", "create", tag, path, "--repo", REPO,
                   "--title", f"{entry['name']} {entry['version']}", "--notes", notes]
        subprocess.run(cmd, check=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--verify", action="store_true")
    a = ap.parse_args()
    path = os.path.join(ROOT, "catalog.json")
    with open(path) as f:
        catalog = json.load(f)
    with open(os.path.join(ROOT, "sources.json")) as f:
        sources = json.load(f)

    def work(entry):
        try:
            src = sources.get(entry["id"])
            if not src:
                raise ValueError("no rule in sources.json")
            return build(entry, src, entry["version"] if a.verify else None)
        except Exception as e:  # one broken project must not stop the others
            return e

    entries, failed = catalog["firmwares"], False
    with ThreadPoolExecutor(6) as pool:
        results = list(pool.map(work, entries))
    for i, (entry, result) in enumerate(zip(entries, results)):
        label = f"{entry['id']} {entry['version']}"
        try:
            if isinstance(result, Exception):
                raise result
            if result is None:
                print(f"{label}: up to date")
                continue
            new, release, data = result
            if a.verify:
                if new["sha256"] != entry["sha256"]:  # the URL changes when a project is renamed
                    raise ValueError(f"rebuilt entry differs: {new['sha256']} {new['url']}")
                print(f"{label}: verified")
                continue
            if data is not None and not a.dry_run:
                upload(new, sources[entry["id"]], release, data)
            entries[i] = new
            print(f"{label} -> {new['version']}: {new['url']}")
        except Exception as e:
            failed = True
            print(f"{'::error::' if os.environ.get('GITHUB_ACTIONS') else 'ERROR '}{label}: {e}")
    if not a.dry_run and not a.verify:
        with open(path, "w") as f:
            json.dump(catalog, f, indent=2, ensure_ascii=False)
            f.write("\n")
    sys.exit(failed)


if __name__ == "__main__":
    main()
