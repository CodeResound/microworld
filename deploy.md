# Microworld API — Deployment Contract (v1.0.0, 2026-12-12)

This document takes a fresh Ubuntu server to a running Microworld API, and covers keeping it running: upgrades, backups, rollback and daily operations. Microworld is the backend of a single-vendor tech store. One API serves two browser apps, the public storefront and the staff admin portal. Those two frontends are built and hosted separately and are **not** covered here. You need only this file, the `deploy/` directory and the release.

**How to read it:**
- Commands run as `root` unless a step says otherwise.
- Every command is safe to run again unless marked **(once)**.
- Commands in §5, §6, §11, §14, §17 and §18 run from `/srv/microworld` unless they use absolute paths.
- Replace every `<PLACEHOLDER>` with its value from §1.
- "Expected:" lines give the output that proves a step worked. Anything else means stop (§21).

---

## 1. Deployer inputs

Decide or obtain these before starting. The first column is the placeholder used throughout.

| Placeholder | Input | Example | How to obtain |
|---|---|---|---|
| `<API_HOST>` | The API's public host name | `api.microworld.com.np` | Your choice; must share a registrable domain with the storefront (§4) |
| `<STOREFRONT_ORIGIN>` | Storefront origin, scheme included | `https://microworld.com.np` | From the storefront's host |
| `<ADMIN_ORIGIN>` | Admin portal origin | `https://admin.microworld.com.np` | From the admin portal's host |
| `<VERSION>` | The release to deploy | `1.0.0` | A `vN.M.P` tag: the latest GitHub release, or the one the repository owner names |
| `<DEPLOY_KEY_FILE>` | A read-only SSH deploy key for `github.com:CodeResound/microworld` | `/root/microworld_deploy` (private key file) | From the repository owner |
| `<DB_PASSWORD>` | Database password | 32+ random characters | `python3 -c 'import secrets; print(secrets.token_urlsafe(32))'` |
| — | `SECRET_KEY` and `MFA_BACKUP_CODE_KEY` (two different values) | 64+ random characters each | `python3 -c 'import secrets; print(secrets.token_urlsafe(64))'`, run twice |
| — | SMTP relay host, port and user (optional) | `smtp.provider.example`, `587` | Your mail provider. Leave the host blank to run without email: messages stay queued and nothing is sent (§7) |
| — | SMTP password | — | Your mail provider, only **after** the §4 step 1 rotation |
| — | Sender address | `Microworld <no-reply@mail.microworld.com.np>` | A domain whose SPF, DKIM and DMARC you control (§4) |
| — | Reply-to address (optional) | `support@microworld.com.np` | The shop's support inbox |
| `<CERT_CONTACT_EMAIL>` | Certificate expiry contact | `ops@microworld.com.np` | Anyone who should get expiry notices |
| `<SSH_PORT>` | The port this host's SSH server listens on | `22` | `ss -tlnp \| grep sshd` |
| `<SUPERADMIN_USERNAME>`, `<SUPERADMIN_EMAIL>` | The first superadmin | `owner`, `owner@microworld.com.np` | The store owner |
| `<LB_CIDR>` | Only with a load balancer or CDN in front (§8): its source address range | `10.0.0.0/24` | From whoever runs it |
| — | Encrypted off-host backup destination | a restic or borg repository | Your choice (§17) |

`<STAMP>` (§17, §18) is a backup's UTC time stamp, e.g. `20260927T024500Z`, as written in the backup file names and in `/var/backups/microworld/latest`.

## 2. System overview

```
 storefront / admin portal (browsers, other hosts)
            │  HTTPS, CORS, refresh cookies
            ▼
 ┌──────────────── one Ubuntu host ─────────────────────────────────┐
 │ nginx :443 ── TLS, headers, /static/ ──► gunicorn 127.0.0.1:8000 │
 │   (:80 → https; /health/ /ready/; ACME)    (microworld-web)      │
 │                                                  │               │
 │ microworld-email-worker ──SMTP──► mail relay      │               │
 │          │                                        ▼               │
 │          └──────────────────────────────► PostgreSQL 16 (local)   │
 │ timers: 4 daily + half-hourly, backup      pg_trgm; cache table   │
 │ /var/lib/microworld/media (uploads, never served by nginx)       │
 └──────────────────────────────────────────────────────────────────┘
```

- **microworld-web** — gunicorn running the Django API as user `microworld`. It is stateless apart from the database and the media directory.
- **microworld-email-worker** — a long-running process that sends queued email. It runs as the separate user `microworld-mail` and is the only process holding the SMTP password. It also creates the one-time links and codes in security emails at the moment it sends them.
- **Timers** — four daily maintenance commands, the half-hourly back-in-stock alerts, and one nightly backup (§13, §17).
- **PostgreSQL** — the only source of truth. It also holds the shared rate-limit cache table.
- **nginx** — terminates TLS, sets the forwarding headers, answers certificate renewal challenges, serves Django admin's static files and proxies everything else.

## 3. Runtime requirements

| Component | Version | Notes |
|---|---|---|
| OS | Ubuntu 24.04 LTS (x86_64 or arm64) | Anything with Python 3.12, PostgreSQL 16, nginx ≥ 1.24, systemd ≥ 239 and certbot ≥ 2.3 works; commands here are for Ubuntu |
| Python | 3.12 | Ubuntu 24.04's default `python3` |
| PostgreSQL | 16 | The `pg_trgm` extension, which ships with the server package; the application creates it. Its client `pg_dump` (installed with the server package) takes the on-demand backups (§17) |
| nginx | 1.24 or newer | |
| certbot | 2.3 or newer | Ubuntu 24.04 ships 2.9; §11 uses `certbot reconfigure` |
| systemd | 239 or newer | Timers use time zones in `OnCalendar` |

Every Python dependency installs from a prebuilt binary wheel on x86_64 and arm64 for Python 3.12. If `pip` ever starts compiling (it prints `Building wheel for …`), install `build-essential python3.12-dev libpq-dev` and retry.

Minimum size: 2 vCPU, 4 GB RAM, 40 GB disk. The default of 3 gunicorn workers needs about 150 MB each. Uploads are at most 5 MB per product image and 2 MB per logo. Backups keep 14 nights of database and media, plus the 14 newest on-demand database dumps, on this disk until they are copied off (§17).

No Redis, message broker, container runtime or cloud service is needed. The rate-limit cache is a table in PostgreSQL.

## 4. External prerequisites

1. **Rotate the leaked legacy credentials — hard prerequisite for email.** Microworld uses no AWS or other cloud service. The *previous* system, though, published secrets in its Git history, and they stay valid until someone revokes them:
   - the SMTP password of the mailbox `mail@microworld.com.np`;
   - an AWS access key pair;
   - a Django secret key.

   Change that mailbox password at the mail provider (or retire the mailbox), and revoke the AWS keys. Never reuse any value from the old system. The store owner confirms in writing that this is done. Until then, the API may run, but the email worker, the account-purge timer and the stock-alert timer stay off (§11 step 11, §21 rule 2).
2. **DNS.**
   - An `A` (and `AAAA` if IPv6) record for `<API_HOST>` pointing at this host.
   - `<API_HOST>` must share a registrable domain with the storefront (for example `api.microworld.com.np` and `microworld.com.np`). The customer refresh and trusted-device cookies are host-only, `SameSite=Lax` cookies on the API. A storefront on an unrelated domain cannot keep a shopper signed in.
3. **Mail sending domain.** Send from a dedicated subdomain, e.g. `mail.microworld.com.np`, so shop mail does not share reputation with staff mailboxes.
   - **SPF** — a `TXT` record on the sending domain naming your relay, e.g. `v=spf1 include:<relay's SPF domain> -all`.
   - **DKIM** — the records your relay gives you. Use at least a 2048-bit key.
   - **DMARC** — a `TXT` record at `_dmarc.<sending domain>`. Start with `v=DMARC1; p=none; rua=mailto:<reports address>`, and move to `p=quarantine` once reports show SPF and DKIM passing.
   - **PTR** — only for a self-run relay: its IP's reverse DNS must match its host name.

   Without these, password-reset and login-code emails land in spam and customers cannot sign in on a new device.
4. **SMTP relay account.** Its sending limit must exceed `EMAIL_SEND_RATE_PER_MINUTE` (default 60 per minute), with TLS on 587 (STARTTLS) or 465.
5. **Network.**
   - Inbound: 80 and 443 from the internet (or from `<LB_CIDR>` only, §8), and `<SSH_PORT>` from wherever you administer.
   - Outbound on 443: the Ubuntu package mirrors (80 too), `pypi.org`, `files.pythonhosted.org` and `acme-v02.api.letsencrypt.org`.
   - Outbound on other ports: `github.com` on 22, and the relay's SMTP port.
   - PostgreSQL (5432) and gunicorn (8000) must **not** be reachable from outside.
