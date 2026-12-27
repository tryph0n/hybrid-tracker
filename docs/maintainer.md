# Maintainer guide

Find the steps of a task, for the person who runs the project. For the data and
the dashboard, see the [home page](index.md).

- [Run the checks](checks.md): the commands to run before a push, the browser
  tests, a failed check, the upgrade of Mermaid or Streamlit, and the protection
  of `main`.
- [Add or change a source](add-a-source.md): the checklist of a new source, a fix of
  a mapping, a real drop of rows, a new version of Leiden or EuRepoC, newer town
  names and threat groups, the older days of Stanford, and the corrections by hand.
- [Change the app](app.md): a page, a filter, a text and its French, the data that the
  dashboard reads, and the files of the maps.
- [Change the schema or release](versions.md): a column or an allowed value, the data
  version and its tags, the changelog and the release of the project.
- [Operations](operations.md): the runbook of an alert or a red run, and the data run
  by hand.
- [Fix a failed deploy or docs build](#fix-a-failed-deploy-or-docs-build): the image,
  Render and Read the Docs.
- [Rotate a credential](#rotate-a-credential) and [Roll back](#roll-back): a new
  value for a secret, and the return to an earlier image or dataset.
- [Settings](#settings) and [Security](#security): the secrets and variables of the
  repository, the set-up of the outside services, and the security rules.

## Set up

This sets up the project for development. To run only the app, see
[Run locally](index.md#run-locally).

Install [uv](https://docs.astral.sh/uv/), and Node.js 22.13 or later for the
Mermaid check of the docs. Then run:

```bash
uv sync --locked                 # the package, dev and pipeline groups, on Python 3.13
uv sync --locked --group docs    # the same, with the tools of the docs build
uv run pre-commit install        # Ruff and file checks before each commit
```

The Git hooks need uv on the `PATH`. To run them on every file, use
`uv run pre-commit run --all-files`. The tests need no environment variable.

## Contribution rules

These rules are for the pull requests of the maintainer. Outside pull requests are
not accepted.

- Open one pull request for each feature or set of related issues.
- Write its title as a
  [Conventional Commit](https://www.conventionalcommits.org/en/v1.0.0/),
  `type(scope): description`, because it becomes the title of the squash commit.
- Write code, commits, issues and docs in English. The only French text is
  [the translation of the app](app.md#change-a-text).
- Give the reason for each new dependency in the pull request.

## Record a decision

A new service, a new storage layer, a new framework or a major version of the schema
needs a decision record. See [how to add one](decisions/index.md#add-a-record).

## Settings

In the GitHub repository settings, Secrets and variables, Actions:

| Name | Kind | Value |
|---|---|---|
| `DOCKER_IMAGE` | variable | Public Docker Hub repository, `<user>/<repository>`. The namespace must be the Docker Hub login: the job logs in with it. |
| `DOCKERHUB_TOKEN` | secret | Docker Hub access token with Repo Read & Write scope |
| `RENDER_DEPLOY_HOOK_URL` | secret | Deploy hook of the Render service (Settings, Deploy Hook). The service image must be the repository in `DOCKER_IMAGE`: Render rejects an image from another repository. |
| `EUVSDISINFO_API_URL` | secret | Address of the EUvsDisinfo server, from the provider. It starts with `https://`. Only the step "Refresh live sources" of `data.yml` reads it. Never write the value in the repository, a log or an issue. |
| `EUVSDISINFO_API_KEY` | secret | Access key of the EUvsDisinfo server, from the provider. It goes in a request header. Only the step "Refresh live sources" of `data.yml` reads it. Never write the value in the repository, a log or an issue. |
| `HEARTBEAT_URL` | secret | Ping address of the [heartbeat monitor](operations.md#alerts), an OpenStatus heartbeat with a period of 1 day and a grace of 1 day. Until it is set, the Heartbeat job is green and sends nothing. |

The Render service is a web service created from the image
`docker.io/<user>/<repository>:latest`. It runs on the free plan, with
`PORT=8501` and the health check path `/_stcore/health`. It sleeps after 15
minutes without visits. Set `DOCKER_IMAGE` and `DOCKERHUB_TOKEN`, and let one
`deploy.yml` run push the image, before you create the service. Then set
`RENDER_DEPLOY_HOOK_URL`.

The free plan has 0.1 CPU and 512 MB. Most of the memory above the data is memory
that the allocators keep after the app frees it, so the runtime stage of the
`Dockerfile` sets two environment variables (not the settings of the Render
service, so that the container of CI and a local measure run with the same
settings):

- `ARROW_DEFAULT_MEMORY_POOL=system`: Arrow takes its memory from the malloc of
  the C library, not from its own pool (mimalloc).
- `MALLOC_ARENA_MAX=2`: glibc makes at most 2 arenas, not a number that follows
  the visible CPUs. The glibc arenas then do not depend on the CPUs of the host.

At start, the app logs `start: Arrow memory pool: system`. For a value that it
does not support, Arrow logs a warning and keeps its default pool, so the image
would lose the saving with no failure. The step "Check that the container logs
the Arrow memory pool as system" of the Docker build check fails when the line
is missing or names another backend. No check reads the arena cap of glibc: it
logs no line.

The jobs of `data.yml` sign in to Hugging Face with no secret. Create the private raw store
`sam-bot/hybrid-tracker-raw` and the two public datasets first. In the settings of each one,
add a Trusted Publisher with repository `tryph0n/hybrid-tracker`,
branch `main` and workflow `data.yml`. Renaming the repository, the branch
or the workflow file breaks the trust: delete the Trusted Publisher and add it
again with the new values. A Trusted Publisher token writes to one dataset only,
so the publish job has one step per dataset, each with its own `HF_OIDC_RESOURCE`.

The docs are built on Read the Docs (project `hybrid-tracker`) from the `docs/`
folder, with `.readthedocs.yaml`. It sets `fail_on_warning`, so a warning fails
that build too. The project has pull request previews on.

The external scheduler lives outside this repository. It sends the dispatch
call of `data.yml` with `scheduled` true, at the time that
[Runs](high-level-design.md#runs) gives. Its GitHub token has the repository
permission "Actions: write" on this repository only.

## Fix a failed deploy or docs build

Read the log of the red job first. The jobs Docker image and Deploy to Render are in
`deploy.yml`:

| Failed job | Likely cause | Action |
|---|---|---|
| Docker image | A broken `Dockerfile` that the check missed, an expired token, a wrong namespace, a Docker Hub outage, an image that does not start with no network, a pushed image whose layers differ from the scanned image | For a build error, run `docker build .` locally and fix it. Else check `DOCKERHUB_TOKEN` and `DOCKER_IMAGE`, then re-run the failed `deploy.yml` run. For a failed start check, read the container log in the step. For a failed layer comparison, re-run the failed `deploy.yml` run: it builds, scans and pushes the tag again. |
| Deploy to Render | Render rejected the hook call: 404, the hook URL is old or wrong; 400, the image is not in the repository of the Render service; 409, the service is suspended or the workspace cannot deploy. Or the step "Wait for the new image to answer" failed: the app did not serve the tag of the run at `/app/static/version.txt` within 10 minutes, because the new image does not start or Render keeps the old one | 404: copy the hook from Render (Settings, Deploy Hook) and set the secret again. 400: make `DOCKER_IMAGE` the repository of the Render service. 409: resume the service. Wait failure: read the deploy logs in Render, check `PORT` and the health check path, and open the app address to see which tag it serves. Then re-run the failed `deploy.yml` run. |
| Read the Docs | A warning or error in the docs build on Read the Docs. On a pull request it shows as a failed check; for `latest`, see Builds in the Read the Docs project. | `latest` stays on the previous version. Fix the docs and push. |

A green Deploy job means that Render accepted the deploy and that the app
serves the tag of the run. When the secret is not set, the job is green and
checks nothing.

## Rotate a credential

- Docker Hub token: create a new token with Repo Read & Write scope, run
  `gh secret set DOCKERHUB_TOKEN` (it prompts for the value), then delete the
  old token.
- Heartbeat address: in the monitor, create a new heartbeat or rotate its
  address, then run `gh secret set HEARTBEAT_URL`.
- Render hook: in Render, Settings, Deploy Hook, click Regenerate Hook. The old
  URL stops working at once. Copy the new URL and run
  `gh secret set RENDER_DEPLOY_HOOK_URL`.
- EUvsDisinfo address: ask EUvsDisinfo for the new address, then run
  `gh secret set EUVSDISINFO_API_URL` (it prompts for the value).
- EUvsDisinfo key: ask EUvsDisinfo for a new key, then run
  `gh secret set EUVSDISINFO_API_KEY` (it prompts for the value).
- Token of the external scheduler: create a new token before the old one expires,
  and put it in the scheduler, not in the repository settings.

## Roll back

- App: deploy an earlier image. Copy the hook URL from Render (Settings,
  Deploy Hook), take an earlier tag from Docker Hub, and run:
  `curl -fsS --get --data-urlencode "imgURL=docker.io/<user>/<repository>:<tag>" "<deploy hook URL>"`.
  Take the tag from Docker Hub: it also depends on the snapshot revision, which
  the git history does not hold. The "Name the image" step of the Docker image
  job prints it ("snapshot revision ...").
  This lasts until the next push to `main` that changes an image file and reaches the Deploy job. To keep the earlier version, `git revert` the bad change on `main` in a pull request.
- Data: set `HYBRID_TRACKER_REVISION` on the Render service to an earlier
  dataset revision (see [Dashboard data](app.md#dashboard-data)). The app then
  reads that revision. For a live source, the next publish moves `main` of the
  dataset again, so unset the variable to follow `main`.

## Security

Every action in `.github/workflows` is pinned to a full commit SHA, with the
full version in a comment on the same line, for example
`actions/checkout@<sha> # v7.0.1`. A tag can be moved to other code, a SHA
cannot. Dependabot updates both the SHA and the comment. To add an action, take
the commit SHA of the tag (for an annotated tag, the commit it points to) and
write the version as `# vX.Y.Z`.

The build backend is pinned too. `[tool.uv] build-constraint-dependencies` in
`pyproject.toml` fixes `uv_build` to one exact version with the `sha256` of
each wheel of that release (no hash of the sdist, which builds with an unpinned
`maturin`), and `uv.lock` records them. A uv whose own backend is not that
version downloads the pinned wheel and stops on a hash mismatch. The pin is the
version of the uv stage of the `Dockerfile`, so the image build keeps the
bundled backend and downloads nothing. To move the pin, for example after a
Dependabot pull request on that uv stage:

1. Set the new version in `build-constraint-dependencies`, with the `sha256` of
   each wheel from `https://pypi.org/pypi/uv-build/<version>/json`.
2. Keep the version inside the range of `[build-system] requires`. Move the
   range first when it does not hold the new version, or every build stops.
3. Run `uv lock`, and commit `pyproject.toml` and `uv.lock` with the
   `Dockerfile`.

Two rules keep the job token away from third-party code:

- Each `actions/checkout` step sets `persist-credentials: false`, so the token
  is not left on the runner for the later steps (npm install scripts, Python
  packages, actions). A checkout that keeps the token says in a comment which
  later step of its job needs it, for example a `git push`.
- A job gives `GH_TOKEN` only to the steps that run `gh`. An `env` at job level
  is allowed only when the job has one step.

These repository settings are on: code scanning default setup (languages
`python` and `actions`), secret scanning with push protection, and private
vulnerability reporting, the dependency graph, Dependabot alerts, Dependabot
security updates and grouped security updates. Grouped security updates put the
security updates of each ecosystem, across directories, in one pull request, so
one CI run replaces several. They need the dependency graph, Dependabot alerts
and Dependabot security updates to be on first. Code scanning uses the default setup, so do not add a
CodeQL workflow: the two are mutually exclusive. The policy is in
[`SECURITY.md`](https://github.com/tryph0n/hybrid-tracker/blob/main/SECURITY.md)
at the repository root. Keep it outside `docs/`, because Sphinx warns about a
document that is in no `toctree`, and the docs build fails on a warning.
