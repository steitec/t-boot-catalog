import hashlib
import unittest

from update_catalog import app_image, app_offset, find_release, version_key


def image(chip=9, desc=b"\x32\x54\xcd\xab"):
    seg = desc + bytes(28)
    head = bytearray(24)
    head[0], head[1], head[12], head[23] = 0xE9, 1, chip, 1
    body = bytes(head) + bytes(4) + len(seg).to_bytes(4, "little") + seg
    checksum = 0xEF
    for b in seg:
        checksum ^= b
    body += bytes(15 - len(body) % 16) + bytes([checksum])
    return body + hashlib.sha256(body).digest()


def release(tag, pre=False, assets=("fw.bin",), date="2026-01-01"):
    return {"tag_name": tag, "draft": False, "prerelease": pre, "published_at": date,
            "assets": [{"name": n} for n in assets]}


class Test(unittest.TestCase):
    def test_version_order(self):
        for low, high in [("4.41a", "4.41a.12.20"), ("4.41a.12.20", "4.42a"), ("0.1.0-alpha.7", "0.1.0-alpha.10"),
                          ("0.1.0-alpha.7", "0.1.0"), ("1.17", "1.17.1"), ("1.9", "1.10"),
                          ("beta_109", "beta_112"), ("beta_112", "v1.0"), ("2.7.27", "2.8.3")]:
            self.assertLess(version_key(low), version_key(high), (low, high))

    def test_release_choice(self):
        src = {"tag": "v(.+)", "asset": r"fw\.bin"}
        rel = [release("v4", assets=()), release("v3", pre=True), release("other-9"), release("v2"), release("v1")]
        self.assertEqual(find_release(rel, src)[0], "2")
        self.assertEqual(find_release(rel, dict(src, prerelease=True))[0], "3")
        self.assertEqual(find_release(rel, src, "1")[0], "1")
        self.assertIsNone(find_release([], src))

    def test_only_newer(self):
        src = {"tag": "v(.+)", "asset": r"fw\.bin"}
        rel = [release("v0.9.16", date="2026-11-14"), release("v8", date="2026-01-15")]
        self.assertIsNone(find_release(rel, src, newer_than="0.9.16"))
        rel.append(release("v0.9.17", date="2026-12-01"))
        self.assertEqual(find_release(rel, src, newer_than="0.9.16")[0], "0.9.17")
        rel.append(release("v0.9.15.1", date="2026-12-02"))  # fix for an old version
        self.assertEqual(find_release(rel, src, newer_than="0.9.16")[0], "0.9.17")

    def test_merged_image(self):
        app = image()
        merged = bytearray(b"\xff" * 0x10000) + app
        self.assertEqual(app_offset(app), 0)
        merged[0x8000:0x8002] = b"\xaa\x50"
        self.assertEqual(app_offset(merged), 0x10000)

    def test_image(self):
        good = image()
        self.assertEqual(app_image(good + b"\xff" * 100), good)
        broken = bytearray(good)
        broken[40] ^= 1
        for bad in (b"", b"<html>" * 10, bytes(broken), good[:50], image(chip=0), image(desc=b"abcd")):
            with self.assertRaises(ValueError):
                app_image(bad)


if __name__ == "__main__":
    unittest.main()
