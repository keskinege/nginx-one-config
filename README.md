# nginx-one-config

GitOps for an NGINX One Console **config sync group**. Every push to `main` validates the
config, asks NGINX One to analyze it, and publishes it. Pull requests validate and analyze
without publishing.

This repository contains **no tenant name, namespace, group ID, or token**. All of those
are GitHub Actions secrets.

## Layout

```
nginx/nginx.conf           main configuration
nginx/mime.types           MIME map
nginx/conf.d/default.conf  example server (listen 8080)
scripts/validate.sh        docker run nginx:1.27-alpine nginx -t
.github/workflows/nginx-config.yml
```

Publishing uses **n1ctl** (`github.com/keskinege/n1ctl`), pinned by
`N1CTL_VERSION` in the workflow; no API logic lives in this repo.

```text
```

## Required secrets

Create these under **Settings → Secrets and variables → Actions → Secrets**:

| Secret | Value |
|---|---|
| `N1CTL_TENANT` | your NGINX One tenant DNS label |
| `N1CTL_NAMESPACE` | namespace, usually `default` |
| `N1CTL_CSG_ID` | the config sync group to publish to (`csg_…`) |
| `N1CTL_TOKEN` | an F5 Distributed Cloud API token |

Optional repository variable `N1CTL_CSG_ID` is not used; the workflow reads only secrets.

## Workflow

| Trigger | Behaviour |
|---|---|
| `pull_request` | `nginx -t`; analyze against NGINX One (same-repo PRs only) |
| `push` to `main` | `nginx -t`; analyze; publish |
| `workflow_dispatch` | analyze; publish unless `dry_run` is true |

Fork PRs skip the analyze job because GitHub does not expose secrets to them; `nginx -t`
still runs.

## Apply locally

```bash
export N1CTL_TENANT=<tenant>
export N1CTL_NAMESPACE=default
export N1CTL_CSG_ID=<csg-id>
export N1CTL_TOKEN_FILE=~/.config/n1ctl/token

./scripts/validate.sh
n1ctl config-sync-groups config-report analyze-replace "$N1CTL_CSG_ID" --dir nginx
n1ctl config-sync-groups config replace "$N1CTL_CSG_ID" --dir nginx --dry-run
```

Every file under `nginx/` is included. The root maps to `/etc/nginx`; each
subdirectory maps to `/etc/nginx/<relative-path>`, so `nginx/snippets/x.conf` becomes
`/etc/nginx/snippets/x.conf`. Publishing is a full replace: files added in git appear,
files removed from git disappear.

The workflow pins n1ctl by tag (`N1CTL_VERSION`), so bump that env value to upgrade.
`--dry-run` prints the exact JSON payload; it never prints the token.
