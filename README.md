# Buddy Kit website

The organization homepage at https://buddy-kit.github.io/ is deployed by GitHub Actions. Site source and the shared Rust/egui demonstration live in [buddy](https://github.com/buddy-kit/buddy); the Games catalog comes from published releases. No separate servers or secrets are required.

The canonical client catalog is **https://buddy-kit.github.io/index.json**. This root site's Pages workflow refreshes every 30 minutes and on manual dispatch. Plugin release automation may optionally dispatch this workflow immediately using a fine-grained token scoped to `buddy-kit/buddy-kit.github.io` with **Actions: write**. No token is required for the scheduled refresh. The legacy project Pages path remains readable for older Buddy binaries.