6. **The admin portal is live** at `<ADMIN_ORIGIN>` before §12, which is done through it.

## 5. Host provisioning

```bash
# Packages
apt-get update
apt-get install -y python3.12-venv python3-pip postgresql nginx git certbot ufw tzdata

# Firewall first, so the certificate challenge can reach port 80. Allow your real SSH port.
ufw allow <SSH_PORT>/tcp && ufw allow 80/tcp && ufw allow 443/tcp && ufw --force enable

# Service users: microworld runs the API and jobs; microworld-mail runs only the email
# worker and shares the group, so it can read the env file but not the API's processes.
getent group microworld >/dev/null || groupadd --system microworld
id microworld >/dev/null 2>&1 || useradd --system --gid microworld --home-dir /srv/microworld --no-create-home --shell /usr/sbin/nologin microworld
id microworld-mail >/dev/null 2>&1 || useradd --system --gid microworld --home-dir /nonexistent --no-create-home --shell /usr/sbin/nologin microworld-mail
id microworld-mail

# Directories
install -d -m 755 -o root -g root /srv/microworld /etc/microworld /var/www/certbot
install -d -m 750 -o microworld -g microworld /var/lib/microworld /var/lib/microworld/media
install -d -m 700 -o microworld -g microworld /var/lib/microworld/backups
install -d -m 700 -o root -g root /var/backups/microworld

# Database role and database. The application creates pg_trgm itself during migrate,
# as this role, so the role owns it and restores run cleanly (§17).
sudo -u postgres psql -v ON_ERROR_STOP=1 -c "DO \$\$ BEGIN IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'microworld') THEN CREATE ROLE microworld LOGIN; END IF; END \$\$;"
sudo -u postgres psql -tAc "SELECT 1 FROM pg_database WHERE datname = 'microworld'" | grep -q 1 \
  || sudo -u postgres createdb --owner=microworld --encoding=UTF8 --template=template0 microworld
```

**(once; again only when rotating, §19)** Set the role's password without it appearing in the process list, sudo's log or shell history. Type `<DB_PASSWORD>` at the prompt:

```bash
read -rsp 'DB_PASSWORD: ' DB_PASSWORD; echo
printf "ALTER ROLE microworld PASSWORD '%s';\n" "$DB_PASSWORD" | sudo -u postgres psql -v ON_ERROR_STOP=1 -q
unset DB_PASSWORD
```

```bash
# First TLS certificate (standalone: nginx must not hold port 80 during it). Skipped once
# the certificate exists; §11 step 9 switches renewals to webroot, so renewing never
# stops nginx.
[ -d /etc/letsencrypt/live/<API_HOST> ] || {
  systemctl stop nginx
  certbot certonly --standalone --non-interactive --agree-tos -m <CERT_CONTACT_EMAIL> -d <API_HOST>
  systemctl start nginx
}
ls -l /etc/letsencrypt/live/<API_HOST>/fullchain.pem

# Repository access: the deploy key
install -d -m 700 /root/.ssh
[ -f /root/.ssh/microworld_deploy ] || install -m 600 <DEPLOY_KEY_FILE> /root/.ssh/microworld_deploy
grep -q 'IdentityFile /root/.ssh/microworld_deploy' /root/.ssh/config 2>/dev/null || cat >> /root/.ssh/config <<'EOF'
Host github.com
  IdentityFile /root/.ssh/microworld_deploy
  IdentitiesOnly yes
EOF
chmod 600 /root/.ssh/config

# GitHub's host key, trusted only if its fingerprint is GitHub's published Ed25519 key
ssh-keyscan -t ed25519 github.com 2>/dev/null > /root/.ssh/github_ed25519.pub
[ "$(ssh-keygen -lf /root/.ssh/github_ed25519.pub | awk '{print $2}')" = "SHA256:+DiY3wvvV6TuJJhbpZisF/zLDA0zPMSvHdkr4UvCOqU" ] \
  && { grep -qF "$(cut -d' ' -f3 /root/.ssh/github_ed25519.pub)" /root/.ssh/known_hosts 2>/dev/null \
       || cat /root/.ssh/github_ed25519.pub >> /root/.ssh/known_hosts; echo "github host key trusted"; } \
  || echo "HOST KEY MISMATCH: stop"
```

Expected:
- `id microworld-mail` shows `gid=…(microworld)`.
- `ls -l` shows `fullchain.pem`.
- The last line prints `github host key trusted`. The fingerprint is GitHub's published Ed25519 key (docs.github.com, "GitHub's SSH key fingerprints"). **`HOST KEY MISMATCH: stop` means something is intercepting the connection.** Stop; nothing was trusted.

Once §6's clone succeeds, delete the key's source copy: `shred -u <DEPLOY_KEY_FILE>`.

## 6. Obtaining a release

Deploy a release tag. A tag is immutable; a branch moves.

```bash
[ -d /srv/microworld/.git ] || git clone git@github.com:CodeResound/microworld.git /srv/microworld
cd /srv/microworld
git fetch --tags
git checkout --detach v<VERSION>
git describe --tags --exact-match
cat VERSION

# Directories the application expects inside the tree
install -d -m 755 -o microworld -g microworld /srv/microworld/logs
install -d -m 755 -o root -g root /srv/microworld/backend/staticfiles
```

Expected:
- `git describe` prints `v<VERSION>`.
- `cat VERSION` prints `<VERSION>`.

**The two directories:**
- `logs/` must exist because the application checks for it at start-up; production writes nothing there (§10).
- `backend/staticfiles/` receives `collectstatic` output. It is root-owned, so the web process cannot change what nginx serves.

Each GitHub release also carries this file and `deploy/env.production.example` as assets, to read ahead of an upgrade.

## 7. Environment contract

Values are read from **`/srv/microworld/.env.production`**, the repository root of the checkout. A value in the process environment wins over the file. `deploy/env.production.example` mirrors this table: its deployment-specific required values are deliberately blank, so a value left unfilled refuses to start.

**Refusal messages** name the variable:
- **Required but blank:** `ImproperlyConfigured: Required setting(s) empty: <NAMES>`.
- **Required but removed from the file:** `UndefinedValueError: <NAME> not found`.
- **Wrong form:** `ImproperlyConfigured: <NAME> must be an https:// URL`, or the cache message in §19.

