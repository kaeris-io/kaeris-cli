# Releasing with trusted publishing

`kaeris` (PyPI and npm) and `kaeris-mcp` (PyPI) are released by GitHub Actions from a version
tag. Neither registry holds or accepts a long-lived token for them: each registry trusts one
workflow file in one repository, through OpenID Connect, and nothing else.

| Package | Registry | Repository | Workflow | Environment |
|---|---|---|---|---|
| `kaeris` | pypi.org | `kaeris-io/kaeris-cli` | `publish.yml` | `pypi` |
| `kaeris` | npmjs.com | `kaeris-io/kaeris-cli` | `publish.yml` | `npm` |
| `kaeris-mcp` | pypi.org | `kaeris-io/kaeris-mcp` | `publish.yml` | `pypi` |
| `kaeris`, `kaeris-mcp` (rehearsal) | test.pypi.org | as above | `publish.yml` | `testpypi` |

## How a release works

1. Bump the version everywhere it lives, in one commit:
   - `kaeris-cli`: `pyproject.toml` (`version`), `kaeris/__init__.py` (`__version__`),
     `npm/package.json` (`version`);
   - `kaeris-mcp`: `pyproject.toml` (`version`), `kaeris_mcp/__init__.py` (`__version__`),
     `server.json` (`version` and `packages[0].version`).
2. Get that commit onto `main` the usual way.
3. Tag it and push the tag:

   ```sh
   git tag v0.2.48 <commit>
   git push origin v0.2.48
   ```

The tag starts `.github/workflows/publish.yml`:

- **build** checks that every version field is the same and equals the tag without the `v`,
  checks that the version is not already on PyPI (and on npm, for `kaeris`), runs the test
  suite (and `npm test` plus an `npm publish --dry-run` for `kaeris`), builds the sdist and
  the wheel, runs `twine check --strict`, installs the wheel into a clean virtual environment
  and checks the version it reports, and keeps `dist/` as a workflow artifact;
- **pypi** uploads exactly that `dist/` with `pypa/gh-action-pypi-publish` (signed
  attestations are attached by default);
- **npm** (`kaeris` only) runs after **pypi** succeeded and publishes `npm/` with
  `npm publish --provenance --access public`.

If any check fails, nothing is uploaded. Fix the cause, then delete the tag (`git push origin
:refs/tags/v0.2.48`, `git tag -d v0.2.48`) and tag again — as long as nothing was uploaded, the
version number is still free.

When `kaeris-mcp` needs a new `kaeris`, release `kaeris` first. On a tag, the `kaeris-mcp`
build stops if its declared dependencies cannot be installed from PyPI.

### Dry runs and the TestPyPI rehearsal

- A push to any branch that changes `publish.yml` runs the build job only. Nothing is
  uploaded and no identity token is requested.
- **Actions → publish → Run workflow** with `target: dry-run` does the same on demand.
- `target: testpypi` builds the package as `X.Y.Z.devN` (`N` is the workflow run number,
  because TestPyPI, like PyPI, never accepts the same version twice) and uploads it to
  test.pypi.org. Install it with:

  ```sh
  pip install --index-url https://test.pypi.org/simple/ \
      --extra-index-url https://pypi.org/simple/ kaeris==X.Y.Z.devN
  ```

`workflow_dispatch` only appears once `publish.yml` is on the default branch.

## One-time setup

### 1. GitHub environments

In each repository, **Settings → Environments → New environment**, create `pypi` and
`testpypi`; in `kaeris-cli` also `npm`. For `pypi` and `npm`:

- **Deployment branches and tags → Selected branches and tags → Add rule**, type *Tag*,
  pattern `v*`. A job that targets the environment from anything else is refused before it
  can request a token.
- Optional: **Required reviewers**, so a release waits for a maintainer's click.

For `testpypi`, allow the default branch only (the rehearsal is started from it).

