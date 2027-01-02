"""Mirror signed FreeBSD catalogs and a bounded set of package downloads."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
import tempfile

ARCHES = {"amd64": "amd64", "arm64": "aarch64"}
CATALOG = {"data.pkg", "packagesite.pkg", "meta.conf"}
PACKAGE = re.compile(r"(buddy-server(?:-[a-z][a-z0-9-]*)?)-(\d+\.\d+\.\d+(?:\.r\d+)?)\.pkg")
SITE_LIMIT = 900_000_000


def select(releases):
    stable, previews = [], []
    for release in releases:
        match = re.fullmatch(r"v(\d+)\.(\d+)\.(\d+)(?:-rc(\d+))?", release["tag_name"])
        if not match or release["draft"] or bool(match[4]) != release["prerelease"]:
            continue
        files = {a["name"]: a for a in release["assets"] if a["state"] == "uploaded"}
        packages = {arch: files.get(f"buddy-freebsd-15-{arch}.tar.gz") for arch in ARCHES}
        if all(packages.values()):
            version = tuple(map(int, match.groups(default="0")))
            (previews if match[4] else stable).append((version, packages))
    stable.sort(reverse=True, key=lambda row: row[0])
    previews.sort(reverse=True, key=lambda row: row[0])
    if previews and (not stable or previews[0][0][:3] > stable[0][0][:3]):
        return previews[:1] + stable[:3]
    return stable[:3]


def catalog(path, member):
    # pkg uses zstd tar files. Read only the metadata, never unpack paths.
    names = subprocess.check_output(["tar", "-tf", path], text=True).splitlines()
    if sorted(names) != sorted(["signature", member]):
        raise ValueError(f"Expected a signed {member} catalog")
    return subprocess.check_output(["tar", "-xOf", path, member])


def validate(directory, arch, version):
    data = json.loads(catalog(directory / "data.pkg", "data"))["packages"]
    rows = [json.loads(line) for line in
            catalog(directory / "packagesite.pkg", "packagesite.yaml").splitlines()]
    if data != rows or not rows:
        raise ValueError("Inconsistent package catalogs")
    result = {}
    for row in rows:
        name, ver = row["name"], row["version"]
        filename = f"{name}-{ver}.pkg"
        if (not PACKAGE.fullmatch(filename) or name in result
                or row["abi"] != f"FreeBSD:15:{ARCHES[arch]}"
                or row["path"] != f"All/{filename}"
                or row.get("repopath", row["path"]) != row["path"]
                or (not version[3] and ".r" in ver)
                or (directory / row["path"]).stat().st_size != row["pkgsize"]):
            raise ValueError(f"Invalid package metadata for {filename}")
        result[name] = ver
    core = "%d.%d.%d" % version[:3] + (f".r{version[3]}" if version[3] else "")
    if result.get("buddy-server") != core:
        raise ValueError("Server package does not match release tag")
    return result


def unpack(archive, directory):
    directory.mkdir()
    (directory / "All").mkdir()
    with tarfile.open(fileobj=archive, mode="r:gz") as tgz:
        for member in tgz:
            if member.isdir() and member.name == "All":
                continue
            if (member.name not in CATALOG and not
                    (member.name.startswith("All/") and PACKAGE.fullmatch(member.name[4:]))):
                raise ValueError("Unexpected repository path")
            if not member.isfile() or not 0 < member.size <= 64 * 1024 * 1024:
                raise ValueError("Invalid repository file")
            with (directory / member.name).open("xb") as target:
                shutil.copyfileobj(tgz.extractfile(member), target)
    if not all((directory / f).is_file() for f in CATALOG):
        raise ValueError("Incomplete repository")


def download(asset, tmp):
    api = f"repos/buddy-kit/buddy/releases/assets/{int(asset['id'])}"
    subprocess.run(["gh", "api", api, "-H", "Accept: application/octet-stream"],
                   stdout=tmp, check=True)
    tmp.seek(0)
    if "sha256:" + hashlib.file_digest(tmp, "sha256").hexdigest() != asset["digest"]:
        raise ValueError("Repository digest mismatch")


def stage(versions, root, fetch=download):
    if not versions:
        raise ValueError("No complete FreeBSD release available")
    # Build fresh directories so superseded RCs disappear even on a reused workspace.
    with tempfile.TemporaryDirectory(dir=root) as work:
        output = Path(work) / "output"
        retained = {}
        for arch in ARCHES:
            (output / arch / "All").mkdir(parents=True)
        for pos, (version, assets) in enumerate(versions):
            pair = {}
            for arch in ARCHES:
                source = Path(work) / f"{pos}-{arch}"
                with tempfile.TemporaryFile() as tmp:
                    fetch(assets[arch], tmp)
                    tmp.seek(0)
                    unpack(tmp, source)
                pair[arch] = validate(source, arch, version)
            if pair["amd64"] != pair["arm64"]:
                raise ValueError("Package versions differ between architectures")
            for name, ver in pair["amd64"].items():
                is_rc = ".r" in ver
                seen = retained.setdefault((name, is_rc), set())
                if ver in seen or len(seen) >= (1 if is_rc else 3):
                    continue
                seen.add(ver)
                for arch in ARCHES:
                    path = Path("All") / f"{name}-{ver}.pkg"
                    (Path(work) / f"{pos}-{arch}" / path).rename(output / arch / path)
            if pos == 0:
                for arch in ARCHES:
                    for filename in CATALOG:
                        (Path(work) / f"{pos}-{arch}" / filename).rename(output / arch / filename)
        for arch in ARCHES:
            if (root / arch).exists():
                shutil.rmtree(root / arch)
            (output / arch).rename(root / arch)


def check_size(root):
    total = 0
    if not root.is_dir():
        raise ValueError("Missing Pages site")
    for path in root.rglob("*"):
        if path.is_symlink():
            raise ValueError("Unexpected symlink in Pages output")
        if path.is_file():
            total += path.stat().st_size
    report = f"Pages site including FreeBSD packages: {total:,} of {SITE_LIMIT:,} bytes"
    print(report)
    if summary := os.getenv("GITHUB_STEP_SUMMARY"):
        with open(summary, "a") as out:
            print(report, file=out)
    if total > SITE_LIMIT:
        raise ValueError("Pages site exceeds size budget")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check-size", type=Path)
    args = parser.parse_args()
    if args.check_size:
        return check_size(args.check_size)
    releases = json.loads(subprocess.check_output([
        "gh", "api", "--paginate", "--slurp", "repos/buddy-kit/buddy/releases?per_page=100"]))
    stage(select(r for page in releases for r in page), Path("Buddy/public/freebsd"))


if __name__ == "__main__":
    main()
