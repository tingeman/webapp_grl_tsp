# Your steps: release 2027.1, the first from the merged repository (nuki and tsp, one image)

Plan: [PLAN_repo-merge_COMPLETE.md](PLAN_repo-merge_COMPLETE.md) (T7, T8). Roadmap: R19. Every command block starts with a comment
saying where it runs.

What changes in production: nothing a visitor sees. `/app/nuki/` (public) and `/app/tsp/` (basic auth) serve the
same pages, with the same requests to the API and the same gunicorn settings, from one image `webapp_grl_tsp:2027.1`
that both containers run, with `APP=nuki` or `APP=tsp`. Package versions: tsp moves to nuki's (dash 4.3.0,
pandas 3.0.3, plotly 6.8.0, numpy 2.5.0, gunicorn 26.0.0; decided 2026-12-12).

What changes in dtu_sus_web_server (T7.4): one `releases.yml` entry for both services, both compose files
(image, `APP`), both playbooks (release entry; tsp's post-checks run as uid 30000; nuki's API post-check needs the
new code path). Unchanged: container names, compose projects, port 8050, URL prefixes, the image's
HEALTHCHECK URLs, env files and their mounts, nginx.

## T7. Rename, release and deploy

Steps T7.1 to T7.8, in this order.

### T7.1 Merge into develop/main (workstation)

- [ ] Fast-forward `develop/main` to `agent-repo-merge` (`develop/main` `130502a` is an ancestor, so a plain ff works).

```bash
# Git Bash, in C:\thin\02_Code\python_web_apps\webapp_nukissiorfiit
git switch develop/main
git merge --ff-only agent-repo-merge
git log --oneline -1
```

### T7.2 Rename the repositories on GitHub and update the remotes

Order matters: the name `webapp_grl_tsp` must be free before the nuki repository can take it.

- [ ] Rename the old tsp repository to `webapp_grl_tsp_archive`. Don't archive it yet (that's T8, after
  the deploy, so you can still push a hotfix tag there if 2027.1 has to be rolled back and rebuilt).
- [ ] Rename `webapp_nukissiorfiit` to `webapp_grl_tsp`. GitHub redirects the old URLs (clone, fetch, web),
  but update the remotes anyway.

```bash
# Git Bash, anywhere (gh logged in as tingeman); or use Settings > Repository name on github.com
gh repo rename webapp_grl_tsp_archive --repo tingeman/webapp_grl_tsp --yes
gh repo rename webapp_grl_tsp        --repo tingeman/webapp_nukissiorfiit --yes

# the merged repository (local folder keeps its name until you re-clone)
cd /c/thin/02_Code/python_web_apps/webapp_nukissiorfiit
git remote set-url origin git@github.com:tingeman/webapp_grl_tsp.git
git fetch origin && git remote -v

# the old tsp clone, so it doesn't push into the merged repository by mistake
cd /c/thin/02_Code/python_web_apps/webapp_grl_tsp
git remote set-url github git@github.com:tingeman/webapp_grl_tsp_archive.git
git fetch github && git remote -v
```

If someone else (tdvi) has a clone of either repository: tell them. Their `webapp_nukissiorfiit` remote keeps
working through the redirect; a clone of the old tsp repository now points at the merged one and must be
re-pointed to `webapp_grl_tsp_archive`.

### T7.3 Push, tag and build 2027.1 (workstation)

- [ ] Push `develop/main`, `agent-repo-merge` and the tsp tags. The nuki tags `2026.*` are already on GitHub;
  tsp's old tags `2026.1`, `2026.2` stay only in the archive repository (here they are `tsp-2026.1`, `tsp-2026.2`).

```bash
# Git Bash, in the merged repository
git push origin develop/main agent-repo-merge
git push origin tsp-2026.1 tsp-2026.2
git tag -a 2027.1 -m "2027.1: nuki and tsp from one repository and one image (APP selects the app)" develop/main
git push origin 2027.1
```

- [ ] Build and test the release in dtu_sus_web_server. The image name is the new one; the build runs the full
  suite of both apps (663 tests at T5).