**Writing values:**
- **`.env.production`:** one `NAME=value` per line, written unquoted. The value runs to the end of the line, spaces and `<>` included (e.g. `DEFAULT_FROM_EMAIL=Microworld <no-reply@mail.microworld.com.np>`). There are no inline comments and no escapes; a pair of surrounding quotes is removed.
- **`/etc/microworld/worker.env`:** parsed by systemd. Wrap the password in single quotes, `EMAIL_HOST_PASSWORD='…'`, so `$`, `"` and `\` stay literal. If the password contains a single quote, have the provider issue another.

**Not in the file:**

| Variable | Where it lives | Meaning |
|---|---|---|
| `ENVIRONMENT` | `Environment=ENVIRONMENT=production` in every application unit, and `deploy/manage.sh` | Selects the settings. Unset or unknown refuses to start (`ENVIRONMENT is unset or invalid`). When it is unset, a repo-root `.env` file would be consulted, so **never create `/srv/microworld/.env` on a server** |
| `WEB_CONCURRENCY` | the web unit (default 3); change it with a drop-in (§10) | gunicorn worker count |
| `DB_STATEMENT_TIMEOUT_MS` | the web unit (`25000`); change it with a drop-in (§10). Never in the env file, which every process reads | PostgreSQL cancels any statement running longer than this many milliseconds, just under gunicorn's 30 s worker timeout, so a killed worker's query does not keep running. `0` or unset = off (migrations, the email worker and scheduled jobs run without it); negative refuses to start. A cancelled query answers 500 `INTERNAL_SERVER_ERROR` |
| `EMAIL_HOST_PASSWORD` | `/etc/microworld/worker.env` only (root, mode 600; read by systemd for the worker unit alone) | SMTP password. Never put it in the env file: the web process would then hold it |
| `SUPERADMIN_USERNAME`, `SUPERADMIN_EMAIL`, `SUPERADMIN_PASSWORD`, `SUPERADMIN_DISPLAY_NAME` | nowhere by default | Fallbacks of the superadmin commands (§12, §19). Pass flags instead |

**The file.** "Required" means every process refuses to start if it is blank or missing.

| Variable | Required | Default | Meaning | If wrong |
|---|---|---|---|---|
| `SECRET_KEY` | yes | — | Signs JWTs and signed links | Changing it signs everyone out (§19) |
| `SECRET_KEY_FALLBACKS` | no | empty | Previous keys, comma-separated, newest first. They only verify unsubscribe links already emailed | Old unsubscribe links fail after a rotation |
| `ALLOWED_HOSTS` | yes | — | `<API_HOST>` (comma-separated if several) | Every request answers 400 |
| `NUM_PROXIES` | yes in practice | `0` | `1`: nginx is the one trusted hop, including behind a load balancer configured as in §8 | With 0, all clients share nginx's address: rate limits and staff lockouts hit everyone at once |
| `DB_NAME`, `DB_USER` | yes | — | `microworld`, `microworld`. Keep `DB_NAME=microworld`: `deploy/backup.sh` and §17 use that name | |
| `DB_PASSWORD` | yes | — | `<DB_PASSWORD>` | `/ready/` answers 503 |
| `DB_HOST`, `DB_PORT` | no | `localhost`, `5432` | | |
| `DB_CONN_MAX_AGE` | no | `60` | Seconds a worker reuses its connection | |
| `CACHE_BACKEND` | yes | — | `django.core.cache.backends.db.DatabaseCache` | LocMemCache refuses to start unless `THROTTLE_SINGLE_WORKER=true` |
| `CACHE_LOCATION` | yes with the database cache | `microworld-default` | The cache table: `microworld_cache` | `relation "microworld_cache" does not exist` until `createcachetable` runs |
| `CACHE_MAX_ENTRIES` | no | `10000` | Entries kept before culling (about one per client IP per rate-limit scope) | Too low: rate limits reset early under load |
| `THROTTLE_SINGLE_WORKER` | no | `false` | `true` only with LocMemCache and exactly one worker | |
| `CORS_ALLOWED_ORIGINS` | yes | — | `<STOREFRONT_ORIGIN>,<ADMIN_ORIGIN>`. Also the `Origin` allow-list for the customer cookie endpoints (login, login/verify, refresh, logout) | Browser CORS errors; customer login and refresh answer 403 `CUSTOMERS_ORIGIN_NOT_ALLOWED` |
| `CSRF_TRUSTED_ORIGINS` | yes | — | `https://<API_HOST>` (Django admin forms) | Django admin login answers 403 |
| `STOREFRONT_BASE_URL` | yes, `https://` | — | `<STOREFRONT_ORIGIN>`; emailed links open `/verify-email`, `/reset-password`, `/revert-email`, `/unsubscribe`, `/account/orders/<id>` there | |
| `ADMIN_PORTAL_BASE_URL` | yes, `https://` | — | `<ADMIN_ORIGIN>`; staff emailed links open there | |
| `PUBLIC_API_BASE_URL` | yes, `https://` | — | `https://<API_HOST>`; the one-click unsubscribe header points here | |
| `EMAIL_HOST` | no | empty | SMTP relay host. Blank or unset: email delivery is off, messages stay `queued` in the outbox and nothing is sent (the MVP runs this way, §22) | No email reaches anyone |
| `EMAIL_PORT` | no | `587` | | |
| `EMAIL_HOST_USER` | no | empty | SMTP user | Relay rejects: mail ends `failed` |
| `EMAIL_USE_TLS` / `EMAIL_USE_SSL` | no | `true` / `false` | STARTTLS on 587; for implicit TLS on 465 set them the other way round | |
| `EMAIL_TIMEOUT` | no | `10` | SMTP timeout, seconds | |
| `DEFAULT_FROM_EMAIL` | yes when `EMAIL_HOST` is set | — | Sender on the §4 sending domain | Refuses to start when `EMAIL_HOST` is set and this is blank; a wrong domain lands in spam or is rejected |
| `EMAIL_REPLY_TO` | no | empty | Reply-to header | |
| `EMAIL_SEND_RATE_PER_MINUTE` | no | `60` | Messages per minute per worker process | Relay throttles or blocks |
| `MFA_BACKUP_CODE_KEY` | yes | — | Keys staff MFA backup-code hashes | Changing it voids every backup code (§19) |
| `MFA_BACKUP_CODE_KEY_ID` | no | `1` | Bump with the key | |
| `OTP_TOTP_ISSUER` | no | `Microworld` | Name in authenticator apps | |
| `MEDIA_ROOT` | yes in practice | inside the code tree | `/var/lib/microworld/media`. Keep this path: `deploy/backup.sh` and §17 use it | Uploads land in the code tree |
| `BACKUP_DIR` | yes in practice | inside the code tree | `/var/lib/microworld/backups`, the on-demand dumps (§17). Never under `MEDIA_ROOT` | Dumps land in the code tree |
| `BACKUP_KEEP` | no | `14` | Successful on-demand dumps kept; older ones are deleted. `0` or less refuses to start | |
| `AXES_FAILURE_LIMIT` / `AXES_COOLOFF_MINUTES` | no | `5` / `15` | Staff login lockout, counted per (username, client IP) pair and per client IP; never per username alone | |
| `AUTH_SESSION_IDLE_HOURS` / `AUTH_SESSION_ABSOLUTE_DAYS` | no | `12` / `7` | Staff session lifetimes | |
| `AUTH_MAX_ACTIVE_DEVICES` / `CUSTOMER_MAX_ACTIVE_DEVICES` | no | `3` / `5` | Concurrent sessions | |
| `AUTH_SESSION_LAST_USED_MINUTES` | no | `5` | How often a session's last-used time is written | |
| `JWT_ISSUER` / `JWT_AUDIENCE` | no | `microworld` / `microworld-api` | Token claims | Changing either invalidates every token |

`EMAIL_BACKEND` is ignored in production: with `EMAIL_HOST` set the SMTP backend is fixed, and without it delivery is off.

## 8. Reverse proxy contract

Samples: `deploy/nginx/microworld-api.conf` (server blocks) and `deploy/nginx/microworld-proxy.conf` (shared headers). They are validated with `nginx -t` on nginx 1.24, and exercised end to end in front of the production gunicorn.

**Install them only with `deploy/install-nginx.sh <API_HOST>`.** The script:
- writes the host name in;
- drops the `[::]` listen lines on a host without IPv6;
- runs `nginx -t` and reloads.

It regenerates the site file on every deploy, upgrade and rollback, so never edit `/etc/nginx/sites-available/microworld-api`. Local rules go in `/etc/nginx/snippets/microworld-local.conf`, which is included in the 443 server, created empty once and never overwritten. An example is an `/admin/` allow-list: a `location /admin/` block with `allow`/`deny` lines plus the same proxy lines as `location /`.

nginx must:
- **Terminate TLS** for `<API_HOST>`, and redirect plain HTTP to HTTPS, except:
  - `/health/` and `/ready/`, which answer over plain HTTP too, rate-limited to 5 per second per address with a burst of 20;
  - `/.well-known/acme-challenge/`, served from `/var/www/certbot` for certificate renewal.
- **Set or clear every forwarding header; pass none through from the client.**
  - Set `X-Forwarded-Proto` (`https` on 443, `http` on the port-80 probes), `X-Forwarded-For` and `X-Real-IP` (`$remote_addr`).
  - Clear `X-Forwarded-Host`, `X-Forwarded-Ssl`, `X-Forwarded-Protocol`, `Forwarded` and `Client-IP`.

  A client-supplied value would let a client pose as another address or claim a plain request was secure. With `NUM_PROXIES=1` the API trusts exactly this one hop, and gunicorn trusts only `X-Forwarded-Proto`. A forged `X-Forwarded-For` therefore cannot dodge a rate limit.
- **Send an allowed `Host`.**
  - On 443, pass the request's host (`$host`).
  - On the probe locations, always send `<API_HOST>`, so a load balancer probing by IP address is not rejected by `ALLOWED_HOSTS`. The port-80 server is the `default_server` for that reason.
  - **Refuse every other host name on 443 at the TLS handshake** (a `default_server` with `ssl_reject_handshake on`, nginx ≥ 1.19.4). A scanner hitting the bare IP, or a stray DNS name, then never reaches Django, which would log each one as an ERROR with a traceback. Probe the API over plain HTTP on port 80, never by IP over HTTPS.
