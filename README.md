# Buddy Kit website

The organization homepage at https://buddy-kit.github.io/ is deployed by GitHub Actions. Site source and the shared Rust/egui demonstration live in [buddy](https://github.com/buddy-kit/buddy); the Games catalog comes from published releases. No separate servers or secrets are required.

The canonical client catalog is **https://buddy-kit.github.io/index.json**. This root site's Pages workflow refreshes every 30 minutes and on manual dispatch. Plugin release automation may optionally dispatch this workflow immediately using a fine-grained token scoped to `buddy-kit/buddy-kit.github.io` with **Actions: write**. No token is required for the scheduled refresh. The legacy project Pages path remains readable for older Buddy binaries.

## FreeBSD packages

Upload both native, signed `buddy-freebsd-15-{amd64,arm64}.tar.gz` bundles
to the matching Buddy GitHub release. The release tag must be `vX.Y.Z` or
`vX.Y.Z-rcN`, with the prerelease flag set only for RCs. Each archive
contains the core and its compatible, separately versioned plugins. Include
new mods as `buddy-server-<mod>` in both signed catalogs. Stable releases
must contain only stable packages. See [installation and public keys](https://buddy-kit.github.io/freebsd/).

Pages imports three complete stable releases and at most one candidate for
a newer version, ordered numerically. A final version supersedes every RC
for that version and earlier. Drafts and incomplete pairs are skipped.
Only the newest pair supplies the active pkg indexes. Its files win when
a plugin version repeats. Older downloads remain under `All/` within
these snapshots, capped at three stable versions and one RC per package
and architecture. GitHub Releases remain the long-term archive.

The publisher checks release asset digests, catalog structure, package
paths, sizes, versions and architecture parity. FreeBSD pkg verifies the
signatures using the pinned public keys on install. Signing keys stay on
the builders. The deployment fails before upload if the complete site,
including the demo, exceeds 900 MB. Run `python3 -m unittest test_freebsd`
to exercise publication locally without uploading files.