The names must match the registry settings below exactly. Since PyPI and npm are both told
the environment name, a workflow job without that environment cannot publish even if it
runs from this file.

### 2. pypi.org — `kaeris` and `kaeris-mcp`

The projects already exist, so add a publisher to each: **Your projects → (project) →
Manage → Publishing**, tab **GitHub**:

| Field | `kaeris` | `kaeris-mcp` |
|---|---|---|
| Owner | `kaeris-io` | `kaeris-io` |
| Repository name | `kaeris-cli` | `kaeris-mcp` |
| Workflow name | `publish.yml` | `publish.yml` |
| Environment name | `pypi` | `pypi` |

Click **Add**.

### 3. test.pypi.org — pending publishers

TestPyPI is a separate service with separate accounts. Neither project exists there yet, so
register a *pending* publisher, which creates the project on its first upload: **Account
settings → Publishing** (account sidebar, not a project page), tab **GitHub**:

| Field | `kaeris` | `kaeris-mcp` |
|---|---|---|
| PyPI Project Name | `kaeris` | `kaeris-mcp` |
| Owner | `kaeris-io` | `kaeris-io` |
| Repository name | `kaeris-cli` | `kaeris-mcp` |
| Workflow name | `publish.yml` | `publish.yml` |
| Environment name | `testpypi` | `testpypi` |

A pending publisher does not reserve the name: if someone else registers it first, the
pending publisher is invalidated. After the first upload it becomes a normal publisher.

### 4. npmjs.com — `kaeris`

**Packages → kaeris → Settings → Trusted Publisher → GitHub Actions**:

| Field | Value |
|---|---|
| Organization or user | `kaeris-io` |
| Repository | `kaeris-cli` |
| Workflow filename | `publish.yml` |
| Environment name | `npm` |
| Allowed actions | `npm publish` enabled |

Fields are case-sensitive. npm does not validate them when you save; a mistake shows up only
when the workflow publishes. A new trusted publisher must be used for a successful publish
within two days or it expires, so add it shortly before the first tagged release. The
`repository.url` in `npm/package.json` (`git+https://github.com/kaeris-io/kaeris-cli.git`)
must keep pointing at this repository, or the publish is refused.

Requirements met by the workflow: a GitHub-hosted runner, Node 24 (22.14 or newer is
required), npm 11.5.1 or newer (the job upgrades npm if the runner's is older), and
`id-token: write` on the publishing job.

## After the first successful release

- **npm:** **kaeris → Settings → Publishing access** → *Require two-factor authentication
  and disallow tokens* → **Update Package Settings**. Then revoke any automation or granular
  access tokens that could publish `kaeris` (**Account → Access Tokens**).
- **PyPI:** **Account settings → API tokens**: remove the tokens used for manual uploads of
  `kaeris` and `kaeris-mcp` (both on pypi.org and, if any, on test.pypi.org).
- Remove any `.pypirc` or `.npmrc` with a token from the machines that used to upload.

## Rolling back

Neither registry lets a version be replaced. A bad release is fixed by a new version; until
then:

- **npm:** point `latest` back at the previous good version, so `npx kaeris` and
  `npm install kaeris` stop picking the bad one:

  ```sh
  npm dist-tag add kaeris@<previous-version> latest
  ```

  `npm deprecate kaeris@<bad-version> "<reason>; use <good-version>"` warns anyone who pinned
  it. Unpublishing is limited by npm's policy and frees nothing: the number can never be
  used again. With tokens disallowed, `dist-tag` and `deprecate` need a maintainer's
  interactive login with 2FA (or a trusted publisher allowed to run `npm dist-tag`).
- **PyPI:** **Manage → Releases → (version) → Options → Yank**, with a reason. A yanked
  release is skipped by `pip install kaeris` and by `>=` ranges, but still installs when
  pinned with `==`. Deleting a release is permanent and the version number stays used.
- Then release `X.Y.Z+1` with the fix the normal way.