```bash
# Git Bash, in C:\thin\02_Code\docker_projects\dtu_sus_web_server
scripts/build_image.sh webapp_grl_tsp https://github.com/tingeman/webapp_grl_tsp.git 2027.1
# or, as for 2026.6.1, from the local checkout (git archive of the tag, never the working tree;
# 2026.6.1 was built that way with core.autocrlf=false, see its comment in releases.yml):
#   scripts/build_image.sh webapp_grl_tsp /c/thin/02_Code/python_web_apps/webapp_nukissiorfiit 2027.1
```

Check: the last line is `RESULT: OK, bundle written, tests passed`; `release-out/webapp_grl_tsp/webapp_grl_tsp-2027.1.manifest.txt`
says `release: 2027.1`, `image: webapp_grl_tsp:2027.1`, `tests: passed`. Note `tarball_sha256` and `image_id`.

- [ ] Publish to the share. The directory `webapp_grl_tsp` already exists (it holds tsp 2026.1 and 2026.2).

```powershell
# PowerShell (workstation)
$src = 'C:\thin\02_Code\docker_projects\dtu_sus_web_server\release-out\webapp_grl_tsp'
$dst = '\\ait-pdfs\Qdrev\SUS\Groups\Arctic_backup\SUS-PArcWeb01\releases\webapp_grl_tsp'
robocopy $src $dst 'webapp_grl_tsp-2027.1.*' /Z /XC /XN /XO
Get-ChildItem $dst -Filter 'webapp_grl_tsp-2027.1.*' | Select-Object Name, Length
(Get-FileHash "$dst\webapp_grl_tsp-2027.1.tar.gz" -Algorithm SHA256).Hash.ToLower()   # = tarball_sha256 of the manifest
```

### T7.4 Changes in dtu_sus_web_server (one commit)

Deploy both services from the same commit (T7.5). One entry for both means one version for both: a rollback
also rolls back both (T7.7).

- [ ] **`ansible/vars/releases.yml`**: `webapp_grl_tsp` becomes the entry for both services; the `webapp_nuki`
  entry goes (comment it out with its values, for the rollback).

```yaml
  webapp_grl_tsp:
    # tingeman/webapp_grl_tsp (until 2026-12: webapp_nukissiorfiit, nuki's repository; tsp merged into it with
    # its history), tag 2027.1 (commit <sha12>): ONE image for both services, the env variable APP selects the
    # app (APP=nuki: webapp-nuki, /app/nuki/; APP=tsp: webapp-grl-tsp, /app/tsp/). Pages, API requests and
    # gunicorn settings unchanged; tsp now on nuki's package versions (dash 4.3.0, pandas 3.0.3). Image user
    # webapp uid 30000 for both (tsp was 30001). Built and tested with build_image.sh <date> (<n>/<n>),
    # image_id sha256:<...>.
    # Previous tsp: 2026.2 (tingeman/webapp_grl_tsp_archive tag 2026.2, commit 8fd8a78fcfc7,
    #   tarball_sha256 2e5906f06d03277ba2a8e7270a69aaafc68e55f5606d690aa1fb778e363b7291).
    version: "2027.1"
    tarball_sha256: "<from the manifest of the tested build>"
  # webapp_nuki: since 2027.1 deployed from the webapp_grl_tsp entry. Last own release, for a rollback (T7.7):
  #   version "2026.6.1", tarball_sha256 "e5a00bb67735ee4035b17a1bb9467c6f2f46866b9004efef38d4d337aee1cc0d"
  #   (tingeman/webapp_nukissiorfiit, now webapp_grl_tsp, tag 2026.6.1, commit 04a7d9296d48).
```

- [ ] **`docker/compose_webapp_nuki.yml`**: the new image and `APP=nuki`.

```yaml
    image: webapp_grl_tsp:${WEBAPP_GRL_TSP_VERSION:?set by the playbook from ansible/vars/releases.yml}
    ...
    environment:
      - APP=nuki
      - APP_ENV=production
      - DASH_ASYNC_SUPPORT=0
```

  Also in the comments: "(the image user plotly)" → "(the image user webapp)"; "Own image ... passes
  WEBAPP_NUKI_VERSION" → "Image webapp_grl_tsp (shared with webapp-grl-tsp), ... passes WEBAPP_GRL_TSP_VERSION".
  The volume line stays: the env file is still read from `/app/secrets/.env.production`, owner 30000.

