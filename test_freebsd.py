import unittest
from freebsd import ARCHES, select


class Previews(unittest.TestCase):
    def test_numeric_order_and_incomplete_upload(self):
        pair = [{"name": f"buddy-freebsd-15-{a}.tar.gz", "state": "uploaded"} for a in ARCHES]
        rows = [dict(tag_name=f"v0.4.2-rc{i}", draft=i == 9, prerelease=True,
                     assets=pair if i != 11 else pair[:1]) for i in range(1, 12)]
        rows.append(dict(tag_name="v1.0.0", draft=False, prerelease=False, assets=pair))
        self.assertEqual([v[-1] for v, _ in select(rows)], [10, 8, 7])
