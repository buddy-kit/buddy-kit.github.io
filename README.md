# Buddy Kit website

The organization homepage at https://buddy-kit.github.io/ is deployed by GitHub Actions. Site source and the shared Rust/egui demonstration live in [buddy](https://github.com/buddy-kit/buddy); the Games catalog comes from published releases. No separate servers or secrets are required.

The canonical client catalog is **https://buddy-kit.github.io/index.json**. This root site's Pages workflow refreshes every 30 minutes and on manual dispatch. Plugin release automation may optionally dispatch this workflow immediately using a fine-grained token scoped to `buddy-kit/buddy-kit.github.io` with **Actions: write**. No token is required for the scheduled refresh. The legacy project Pages path remains readable for older Buddy binaries.

The Pages workflow publishes matching signed FreeBSD 15 amd64 and arm64
repositories from Buddy preview assets. Only the newest complete pair supplies
catalogs. The All directories retain downloads for the three latest complete
versions, ordered numerically. A partially uploaded pair never replaces the
previous preview. Installation instructions and public keys live in Buddy/site/freebsd.