- [ ] **`docker/compose_webapp_grl_tsp.yml`**: `APP=tsp`. Put it in the compose file, not in
  `secrets/webapp_grl_tsp.env`: it is configuration, not a secret, and must be visible where the service is defined.
  `image:` stays `webapp_grl_tsp:${WEBAPP_GRL_TSP_VERSION...}`. There are no volumes, so the uid change needs no
  ownership change (`webapp_grl_tsp.env` is read by compose on the host as root).

```yaml
    env_file:
      - ./secrets/webapp_grl_tsp.env
    environment:
      - APP=tsp
```

- [ ] **`ansible/playbook_install_webapp_nuki.yml`**:
  - `release_image_service: webapp_nuki` → `release_image_service: webapp_grl_tsp`
  - `compose_service_environment:` `WEBAPP_NUKI_VERSION:` → `WEBAPP_GRL_TSP_VERSION:`
  - the post-check `monitoring_db API metadata`: replace its `command:` with the image's own check, so the
    playbook needs no paths or settings names of the app (`docker exec` runs in `/app`, and nuki's `config`
    is now in `/app/apps/nuki`: the current inline script fails with
    `ModuleNotFoundError: No module named 'config'`, checked 2026-12-12). Same URL, same 20 s timeout,
    exit 0 only on 200; it prints `GET <url> -> 200`.

```yaml
          - name: monitoring_db API metadata
            container: webapp-nuki
            user: "30000"
            command: [/app/start.sh, --check-api]
```

  - the comment above the post-checks: "the image's `/app/start.sh --check-api` requests the metadata URL from
    the app's own settings (`/app/secrets/.env.production`); runs as the image user (uid 30000), the only user
    that can read the env file."
  - the header: source repository `https://github.com/tingeman/webapp_grl_tsp` (one image for nuki and tsp),
    entry `webapp_grl_tsp` in releases.yml; rollback text: see T7.7 (the bundle directory is now
    `/srv/releases/webapp_grl_tsp/`).

- [ ] **`ansible/playbook_install_webapp_grl_tsp.yml`**: both post-checks `user: "30001"` → `user: "30000"`, and the
  comment "(uid 30001)" → "(uid 30000, user webapp)". The check `monitoring_db API metadata` can use the same
  image check as nuki (same URL as today: `MDB_API_BASE_URL` + `/api/v1/metadata`):

```yaml
          - name: monitoring_db API metadata
            container: webapp-grl-tsp
            user: "30000"
            command: [/app/start.sh, --check-api]
```

  The other checks stay (`the app answers /app/tsp/`: its inline script names no app path; `nginx reaches
  webapp-grl-tsp:8050`). The header: the image also runs nuki (`APP=tsp` here).

- [ ] **Docs and comments** (no effect on the deploy): `docs/deploy/releases.md` (line 5 and the build example at
  line 63: `scripts/build_image.sh webapp_grl_tsp https://github.com/tingeman/webapp_grl_tsp.git <tag>`; the release
  tags of both apps are made in that repository), `docs/deploy/secrets.md` (row `webapp_nuki.env`: the image user is
  `webapp`, uid unchanged), `docs/deploy/infrastructure.md` (short names line 27, rows of `nuki`/`grl_tsp`, gunicorn timeouts line 68: now `scripts/start.sh` of webapp_grl_tsp), `README.md`, `CLAUDE.md`, `docker/pins.env` (comment
  line 23: `webapp_nuki` is no longer an own image), `.claude/skills/user-steps/SKILL.md` (if it names the repository).
- [ ] **`docs/roadmap.md`**: W7 moved to webapp_grl_tsp's roadmap as R23 (tsp's code now lives there); W9 (c) done
  for nuki, continued as webapp_grl_tsp R20. The tsp item of the "cross-repository" rows: the code repository is
  now webapp_grl_tsp (formerly webapp_nukissiorfiit).

Before committing: `ansible-playbook --syntax-check -i hosts playbook_install_webapp_nuki.yml` and the same for
`playbook_install_webapp_grl_tsp.yml`; `docker compose -f docker/compose_webapp_nuki.yml config` with
`WEBAPP_GRL_TSP_VERSION=2027.1` set (and the same for the tsp file) on the workstation, if the secrets files the compose
files name exist there; otherwise check the YAML by eye.

