# Releasing

A release starts as a release candidate. Promoting it gives the same images their final version and publishes a GitHub Release.

## Before the first release

Follow [Protecting `main` and release tags](ci.md#protecting-main-and-release-tags). No secrets are needed: workflows use the token GitHub gives each run.

## Steps

1. Set the version in `application/VERSION` and merge it to `main`. Wait for the checks to pass.
2. Tag the commit as a release candidate:

   ```bash
   git tag app/v0.2.0rc1
   git push origin app/v0.2.0rc1
   ```

   `publish-rc-app.yml` checks that the tag matches `application/VERSION` and is on `main`, then builds, signs and publishes five images.

3. Try the candidate:

   ```bash
   docker run --rm -p 127.0.0.1:7860:7860 ghcr.io/himanshu-anonymous/omank-cpu:0.2.0rc1
   ```

4. Under **Actions > Promote Application RC Images > Run workflow**, enter the tag and its full commit SHA (`git rev-parse app/v0.2.0rc1`). Use the dry run first if unsure.

If a candidate has a problem, fix it on `main` and tag `rc2`. New packages on GHCR start private; after the first release, open each one from your GitHub profile's **Packages** tab and set it to public under **Package settings**.

## What a release contains

| Item                           | Protection                             |
| ------------------------------ | -------------------------------------- |
| Five images on GHCR            | Cosign signature, SBOM and provenance  |
| `omank-train` wheel and source | Checksum and GitHub build attestation  |
| Source SBOM (`.spdx.json`)     | Checksum and GitHub build attestation  |
| `SHA256SUMS`                   | GitHub build attestation               |
| Release notes                  | List the digest of each released image |

PyPI publishing is separate and off by default. See [optional features](ci.md#optional-features).

## Verifying a release

Check an image with [Cosign](https://docs.sigstore.dev/cosign/system_config/installation/):

```bash
cosign verify ghcr.io/himanshu-anonymous/omank-cpu:0.2.0 \
  --certificate-identity-regexp='^https://github\.com/himanshu-anonymous/omank-sim/\.github/workflows/.+' \
  --certificate-oidc-issuer='https://token.actions.githubusercontent.com'
```

Check a downloaded file with the [GitHub CLI](https://cli.github.com/):

```bash
gh attestation verify <file> --repo himanshu-anonymous/omank-sim
sha256sum --check --ignore-missing SHA256SUMS
```