- **Allow request bodies up to 6 MB** (`client_max_body_size 6m`). The largest upload is a 5 MB image.
- **Serve `/static/`** from `/srv/microworld/backend/staticfiles/` with a short cache (`expires 1h`). Only Django admin (`/admin/`) uses it, and its file names are not content-hashed.
- **Never serve `/var/lib/microworld/media`.** Every image reaches clients through API endpoints that check the product, brand or curated collection is public. The sample answers 404 on `/media/`.
- **Keep one-click unsubscribe requests out of the access log** (`/api/v1/notifications/unsubscribe/`). Their signed token is in the path. gunicorn keeps no access log of its own.
- Time out upstream requests at 60 s. gunicorn itself stops a request at 30 s.

**Caching:**
- Do not add caching headers to API responses in nginx. The API sets its own security headers: HSTS for one year with preload, `X-Content-Type-Options`, `X-Frame-Options: DENY`.
- The API sets `Cache-Control: public, max-age=60` on public catalogue reads.

**A load balancer or CDN in front.** Without extra configuration, every client appears to come from the load balancer's address, so rate limits and staff lockouts would hit everyone at once. Make nginx recover the client address from the balancer's header. Write this to `/etc/nginx/conf.d/microworld-realip.conf`, which applies to all servers and is never overwritten:

```nginx
set_real_ip_from <LB_CIDR>;        # repeat for each range the balancer or CDN uses
real_ip_header X-Forwarded-For;
real_ip_recursive on;
```

Then `nginx -t && systemctl reload nginx`. `NUM_PROXIES` stays `1`: nginx still passes one clean address. The balancer must append the client address to `X-Forwarded-For`, and should probe `/ready/` on port 80. Restrict ports 80 and 443 to `<LB_CIDR>` in the firewall, or a client could bypass the balancer.

## 9. Filesystem contract