### T7.5 Deploy (workstation → web01)

Deploy tsp first (internal, behind basic auth), then nuki (public). Each playbook copies and checks the bundle;
the second one finds it already in `/srv/releases/webapp_grl_tsp/`.

```bash
# WSL (or wherever you run ansible), in dtu_sus_web_server/ansible
ansible-playbook -kK -i hosts playbook_install_webapp_grl_tsp.yml -v --ask-vault-pass
ansible-playbook -kK -i hosts playbook_install_webapp_nuki.yml -v --ask-vault-pass
```

Each ends with its post-checks and the check through nginx (nuki 200, tsp 401 with `WWW-Authenticate: Basic`). A
`no entry for 'webapp_nuki'` error means the nuki playbook still has the old `release_image_service`.

### T7.6 Check

```bash
# on web01 (ssh)
docker ps --format '{{.Names}}\t{{.Image}}\t{{.Status}}' | grep -E 'webapp-(nuki|grl-tsp)'
#   both: webapp_grl_tsp:2027.1, (healthy)
docker exec webapp-nuki sh -c 'echo $APP; id'       # nuki, uid=30000(webapp)
docker exec webapp-grl-tsp sh -c 'echo $APP; id'    # tsp,  uid=30000(webapp)
docker top webapp-grl-tsp | head -3                 # gunicorn ... --workers 2 --worker-class gthread --threads 4 --timeout 120 --preload
docker top webapp-nuki | head -3                    # gunicorn ... --workers 4 --timeout 120
docker logs --since 10m webapp-nuki 2>&1 | tail -20
docker logs --since 10m webapp-grl-tsp 2>&1 | tail -20
```

- [ ] In a browser: `https://arctic.sustain.dtu.dk/app/nuki/` (a mast, Daily and Full, a download),
  `/app/nuki/v3/` (trumpet card), and `/app/tsp/` with the basic-auth password (a borehole, Load, a trumpet curve,
  zoom refetch in Full resolution).
- [ ] With credentials from the workstation: `curl -u <user> -sS -o /dev/null -w '%{http_code}\n' https://arctic.sustain.dtu.dk/app/tsp/` → 200.

### T7.7 Rollback (if needed)

`git revert 26f84e8 269005a` in dtu_sus_web_server (the two T7.4 commits: `releases.yml`, and the rest; reverting both brings back both entries, both compose files and both
playbooks as they were), commit, and run both playbooks again. The old bundles are normally still in
`/srv/releases/webapp_nuki/` (2026.6.1) and `/srv/releases/webapp_grl_tsp/` (2026.2), otherwise they are copied from
the share. Neither app has a database or a volume, so nothing else needs undoing.

### T7.8 Afterwards

- [ ] `main` of the merged repository to the deployed tag: `git switch main && git merge --ff-only 2027.1 && git push origin main`
  (`main` is an ancestor today, checked 2026-12-12).
- [ ] On web01, later: `/srv/releases/webapp_nuki/` is no longer managed by release_image's retention (no service
  uses it); delete it when the rollback to 2026.6.1 is no longer needed. Old image tags `webapp_nuki:*` too.

## T8. Archive the old tsp repository

After T7, once 2027.1 runs well (until then the archive repository can still take a hotfix tag for a rollback
rebuild of tsp 2026.2).

- [ ] Add a README to `webapp_grl_tsp_archive` that points to the merged repository, then commit and push it there:

```bash
# Git Bash, in the old tsp clone (remote `github` = webapp_grl_tsp_archive since T7.2)
cd /c/thin/02_Code/python_web_apps/webapp_grl_tsp
git switch main
# put this at the top of README.md:
#   > **Archived.** This repository was merged, with its full history, into
#   > https://github.com/tingeman/webapp_grl_tsp (the app is under `apps/tsp/`, the tags are `tsp-2026.1`,
#   > `tsp-2026.2`). Releases from 2027.1 on are built there.
git commit -am "README: archived, merged into tingeman/webapp_grl_tsp"
git push github main
```

- [ ] On github.com: `webapp_grl_tsp_archive` > Settings > Danger Zone > Archive this repository (read-only).

## When T7 and T8 are done

Tell me: I'll finish the plan (roadmap, deferred items, archive the plan files).
