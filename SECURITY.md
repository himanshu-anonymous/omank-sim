# Security Policy

## Reporting a vulnerability

Please do not open a public issue. Report it privately through [GitHub security advisories](https://github.com/himanshu-anonymous/omank-sim/security/advisories/new).

Include the affected version or commit, the steps to reproduce, and the impact you expect. This is a volunteer project, so response times are best effort.

## Supported versions

Only the latest commit on `main` receives security fixes.

## Verifying downloads

Release images are signed, and release files carry build attestations. See [verifying a release](./docs/development/releasing.md#verifying-a-release).

## Deployment assumptions

The API has no authentication and is designed for one trusted user on one machine. Reaching it over a network you exposed is expected behaviour, not a vulnerability. See the [security model](./architecture.md#10-security-model).
