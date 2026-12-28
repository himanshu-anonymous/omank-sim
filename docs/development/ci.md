# Continuous integration

## Pull request checks

Path filters skip work an unrelated change does not need. Each area ends in one job that passes when its checks passed or were skipped.

| Status check                    | Workflow             | Covers                                            |
| ------------------------------- | -------------------- | ------------------------------------------------- |
| `Required Check repository`     | `repo-quality.yml`   | Workflow lint, documentation links, formatting    |
| `Required Check backend`        | `backend.yml`        | Hooks, mypy, unit tests, end-to-end test          |
| `Required Check library`        | `library.yml`        | Hooks, unit tests, optional GPU tests             |
| `Required Check ui`             | `ui.yml`             | API types, build, lint, unit and Playwright tests |
| `Required Check skills`         | `skills.yml`         | Agent skill layout and scans                      |
| `Required Check trainer-images` | `trainer-images.yml` | Trainer image build and smoke test                |
| `Validate PR title`             | `pr-title.yml`       | Conventional Commit title                         |

CodeQL, dependency review, secret scanning, Bandit, Semgrep, zizmor and application image builds also run on pull requests.

## Optional features

These are off by default. Turn one on by setting the repository variable to `true` under **Settings > Secrets and variables > Actions > Variables**.

| Variable               | Enables                                             | Needs first                                                      |
| ---------------------- | --------------------------------------------------- | ---------------------------------------------------------------- |
| `ENABLE_GPU_CI`        | Library integration and RoboCasa tests              | A self-hosted runner labelled `gpu`. Never runs for forks        |
| `ENABLE_IMAGE_PUBLISH` | Application and trainer images on GHCR, image scans | Nothing; images are several gigabytes each                       |
| `ENABLE_PYPI_PUBLISH`  | PyPI and TestPyPI releases                          | PyPI projects `omank` and `omank-train`, with trusted publishing |
| `ENABLE_RENOVATE`      | Renovate and scheduled npm fixes                    | `RENOVATE_APP_ID` and `RENOVATE_APP_PEM` secrets.                |

Training over SSH needs published trainer images, because the application pulls them from `ghcr.io/himanshu-anonymous` and checks that this repository signed them. If you change `trainer_image_registry` in `application/backend/src/settings.py`, change `cosign_certificate_identity_regexp` with it.

## Protecting `main` and release tags

Under **Settings > Rules > Rulesets**, choose **New ruleset > Import a ruleset** and import each file:

- [`main.json`](../../.github/rulesets/main.json): pull requests, the status checks above, squash merging, and no force pushes or deletion. Required approvals are 0 because GitHub does not let authors approve their own pull requests. Repository admins can bypass it.
- [`release-tags.json`](../../.github/rulesets/release-tags.json): nobody can move or delete an `app/v*` or `lib/v*` tag.

Under **Settings > Advanced Security**, enable private vulnerability reporting, Dependabot alerts (not automatic pull requests, whose commits would add a bot contributor), and secret scanning with push protection.

Under **Settings > General**, enable Discussions, which the issue form and docs link to.

## Copilot agents

[`.github/agents/`](../../.github/agents/) defines three agents for the repository's **Agents** tab: a reviewer and a security checker that cannot edit files, and one that writes tests. `copilot-setup-steps.yml` installs the backend dependencies before an agent starts. Using them needs a GitHub Copilot plan that includes the cloud agent. Merging an agent's pull request can add Copilot as a contributor.

## Running checks locally

```bash
prek run --all-files
python .github/scripts/docs/check_links.py $(git ls-files "*.md")
uvx --from actionlint-py==1.7.12.25 actionlint -shellcheck= -pyflakes=
```

Component test commands are in [AGENTS.md](../../AGENTS.md).
