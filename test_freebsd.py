import io
from pathlib import Path
import tarfile
import tempfile
import unittest
from freebsd import ARCHES, publish, select


class Previews(unittest.TestCase):
    def test_numeric_order_and_incomplete_upload(self):
        pair = [{"name": f"buddy-freebsd-15-{a}.tar.gz", "state": "uploaded"} for a in ARCHES]
        rows = [dict(tag_name=f"v0.4.2-rc{i}", draft=i == 9, prerelease=True,
                     assets=pair if i != 11 else pair[:1]) for i in range(1, 12)]
        rows.append(dict(tag_name="v1.0.0", draft=False, prerelease=False, assets=pair))
        self.assertEqual([v[-1] for v, _ in select(rows)], [10, 8, 7])

    def test_extract_from_download_stream(self):
        names = ["All/buddy-server-0.4.2.r3.pkg", "meta.conf", "data.pkg", "packagesite.pkg"]
        with tempfile.TemporaryFile() as archive, tempfile.TemporaryDirectory() as dest:
            with tarfile.open(fileobj=archive, mode="w:gz") as tgz:
                for name in names + ["unlisted"]:
                    info = tarfile.TarInfo(name)
                    info.size = 3
                    tgz.addfile(info, io.BytesIO(b"pkg"))
            archive.seek(0)
            publish(archive, Path(dest), (0, 4, 2, 3), True)
            for name in names:
                self.assertEqual((Path(dest) / name).read_bytes(), b"pkg")
            self.assertFalse((Path(dest) / "unlisted").exists())
