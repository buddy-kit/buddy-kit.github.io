import io
import json
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch

from freebsd import ARCHES, check_size, select, stage, unpack


def release(tag, arches=ARCHES, **fields):
    assets = [dict(name=f"buddy-freebsd-15-{arch}.tar.gz", state="uploaded")
              for arch in arches]
    return dict(tag_name=tag, draft=False, prerelease="-rc" in tag, assets=assets) | fields


def archive(files):
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w:gz") as tgz:
        for name, body in files.items():
            entry = tarfile.TarInfo(name)
            entry.size = len(body)
            tgz.addfile(entry, io.BytesIO(body))
    stream.seek(0)
    return stream


def bundle(arch, core, plugin=None, payload=b"pkg"):
    packages = {"buddy-server": core}
    if plugin:
        packages["buddy-server-ravenswatch"] = plugin
    files, rows = {"meta.conf": core.encode()}, []
    for name, ver in packages.items():
        path = f"All/{name}-{ver}.pkg"
        files[path] = payload
        rows.append(dict(name=name, version=ver, path=path, pkgsize=len(payload),
                         abi=f"FreeBSD:15:{ARCHES[arch]}"))
    for name, member, body in [
        ("data", "data", json.dumps({"packages": rows})),
        ("packagesite", "packagesite.yaml", "\n".join(map(json.dumps, rows))),
    ]:
        files[name + ".pkg"] = archive({"signature": b"test", member: body.encode()}).getvalue()
    return archive(files).getvalue()


def pair(patch, rc=0, plugin=None, payload=b"pkg"):
    core = f"1.0.{patch}" + (f".r{rc}" if rc else "")
    return (1, 0, patch, rc), {a: bundle(a, core, plugin, payload) for a in ARCHES}


class Publishing(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def publish(self, *versions):
        stage(versions, self.root, lambda blob, fp: fp.write(blob))

    def test_numeric_order_and_incomplete_upload(self):
        rows = [release(f"v0.4.2-rc{i}") for i in range(1, 11)]
        rows += [release("v0.4.3", ["amd64"]), release("v0.4.4", draft=True),
                 release("v0.4.5-rc1", prerelease=False), release("v0.4.6", prerelease=True)]
        self.assertEqual([v for v, _ in select(rows)], [(0, 4, 2, 10)])

    def test_release_expires_older_previews(self):
        rows = [release(f"v1.0.{i}") for i in range(5)]
        rows += [release("v1.0.4-rc1"), release("v1.0.3-rc5"), release("v1.0.5-rc1")]
        self.assertEqual([v[2:] for v, _ in select(rows)], [(5, 1), (4, 0), (3, 0), (2, 0)])
        rows.append(release("v1.0.5"))
        self.assertEqual([v[2:] for v, _ in select(rows)], [(5, 0), (4, 0), (3, 0)])

    def test_split_upgrade_and_cleanup(self):
        self.publish(pair(1, 3))
        self.publish(pair(2, 4, "0.9.0.r3"), pair(1, plugin="0.8.0"), pair(0))
        for arch in ARCHES:
            root = self.root / arch
            self.assertEqual((root / "meta.conf").read_bytes(), b"1.0.2.r4")
            self.assertEqual({p.name for p in (root / "All").iterdir()}, {
                "buddy-server-1.0.2.r4.pkg", "buddy-server-ravenswatch-0.9.0.r3.pkg",
                "buddy-server-1.0.1.pkg", "buddy-server-ravenswatch-0.8.0.pkg",
                "buddy-server-1.0.0.pkg"})
        self.publish(pair(2, plugin="0.9.0"), pair(1, plugin="0.8.0"))
        self.assertFalse(list(self.root.rglob("*.r*.pkg")))

    def test_active_catalog_wins_on_repeated_plugin(self):
        self.publish(pair(2, 1, "0.8.0", b"new"), pair(1, plugin="0.8.0", payload=b"old"))
        path = self.root / "amd64/All/buddy-server-ravenswatch-0.8.0.pkg"
        self.assertEqual(path.read_bytes(), b"new")

    def test_reject_inconsistent_bundles_before_replacing_catalog(self):
        self.publish(pair(1))
        version, assets = pair(2)
        for bad in [bundle("arm64", "1.0.2", "0.8.0"), bundle("arm64", "1.0.3"),
                    bundle("amd64", "1.0.2"), bundle("arm64", "1.0.2", "0.9.0.r1")]:
            with self.assertRaises(ValueError):
                self.publish((version, assets | {"arm64": bad}))
        self.assertEqual((self.root / "amd64/meta.conf").read_bytes(), b"1.0.1")

    def test_reject_escape_and_incomplete_catalog(self):
        for name in ["All/../x.pkg", "All/buddy-server-1.0.1.pkg"]:
            with self.assertRaises(ValueError):
                unpack(archive({name: b"bad"}), self.root / name.split("/")[-1])

    @patch.dict("os.environ", {}, clear=True)
    @patch("builtins.print", lambda *args: None)
    @patch("freebsd.SITE_LIMIT", 4)
    def test_budget_counts_non_package_assets(self):
        (self.root / "demo.wasm").write_bytes(b"demo")
        check_size(self.root)
        (self.root / "index.html").write_bytes(b"x")
        with self.assertRaises(ValueError):
            check_size(self.root)
