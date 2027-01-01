"""Publish the last three complete, signed Buddy Server previews to Pages."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tarfile
import tempfile

ARCHES = ("amd64", "arm64")
CATALOG = {"data.pkg", "packagesite.pkg", "meta.conf"}


def select(releases):
    result = []
    for release in releases:
        match = re.fullmatch(r"v(\d+)\.(\d+)\.(\d+)-rc(\d+)", release["tag_name"])
        if not match or release["draft"] or not release["prerelease"]:
            continue
        files = {a["name"]: a for a in release["assets"] if a["state"] == "uploaded"}
        packages = {arch: files.get(f"buddy-freebsd-15-{arch}.tar.gz") for arch in ARCHES}
        if all(packages.values()):
            result.append((tuple(map(int, match.groups())), packages))
    return sorted(result, reverse=True)[:3]


def publish(archive, dest, version, latest):
    package = "All/buddy-server-%d.%d.%d.r%d.pkg" % version
    wanted = {package} | (CATALOG if latest else set())
    with tarfile.open(fileobj=archive, mode="r:gz") as tgz:
        for member in tgz:
            if member.name not in wanted:
                continue
            if not member.isfile() or not 0 < member.size <= 64 * 1024 * 1024:
                raise ValueError("Invalid repository file")
            path = dest / member.name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(tgz.extractfile(member).read())
            wanted.remove(member.name)
    if wanted:
        raise ValueError(f"Missing files: {wanted}")


def main():
    api = "repos/buddy-kit/buddy/releases"
    releases = json.loads(subprocess.check_output(
        ["gh", "api", "--paginate", "--slurp", api + "?per_page=100"]))
    versions = select(r for page in releases for r in page)
    root = Path("Buddy/public/freebsd")
    # Pages builds start from a clean site checkout. Never mix old catalogs.
    if not versions and (root / "amd64.pub").exists():
        print("Waiting for the first complete Buddy Server preview")
    for pos, (version, assets) in enumerate(versions):
        for arch, asset in assets.items():
            with tempfile.TemporaryFile() as tmp:
                subprocess.run(["gh", "api", f"{api}/assets/{int(asset['id'])}",
                                "-H", "Accept: application/octet-stream"], stdout=tmp, check=True)
                tmp.seek(0)
                if "sha256:" + hashlib.file_digest(tmp, "sha256").hexdigest() != asset["digest"]:
                    raise ValueError("Repository digest mismatch")
                tmp.seek(0)
                publish(tmp, root / arch, version, pos == 0)


if __name__ == "__main__":
    main()