| Path | Owner:group, mode | Contents | Backed up | Served |
|---|---|---|---|---|
| `/srv/microworld` | root:root 755 | The checkout at the release | no (re-fetch) | no |
| `/srv/microworld/.venv` | root:root 755 | Python virtual environment | no (rebuilt) | no |
| `/srv/microworld/.env.production` | root:microworld 640 | §7 file | **copy it to the encrypted off-host store after every change**; not in the nightly backup | never |
| `/etc/microworld/worker.env` | root:root 600 | `EMAIL_HOST_PASSWORD` | as above | never |
| `/var/lib/microworld/media` | microworld:microworld 750 | Uploaded product, brand, store and collection images, blog covers, and promotion campaign banners (`promotions/campaigns/`) | yes (§17) | never directly |
| `/var/lib/microworld/backups` | microworld:microworld 700, files 600 | On-demand database dumps `db-<STAMP>-<ID8>.dump`, the newest `BACKUP_KEEP` (§17); created by the job if missing | copy off-host with the nightly ones | never |
| `/srv/microworld/backend/staticfiles` | root:root 755 | `collectstatic` output | no (regenerated) | `/static/` |
| `/srv/microworld/logs` | microworld:microworld 755 | Must exist; unused in production | no | no |
| `/var/www/certbot` | root:root 755 | Certificate renewal challenges | no | `/.well-known/acme-challenge/` on port 80 |
| `/var/backups/microworld` | root:root 700 | Nightly dumps and media tarballs; `latest` (last backup's stamp); `upgrade_state` and `upgrade_env` during an upgrade | this is the backup | never |
| `/etc/systemd/system/microworld-*` | root 644 | Installed from `deploy/systemd/` by `deploy/install-units.sh`; **overwritten on every upgrade and rollback** | no | no |
| `/etc/systemd/system/microworld-*.d/*.conf` | root 644 | Your local tuning (drop-ins, §10); never overwritten | copy with the env file | no |
| `/etc/nginx/sites-available/microworld-api`, `/etc/nginx/snippets/microworld-proxy.conf` | root 644 | Installed by `deploy/install-nginx.sh`; **overwritten on every upgrade and rollback** | no | no |
| `/etc/nginx/snippets/microworld-local.conf`, `/etc/nginx/conf.d/microworld-realip.conf` | root 644 | Your local nginx rules; never overwritten | copy with the env file | no |
| PostgreSQL data directory | postgres | All business data and the cache table | yes (§17) | no |

## 10. Process model

Unit files: `deploy/systemd/`, installed by `deploy/install-units.sh`. The script also disables and removes any `microworld-*` unit the release no longer ships.

| Unit | User | Command | Copies | Restart | Stops by |
|---|---|---|---|---|---|
| `microworld-web.service` | `microworld` | gunicorn with `deploy/gunicorn.conf.py`: `core.wsgi:application` on `127.0.0.1:8000`, `WEB_CONCURRENCY` sync workers, 30 s request timeout, workers recycled every ~1000 requests | 1 unit | on failure | SIGTERM, 30 s graceful |
| `microworld-email-worker.service` | `microworld-mail` | `manage.py run_email_worker` | 1 (more are safe: a message is claimed by one worker at a time; delivery is at-least-once after the 10-minute stuck window) | always | SIGTERM: finishes the message in hand, returns the rest of its claimed batch to the queue, then exits |
| `microworld-job@<command>.service` | `microworld` | `manage.py <command>`, one run | — | no (oneshot) | runs to completion |
| `microworld-*.timer` | — | start the jobs (§13) and the backup (§17) | — | — | — |
| `microworld-backup.service` | root | `deploy/backup.sh` | — | no | runs to completion |

- Every unit sets `NoNewPrivileges`, a private `/tmp`, a read-only `/usr`, `/boot` and `/etc`, and hides `/home` and `/root`.
- The application units also set `ENVIRONMENT=production`; the backup unit needs none.
- **Tuning is done with drop-ins, never by editing the unit files.** Those are overwritten on every upgrade and rollback. For example, `systemctl edit microworld-web` holds `[Service]` / `Environment=WEB_CONCURRENCY=5`, and `systemctl edit microworld-backup` holds `[Service]` / `Environment=BACKUP_KEEP_DAYS=30`.

**Logs** go to stdout/stderr and the systemd journal only. Production does not write the application's log file, because several processes rotating one file lose lines.
- Each application line is one event: `[LEVEL] <UTC timestamp> request_id=<id> logger=<name> msg=<message>`.
- gunicorn's own error lines read `[<local time>] [<pid>] [LEVEL] <message>`. gunicorn keeps no access log; nginx's is the only one.
- The journal stores everything at priority `info`, so find errors by the `[ERROR]` and `[CRITICAL]` markers, not with `journalctl -p` (§19).
- Tokens, codes, passwords and email bodies are never logged. Email links carry their token in the URL fragment, which never reaches the server; the one-click unsubscribe path is excluded from nginx's access log.

**The email worker:**
- It polls every 5 s when idle.
- It retries a failed send at 1 min, 5 min, 30 min, 2 h and 6 h, then marks it `failed`.
- It re-queues any message a crashed worker left in `sending` for over 10 minutes.
- It never sends a security email after the link or code inside it would have expired.
- While the worker is stopped, mail simply waits in the queue.

## 11. Deploy sequence

Run after §5 and §6, in order, from `/srv/microworld`.

```bash
cd /srv/microworld

# 1. Python environment and bytecode (the service users cannot write bytecode into
#    this root-owned tree, so it is compiled here)
[ -x .venv/bin/python ] || python3.12 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements/production.txt
.venv/bin/python -m compileall -q backend

# 2. Environment files (created only if absent)
[ -f .env.production ] || install -m 640 -o root -g microworld deploy/env.production.example .env.production
[ -f /etc/microworld/worker.env ] || install -m 600 -o root -g root deploy/worker.env.example /etc/microworld/worker.env
```

**Step 3: fill `.env.production`.** Fill every value from §1 and §7, following §7's writing rules, with an editor or by writing the file directly; never pass secrets as command-line arguments. Leave `/etc/microworld/worker.env` **blank** until the §4 step 1 rotation is confirmed.

```bash
# 4. Gate: no required value left blank
! grep -nE '^(SECRET_KEY|ALLOWED_HOSTS|DB_PASSWORD|CORS_ALLOWED_ORIGINS|CSRF_TRUSTED_ORIGINS|STOREFRONT_BASE_URL|ADMIN_PORTAL_BASE_URL|PUBLIC_API_BASE_URL|MFA_BACKUP_CODE_KEY)=$' .env.production

# 5. Settings check
deploy/manage.sh check --deploy --fail-level WARNING

# 6. Database schema (creates pg_trgm), then the cache table
deploy/manage.sh migrate --noinput
deploy/manage.sh createcachetable

# 7. Endpoint registry (the API's permission metadata), then validate it
deploy/manage.sh sync_policy_registry --by system --identifier "deploy-v<VERSION>"
deploy/manage.sh validate_policy_engine --strict

# 8. Static files, written as root so the web process cannot alter them; then the units
(cd backend && ENVIRONMENT=production ../.venv/bin/python manage.py collectstatic --noinput)
deploy/install-units.sh

# 9. nginx, then certificate renewal through nginx instead of standalone
deploy/install-nginx.sh <API_HOST>
certbot reconfigure --cert-name <API_HOST> --webroot --webroot-path /var/www/certbot --deploy-hook "systemctl reload nginx"

# 10. Start the API and every timer except the account purge and the stock alerts (see step 11)
systemctl enable --now microworld-web.service
systemctl enable --now $(ls deploy/systemd/*.timer | xargs -n1 basename | grep -v -e purge-expired-tokens -e send-stock-alerts)
```

**Step 11: only after the §4 step 1 rotation is confirmed.** Put `EMAIL_HOST_PASSWORD` in `/etc/microworld/worker.env` first (§7). This starts the email worker, the account-purge timer and the back-in-stock alert timer. The purge deletes customer accounts left unverified for 7 days, which is only fair once verification emails can actually be sent; the alerts are marked sent when queued, so they must not run while nothing sends the mail.

```bash
grep -q "^EMAIL_HOST_PASSWORD='[^']" /etc/microworld/worker.env \
  && systemctl enable --now microworld-email-worker.service microworld-purge-expired-tokens.timer microworld-send-stock-alerts.timer
```

Expected:
- Step 4 prints nothing: `grep` finds no blank line, and the `!` makes that a success.
- Step 5 prints `System check identified no issues (0 silenced).`.
- Step 6 ends without error, and `createcachetable` prints nothing (on a re-run, `Cache table 'microworld_cache' already exists.`).
- Step 7 prints `Sync complete: <N> succeeded, 0 failed.` and `Policy Engine Validation Passed`.
- Step 8 prints `<N> static files copied to '/srv/microworld/backend/staticfiles'.` (on a re-run, `0 static files copied … <N> unmodified.`), then `units installed from /srv/microworld/deploy/systemd`.
- Step 9 prints `test is successful`, then `nginx site installed for <API_HOST>`, then certbot's report of a successful simulated renewal.
- Then run §16.

`deploy/manage.sh <command>` runs any management command as `microworld` with production settings. Use it for every other command in this document.

## 12. First-boot bootstrap

Once, on a new database. The admin portal must be live (§4 step 6); these steps are done through it.

1. **Create the first superadmin (once).** The command prints a temporary password once. Send it to a root-only file, never to a terminal or an agent transcript:
   ```bash
   (umask 077; /srv/microworld/deploy/manage.sh bootstrap_superadmin --username <SUPERADMIN_USERNAME> --email <SUPERADMIN_EMAIL> --display-name "Store owner" > /root/microworld-superadmin.txt 2>&1)
   grep -c 'created' /root/microworld-superadmin.txt
   ```
   Expected: `1`. A human reads the file, hands the password to the owner over a private channel, and deletes the file with `shred -u /root/microworld-superadmin.txt`. Re-running the command creates no second account.
2. **The owner signs in to the admin portal and:**
   - changes the temporary password (forced);
   - enrolls an authenticator app (mandatory for the superadmin) and stores the ten backup codes shown once;
   - verifies their email address with the portal's resend button (`POST /api/v1/auth/me/email/verify/resend/`).

   The API enforces the first two steps, in that order: until the password is changed every other staff call answers 403 `AUTH_PASSWORD_CHANGE_REQUIRED`, and until a superadmin has enrolled an authenticator it answers 403 `AUTH_MFA_ENROLLMENT_REQUIRED`. Enrolment asks for the current password.

   The verification needs the email worker running (§11 step 11). If the link does not arrive, see §19.
3. **Prove outbound email.** The superadmin sends a test email from the admin portal (`POST /api/v1/notifications/admin/test-email/`, no body). It goes to their own verified address. Check that it arrives, and that its headers show SPF, DKIM and DMARC `pass`.
4. **Each admin account** the owner creates verifies its own email the same way. Until an address is verified, that account cannot reset its password by email.

## 13. Scheduled jobs

All times are Nepal time (`Asia/Kathmandu`, UTC+05:45). The timers name the zone, so the host clock may stay UTC.

| Timer | Runs | When | What it does | Success line in its journal | If missed |
|---|---|---|---|---|---|
| `microworld-purge-expired-tokens` | `purge_expired_tokens` | 03:15 daily | Deletes expired email links, login codes and trusted devices, and customer accounts never verified within 7 days that have no orders. **Enabled only with the email worker** (§11 step 11) | `Purged staff_tokens=…` | Caught up at next boot |
| `microworld-prune-email-log` | `prune_email_log` | 03:30 daily | Deletes finished email records older than 365 days | `Removed <N> email(s) older than 365 days.` | Caught up at next boot |
| `microworld-prune-activity-events` | `prune_activity_events` | 03:45 daily | Deletes customer activity records older than 365 days | `Pruned <N> activity event(s) older than 365 days.` | Caught up at next boot |
| `microworld-send-stock-alerts` | `send_stock_alerts` | every 30 min (:05, :35) | Queues one email per pending back-in-stock alert whose item is on sale and in stock again, and marks it sent. **Enabled only with the email worker** (§11 step 11) | `Queued <N> back-in-stock alert(s).` | Caught up at next boot; a late run only delays the emails |
| `microworld-snapshot-stock-at-risk` | `snapshot_stock_at_risk` | 23:55 daily | Stores the day's closing count of low-stock variants; the admin report shows it as "yesterday" | `Stock at risk on <date>: <N>.` | That day shows `null` in the report. **Not** caught up after midnight: a late run would store the wrong day |
| `microworld-backup` | `deploy/backup.sh` | 02:30 daily | §17 | `backup <STAMP> complete: /var/backups/microworld` | Caught up at next boot |
| `microworld-run-backups` | `run_backups` | every minute | Runs the on-demand database backup a superadmin queued from the admin portal, then keeps the newest `BACKUP_KEEP` dumps (§17). Exits at once when nothing is queued; exits 1 (unit failed) when the run fails | `Backup <ID> written: db-<STAMP>-<ID8>.dump (<N> bytes).` | The queued run waits for the next minute |

- **Running by hand.** Each job is safe to run by hand: `systemctl start microworld-job@<command>.service`, which returns when the job finishes, or `/srv/microworld/deploy/manage.sh <command>`.
- **The snapshot.** Run `snapshot_stock_at_risk` by hand only before midnight Nepal time. A second run the same day overwrites that day's figure.
- **Image widths (not scheduled).** New product images get their WebP copies (`?w=`) at upload. After upgrading to the release that introduced them, or after restoring media (§17), run `/srv/microworld/deploy/manage.sh build_image_derivatives` once; it prints `Wrote <N> image cop(ies) for <M> image(s); <S> skipped; 0 failed.` and is safe to repeat. Skipped images are over the 40-megapixel upload limit (older uploads); they are served without `?w=` copies.
- **Checking the schedule.** `systemctl list-timers 'microworld-*'`.

## 14. Upgrade sequence

Read the release notes (the new version's `CHANGELOG.md` section) first. **Breaking** changes and new required variables are listed there. The API is down from step 2 to step 7, usually under two minutes plus migration time.

```bash
cd /srv/microworld
STATE=/var/backups/microworld/upgrade_state

# 1. Fresh backup, then record where to roll back to. Written only after a new backup
#    succeeded, and only by the first attempt of an upgrade.
[ -f "$STATE" ] || {
  BEFORE="$(cat /var/backups/microworld/latest 2>/dev/null || true)"
  systemctl start microworld-backup.service \
    && AFTER="$(cat /var/backups/microworld/latest)" \
    && [ -n "$AFTER" ] && [ "$AFTER" != "$BEFORE" ] \
    && cp -p .env.production /var/backups/microworld/upgrade_env \
    && printf 'previous=%s\nbackup=%s\n' "$(git rev-parse HEAD)" "$AFTER" > "$STATE.tmp" \
    && mv "$STATE.tmp" "$STATE"
}
cat "$STATE"
```

Expected: two lines, `previous=<40-character SHA>` and `backup=<STAMP>`. If `cat` reports no such file, the backup failed: stop.

```bash
# 2. Stop the API, the worker, the timers and any job in progress
systemctl stop microworld-web.service microworld-email-worker.service
systemctl stop 'microworld-*.timer' 'microworld-job@*.service'

# 3. The new release
git fetch --tags
git checkout --detach v<VERSION>
cat VERSION

# 4. Did the environment contract change? Add new variables to .env.production now.
git diff "$(sed -n 's/^previous=//p' "$STATE")" HEAD -- deploy/env.production.example deploy/worker.env.example

# 5. Dependencies, bytecode, settings check, schema, cache table, registry, static files
.venv/bin/pip install -r requirements/production.txt
.venv/bin/python -m compileall -q backend
deploy/manage.sh check --deploy --fail-level WARNING
deploy/manage.sh migrate --noinput
deploy/manage.sh createcachetable
deploy/manage.sh sync_policy_registry --by system --identifier "deploy-v<VERSION>"
deploy/manage.sh validate_policy_engine --strict
(cd backend && ENVIRONMENT=production ../.venv/bin/python manage.py collectstatic --noinput)

# 6. Units and nginx as this release defines them (retires units it no longer ships)
deploy/install-units.sh
deploy/install-nginx.sh <API_HOST>

# 7. Start again
systemctl start microworld-web.service
systemctl enable --now $(ls deploy/systemd/*.timer | xargs -n1 basename | grep -v -e purge-expired-tokens -e send-stock-alerts)
if systemctl is-enabled -q microworld-email-worker.service; then
  systemctl start microworld-email-worker.service
  systemctl enable --now microworld-purge-expired-tokens.timer microworld-send-stock-alerts.timer
fi
```

Then run §16. **When every line passes, the upgrade is finished:** `rm /var/backups/microworld/upgrade_state /var/backups/microworld/upgrade_env`. If any step fails, stop and go to §18. The state file tells §18 where to return.

**Upgrading from 0.3.0 to 0.4.0.** At step 4, add `BACKUP_DIR=/var/lib/microworld/backups` and `BACKUP_KEEP=14` to `.env.production` (§7); without `BACKUP_DIR` the on-demand dumps land in the code tree. `EMAIL_HOST` and `DEFAULT_FROM_EMAIL` may now be left blank: if you set `EMAIL_HOST=localhost` only to satisfy 0.3.0, blank both, so the worker stops trying a relay that does not exist (§22). Step 5 applies four new migrations (`content` 0003–0004, `backups` 0001, `inventory` 0007, `customers` 0008; the last two only add indexes). Step 6 installs the new `microworld-run-backups` timer, and step 7 enables it.

**Upgrading from 0.4.0 to 1.0.0.** No environment variable is added or removed, and no unit or timer changes. Step 5 installs updated dependencies (`django-axes` 9.1.0, `django-otp` 1.8.0, `psycopg` 3.3.10) and applies eight migrations: `content` 0006 and `promotions` 0004 add a table and two columns; `authenticate` 0008, `content` 0005, `customers` 0009, `inventory` 0008, `orders` 0007 and `promotions` 0003 only drop and create indexes. Each index drop briefly locks its table, so on a large database run the upgrade outside peak hours. Every migration is reversible, and §18 applies unchanged. Campaign banner uploads are written under `MEDIA_ROOT/promotions/campaigns/`, which the existing media permissions and backups (§9, §17) already cover. With `EMAIL_HOST` blank, the step 5 settings check now passes; under 0.4.0 it failed on `mail.E001` and had to be read past.

## 15. Health endpoints

Both are public and exempt from the API's rate limits. nginx caps each address at 5 per second, burst 20. Both answer over plain HTTP and HTTPS without a redirect, and ignore the `Host` a load balancer sends.

| Path | Checks | Success (exact body) | Failure |
|---|---|---|---|
| `GET /health/` | The process answers | `200` `{"status":"ok","version":"<VERSION>"}` | no answer, or 502 from nginx |
| `GET /ready/` | The process can reach PostgreSQL | `200` `{"status":"ready"}` | `503` `{"status":"not ready"}` |

A load balancer should route on `/ready/` and alert on `/health/`.

## 16. Verification checklist

Each command is followed by its expected output.

```bash
systemctl is-active microworld-web
#   active
systemctl is-active microworld-email-worker
#   active     (before §11 step 11: "inactive", with exit status 3, which is expected)
systemctl list-timers 'microworld-*' --no-pager | grep -c 'microworld-'
#   6          (before §11 step 11: 4)
curl -sS https://<API_HOST>/health/; echo
#   {"status":"ok","version":"<VERSION>"}
curl -sS https://<API_HOST>/ready/; echo
#   {"status":"ready"}
curl -sS -o /dev/null -w '%{http_code}\n' http://<API_HOST>/health/
#   200
curl -sS -o /dev/null -w '%{http_code} %{redirect_url}\n' http://<API_HOST>/api/v1/inventory/public/navigation/
#   301 https://<API_HOST>/api/v1/inventory/public/navigation/
curl -sSI https://<API_HOST>/api/v1/inventory/public/navigation/ | grep -iE '^(HTTP/|strict-transport-security|cache-control|x-frame-options|x-content-type-options):?' | tr -d '\r'
#   HTTP/2 200
#   strict-transport-security: max-age=31536000; includeSubDomains; preload
#   cache-control: public, max-age=60
#   x-frame-options: DENY
#   x-content-type-options: nosniff
#   (header names may be capitalised differently, and their order may differ)
curl -sS -o /dev/null -w '%{http_code}\n' https://<API_HOST>/media/
#   404
curl -sS -o /dev/null -w '%{http_code}\n' https://<API_HOST>/api/v1/auth/me/
#   401
curl -sS -o /dev/null -w '%{http_code}\n' https://<API_HOST>/static/admin/css/base.css
#   200
systemctl start microworld-job@prune_email_log.service && journalctl -u microworld-job@prune_email_log --since -5min --no-pager | grep -c 'older than 365 days'
#   1   (or more)
journalctl -u microworld-web -u microworld-email-worker --since -10min --no-pager | grep -cE '\[(ERROR|CRITICAL)\]'
#   0   (grep exits 1 when it counts 0; that is the expected result)
```

After a first deploy, also complete §12 step 3, the test email.

## 17. Backup and restore

**What is backed up:**
- Nightly at 02:30 Nepal time, `deploy/backup.sh` writes two files to `/var/backups/microworld/`:
  - `db-<STAMP>.dump`, a PostgreSQL custom-format dump of `microworld`;
  - `media-<STAMP>.tar.gz`, all of `/var/lib/microworld/media`.
- It records the stamp in `latest` and keeps 14 days; change that with a drop-in (§10).
- A failed run leaves no partial files.

**On-demand database backups.** A superadmin can press "Back up now" in the admin portal (`POST /api/v1/backups/admin/runs/`). The `microworld-run-backups` timer (§13) picks the request up within a minute and, as the `microworld` user, writes `db-<STAMP>-<ID8>.dump` to `/var/lib/microworld/backups/` (`BACKUP_DIR`): a custom-format `pg_dump` of the database only, mode 600. The portal shows each run's outcome, file name, size and SHA-256; it never offers the file. The newest 14 (`BACKUP_KEEP`) successful dumps are kept. They do not replace the nightly backup, and the upgrade sequence (§14) still takes its own.
- Check a copied file against the portal: `sha256sum /var/lib/microworld/backups/db-<STAMP>-<ID8>.dump`.
- Restore one exactly like a nightly dump below, feeding it on stdin: `... pg_restore --no-owner --role=microworld --dbname=microworld < /var/lib/microworld/backups/db-<STAMP>-<ID8>.dump`. It holds no media; leave the media directory as it is, or restore the nightly media tarball nearest in time.

**Off-host copies:**
- Copy `/var/backups/microworld` and `/var/lib/microworld/backups` off the host daily, **encrypted** (restic, borg, or gpg): the dumps hold customer details and password hashes.
- Copy the two environment files, the drop-ins and the local nginx files there after every change.

**Not backed up:** the checkout and virtual environment (re-fetch the release), and the unit and nginx files the scripts install (they are in `deploy/`).

**Restore.** This replaces all current data.
- The database is dropped and created again, so no table from a newer release is left behind.
- The dump is read by this root shell and fed to `pg_restore` on stdin; the `postgres` user cannot open the root-only file itself.
- The checked-out code must be the release that wrote the backup, or newer.

```bash
cd /srv/microworld
STAMP=<STAMP>
systemctl stop microworld-web.service microworld-email-worker.service
systemctl stop 'microworld-*.timer' 'microworld-job@*.service' microworld-backup.service
runuser -u postgres -- dropdb --force --if-exists microworld
runuser -u postgres -- createdb --owner=microworld --encoding=UTF8 --template=template0 microworld
runuser -u postgres -- pg_restore --no-owner --role=microworld --dbname=microworld < /var/backups/microworld/db-$STAMP.dump
find /var/lib/microworld/media -mindepth 1 -delete
tar --extract --gzip --file /var/backups/microworld/media-$STAMP.tar.gz --directory /var/lib/microworld/media
chown -R microworld:microworld /var/lib/microworld/media
# Bring the restored schema and registry up to the code that is checked out
deploy/manage.sh migrate --noinput
deploy/manage.sh createcachetable
deploy/manage.sh sync_policy_registry --by system --identifier "restore-$STAMP"
deploy/manage.sh validate_policy_engine --strict
systemctl start microworld-web.service
systemctl enable --now $(ls deploy/systemd/*.timer | xargs -n1 basename | grep -v -e purge-expired-tokens -e send-stock-alerts)
if systemctl is-enabled -q microworld-email-worker.service; then
  systemctl start microworld-email-worker.service
  systemctl enable --now microworld-purge-expired-tokens.timer microworld-send-stock-alerts.timer
fi
```

Expected:
- `pg_restore` prints nothing and exits 0.
- `validate_policy_engine` prints `Policy Engine Validation Passed`.
- Then run §16.

**Test a restore monthly** into a scratch database; the live one is untouched:

```bash
runuser -u postgres -- dropdb --if-exists microworld_restore_test
runuser -u postgres -- createdb --owner=microworld --encoding=UTF8 --template=template0 microworld_restore_test
runuser -u postgres -- pg_restore --no-owner --role=microworld --dbname=microworld_restore_test < /var/backups/microworld/db-$(cat /var/backups/microworld/latest).dump
runuser -u postgres -- psql -d microworld_restore_test -tAc "SELECT count(*) FROM authenticate_user;"
runuser -u postgres -- dropdb microworld_restore_test
```

Expected: `pg_restore` exits 0, and the count is 1 or more.

## 18. Rollback

Use this to return to the release recorded in `/var/backups/microworld/upgrade_state` (§14 step 1). If that file is missing, no upgrade is in progress and there is nothing to roll back.

```bash
cd /srv/microworld
STATE=/var/backups/microworld/upgrade_state
PREVIOUS="$(sed -n 's/^previous=//p' "$STATE")"
BACKUP="$(sed -n 's/^backup=//p' "$STATE")"
echo "previous=$PREVIOUS backup=$BACKUP"

# 1. Stop everything
systemctl stop microworld-web.service microworld-email-worker.service
systemctl stop 'microworld-*.timer' 'microworld-job@*.service'

# 2. Did the failed release add migrations?
git diff --stat "$PREVIOUS" HEAD -- 'backend/*/migrations/*'
```

**Step 3 depends on step 2's output.**
- **Output is empty (no migrations):** a code-only rollback. It is safe and keeps all data. Continue with steps 4 and 5.
- **Output lists migration files:** the old code may not run against the new schema. Do step 4, then restore the recorded backup with §17's restore, using `STAMP=$BACKUP`. §17 restarts everything, so skip step 5. **Every write since that backup is lost** (orders, payments, sign-ups), so a human must approve it first (§21). Where the failed release's notes name a supported down-migration, use that instead of the restore.

```bash
# 4. The previous code, its environment file, dependencies, static files, units and nginx
git checkout --detach "$PREVIOUS"
cp -p /var/backups/microworld/upgrade_env .env.production
.venv/bin/pip install -r requirements/production.txt
.venv/bin/python -m compileall -q backend
(cd backend && ENVIRONMENT=production ../.venv/bin/python manage.py collectstatic --noinput)
deploy/install-units.sh
deploy/install-nginx.sh <API_HOST>

# 5. Code-only rollback: re-sync the registry to this code, then start
deploy/manage.sh sync_policy_registry --by system --identifier "rollback-$PREVIOUS"
deploy/manage.sh validate_policy_engine --strict
systemctl start microworld-web.service
systemctl enable --now $(ls deploy/systemd/*.timer | xargs -n1 basename | grep -v -e purge-expired-tokens -e send-stock-alerts)
if systemctl is-enabled -q microworld-email-worker.service; then
  systemctl start microworld-email-worker.service
  systemctl enable --now microworld-purge-expired-tokens.timer microworld-send-stock-alerts.timer
fi
```

Run §16, then `rm /var/backups/microworld/upgrade_state /var/backups/microworld/upgrade_env`. Never move or delete a tag to "fix" a release. The fix for a bad release is the next patch release.

## 19. Operations runbook

**Logs.** Follow one unit with `journalctl -u microworld-web -f`. The worker is `-u microworld-email-worker`, and the jobs are `-u 'microworld-job@*'`. Find errors with `journalctl -u microworld-web --since today --no-pager | grep -E '\[(ERROR|CRITICAL)\]'`; `journalctl -p err` does not see them (§10). Every API response carries an `X-Request-ID` header; search for it with `journalctl -u microworld-web --no-pager | grep '<id>'`.

**Restarts.** Restart the API with `systemctl restart microworld-web`, or gracefully (new workers, no dropped requests) with `systemctl reload microworld-web`. Restart the worker with `systemctl try-restart microworld-email-worker`, which does nothing if it is not running; it finishes its current message first.

**Email.**
- Mail stuck in `queued`: the worker is down or cannot reach the relay. Check `systemctl status microworld-email-worker` and its journal.
- Mail ending `failed`: an administrator reads the delivery log in the admin portal (`GET /api/v1/notifications/admin/emails/?status=failed`). Each entry carries the error.
- A failed order or announcement email can be retried from the portal. A failed security email cannot, by design; the person asks again.

**Locked-out superadmin.** Write the command's output to a root-only file, as in §12:
```bash
(umask 077; /srv/microworld/deploy/manage.sh reset_superadmin_password --username <SUPERADMIN_USERNAME> > /root/microworld-reset.txt 2>&1)
```
- It generates a temporary password when `--password` is not given, forces a change at next login, signs out every session, and restores a blocked superadmin.
- For a lost authenticator **and** every backup code, `/srv/microworld/deploy/manage.sh reset_superadmin_mfa --username <SUPERADMIN_USERNAME>` removes the second factor so the owner can enroll again.
- Both are recorded in the audit log. A human handles the file and shreds it.

**Rotating secrets.** Edit `/srv/microworld/.env.production` or `/etc/microworld/worker.env`, then copy it off-host (§17).

| Secret | Steps | What breaks |
|---|---|---|
| `SECRET_KEY` | Put the old value first in `SECRET_KEY_FALLBACKS`, set the new `SECRET_KEY`, then `systemctl restart microworld-web && systemctl try-restart microworld-email-worker`. Remove the old value after 90 days | Every staff and customer session ends (sign in again). Unsubscribe links already sent keep working while the old key stays in the fallbacks. Pending reset, verify and code emails are unaffected |
| `MFA_BACKUP_CODE_KEY` | Set a new value, bump `MFA_BACKUP_CODE_KEY_ID`, `systemctl restart microworld-web` | Every staff backup code stops working; staff regenerate them in the admin portal (needs their authenticator) |
| `DB_PASSWORD` | `systemctl stop 'microworld-*.timer'`; set the new password with the §5 `read`/`printf` lines; update the file; `systemctl restart microworld-web && systemctl try-restart microworld-email-worker`; start the timers with the §14 step 7 lines | Requests fail for the seconds between `ALTER ROLE` and the restart |
| `EMAIL_HOST_PASSWORD` | Change it at the provider, update `/etc/microworld/worker.env`, `systemctl try-restart microworld-email-worker` | Mail queues and retries during the gap |
| TLS certificate | Renewed automatically by `certbot.timer` through the webroot; check with `certbot renew --dry-run` (no downtime) | — |

**Failure signatures:**

| Symptom | Cause | Fix |
|---|---|---|
| A process exits with `ENVIRONMENT is unset or invalid` | Started without `ENVIRONMENT=production` | Use the unit files or `deploy/manage.sh` |
| `Required setting(s) empty: <NAMES>` or `UndefinedValueError: <NAME> not found` | A required §7 value is blank or missing | Fill it and restart |
| `ImproperlyConfigured: <NAME> must be an https:// URL` | A link base is http | Use the https origin |
| `ImproperlyConfigured: CACHE_BACKEND is LocMemCache` | Per-process cache with several workers | Use the database cache (§7) |
| `relation "microworld_cache" does not exist` | Cache table missing | `deploy/manage.sh createcachetable` |
| `PermissionError` on `/srv/microworld/logs` at start | Directory missing | §6 `install -d` line |
| Browser: too many redirects | nginx not setting `X-Forwarded-Proto` | Reinstall with `deploy/install-nginx.sh` |
| Every request answers 400 | `Host` not in `ALLOWED_HOSTS` | Fix `ALLOWED_HOSTS` |
| Load balancer marks the node down with 400 | Probing a path other than `/health/` or `/ready/` with an IP `Host` | Probe `/ready/` |
| Browser CORS error, or customer login or refresh 403 `CUSTOMERS_ORIGIN_NOT_ALLOWED` | Frontend origin missing from `CORS_ALLOWED_ORIGINS` | Add the exact origin (scheme, host, port) |
| All users get 429, or staff are locked out together | `NUM_PROXIES` not 1, or a load balancer in front without the §8 real-IP settings | §7, §8 |
| 413 on image upload | nginx body limit | `client_max_body_size 6m` |
| 502 from nginx | gunicorn down | `systemctl status microworld-web`; the journal shows why |
| `/ready/` 503 | PostgreSQL down or credentials wrong | `systemctl status postgresql@16-main` (plain `postgresql` shows "active" even when the cluster is down); `DB_*` |
| Emails in spam | SPF, DKIM or DMARC missing or failing | §4 step 3; read the test email's headers |
| Report shows yesterday's stock at risk as null | The 23:55 snapshot did not run | `systemctl status microworld-snapshot-stock-at-risk.timer` |
| `pg_restore: error: could not open input file` | The dump was passed as a path to a `postgres` process | Feed it on stdin, as in §17 |
| An on-demand backup stays `queued` in the portal | `microworld-run-backups.timer` is not enabled | `systemctl enable --now microworld-run-backups.timer` |
| An on-demand backup ends `failed` with "see the server log" | `pg_dump` could not connect or write | `journalctl -u microworld-job@run_backups --since today` shows pg_dump's message |

## 20. Security posture

- **Transport.** HTTPS only, with HSTS for one year (preload), and nginx terminates TLS. gunicorn listens on the loopback only and trusts one scheme header from it. PostgreSQL is local and not exposed. nginx sets or clears every forwarding header, so a forged client address or scheme is ignored.
- **Surfaces:**
  - staff JWTs for the admin portal;
  - customer JWTs for the storefront, a separate surface that rejects staff tokens;
  - a public read-only catalogue, plus public account endpoints (register, login, reset) that never reveal whether an address has an account;
  - refresh tokens and customer trusted-device secrets in `Secure; HttpOnly; SameSite=Lax` cookies, and the customer endpoints that read or set them (login, login/verify, refresh, logout) require an allowed `Origin`;
  - rate-limited health probes.
- **Second factor.** Authenticator MFA is mandatory for the superadmin and optional for admins. It comes with ten single-use backup codes, hashed under their own key. Customers get an emailed code on a new device. Django admin (`/admin/`) also requires the authenticator.
- **Brute force.** Per-IP and per-account rate limits live in the shared cache. Staff logins lock after 5 failures; second-factor attempts lock after 5 failures in 15 minutes.
- **Secrets.**
  - The environment file is root-owned and group-readable by the service users only.
  - The SMTP password is in a root-only file given to the worker alone, which runs as its own user, so the API process cannot read it from `/proc`.
  - Passwords are hashed with Argon2.
  - Email links and codes are stored only as hashes and are created at send time, so the database never holds a usable link.
  - Tokens and codes are kept out of the logs (§10). The database password never appears in the process list or shell history (§5).
- **Least privilege.** Services run as unprivileged users with `NoNewPrivileges`. Only the nightly backup runs as root, sandboxed; the on-demand backup runs as `microworld`, with its database role. Its dumps are never served: the API can queue one and read its checksum, never download it. Static files are root-owned, so the web process cannot change what nginx serves. Uploaded files are content-checked and never served directly.
- **Audit.** Staff changes are written to an append-only audit log, which is never deleted.
- **Accepted risks:**
  - the worker uses the same database role as the API;
  - `/admin/` is reachable from the internet behind the authenticator (restrict it with the §8 local snippet if you can);
  - the public product-view counter can be inflated within its rate limit.

## 21. Agent decision rules

1. Execute steps in the order written. **If any command exits non-zero (except where "Expected" says it will), or its output differs from "Expected", stop and report.** Do not improvise a fix, skip a step or retry blindly.
2. Do not write `EMAIL_HOST_PASSWORD`, start the email worker, or enable the purge or stock-alert timer until a human confirms the §4 step 1 rotation.
3. Ask a human before:
   - restoring a backup or rolling back across migrations (data loss);
   - changing `SECRET_KEY`, `MFA_BACKUP_CODE_KEY`, `JWT_ISSUER` or `JWT_AUDIENCE`;
   - deleting anything under `/var/lib/microworld` or `/var/backups/microworld`;
   - any action not in this document.
4. **Never run in production:**
   - `seed_demo_data`, `seed_demo_*` or `reset_dev_data` (each refuses unless `DEBUG` is on);
   - `flush`;
   - `makemigrations`;
   - `migrate <app> zero`;
   - `createsuperuser` (use `bootstrap_superadmin`);
   - any `git push`, `git tag` or commit, or any edit inside `/srv/microworld` other than the env file.
5. Deploy tags only (`vN.M.P`), never a branch or a bare commit.
6. Never print, log, commit or paste secrets, the environment files, or the output of `bootstrap_superadmin` or `reset_superadmin_password`. Those two write to root-only files that a human handles (§12, §19).
7. Never set `THROTTLE_SINGLE_WORKER=true` with more than one gunicorn worker.
8. **Success** is every §16 line matching its expected output. Report the version from `/health/`, the time, and any deviation.

## 22. Gaps

- **Upgrades take the API down** for their duration (§14). Zero-downtime upgrades would need side-by-side release directories, which this contract does not provide yet.
- **Single host.** No high availability, container image or orchestration. A second API host could share PostgreSQL and the database cache, but media is on local disk and would need shared storage first.
- **No monitoring or alerting.** Only the §15 probes exist. Error-rate, disk, certificate-expiry and email-queue alerts are the operator's to add.
- **Backups stay on the host** until you copy them off (§17). The environment files, drop-ins and local nginx files are not in them.
- **The frontends are out of scope.** The storefront and admin portal deploy separately; this document fixes only their origins (§1) and the shared-domain requirement (§4). First boot (§12) needs the admin portal; there is no API-only procedure here.
- **Rotating `SECRET_KEY` signs everyone out.** Tokens are signed with the current key only; the fallbacks cover unsubscribe links, not sessions.
- **The MVP sends no email.** The owner sells over WhatsApp, and the storefront offers no shopper accounts (2026-12-08). Leave `EMAIL_HOST` and `DEFAULT_FROM_EMAIL` blank (§7, optional since 2026-12-09), and skip §11 step 11 and §12 steps 3–4; the email verification in §12 step 2 is skipped with them. Queued emails wait in the outbox and are never sent, even if the worker is started: it logs `Email delivery is off` and claims nothing. Setting `EMAIL_HOST` later sends what is still queued, so cancel stale mail from the admin portal's delivery log first if it should not go out. Without a verified address, a staff member cannot reset their own password by email: a superadmin resets it from the admin portal (`POST /api/v1/auth/users/<id>/reset-password/`). This follows from the owner's no-email decision (ROADMAP.md §21.1).
- **The audit log is never pruned.** Its retention is an owner decision not yet taken; it grows slowly.
- **The application needs a `logs/` directory** in the checkout at start-up, even though production writes nothing there (§6).
- **What has been exercised, and what has not.**
  - Exercised:
    - the nginx sample, with `nginx -t` on 1.24, both with and without the IPv6 lines, and end to end in front of the production gunicorn: probes by IP `Host`, the HTTPS redirect, and forged `X-Forwarded-*` headers ignored by the rate limits;
    - the settings, migrations from an empty database under a non-superuser owner, the jobs, and backup and restore, against PostgreSQL 16.
    - on Ubuntu 24.04 (systemd 255): `systemd-analyze verify` on the units, `systemd-analyze calendar` on every timer (23:55 Nepal time resolves to 18:10 UTC), and `deploy/install-units.sh`'s install-and-retire logic.
  - Not yet run on a live Ubuntu host: the units under a running systemd, `deploy/install-nginx.sh`, certbot and ufw. The first real deploy is their test; follow §21 rule 1 strictly there.
