<!-- Copy this file to the repository root as deploy.md and fill in. Delete this comment block.
     deploy.md is the deployer contract (CLAUDE.md §41.7): everything an operator or an
     autonomous deployer agent needs to provision, deploy, verify, upgrade, roll back,
     back up and operate the release WITHOUT reading the source.

     Rules:
     - Keep all 22 sections, in this order, with these headings. `/release` checks the set.
       A section that does not apply says why in one line; it is never deleted.
     - Exempt from the §19.2 metadata header and Change History (§41.9): the version and
       date live in the title line, and CHANGELOG.md is the history.
     - Write for a reader with no source access. Every command is copy-paste runnable on a
       fresh host, in the order given, and safe to re-run (idempotent) unless marked.
     - Name real values: paths, users, unit names, ports, variable names. Placeholders only
       for what the deployer supplies (§1), always written <LIKE_THIS>.
     - Cross-references elsewhere in the tree use the form `deploy.md §N (Section name)`,
       so a renumbering is greppable.
     - Refreshed by every `/release`. A deploy.md that does not match the tagged code makes
       the release incomplete. -->

# <Project> — Deployment Contract (v<N.M.P>, <YYYY-MM-DD>)

<One paragraph: what is deployed, for whom, and what this document does and does not cover
(for example: the API only; the frontends deploy separately).>

---

## 1. Deployer inputs

<A table of every value the deployer must decide or obtain before starting: domain names,
database password, generated secrets, SMTP credentials, certificates, backup destination.
Columns: Input | Example | Where it goes | How to obtain or generate it.>

## 2. System overview

<The components on the host and outside it, and how a request flows through them (client →
proxy → app server → database). Which processes run, which are long-lived, which are timers.
A small ASCII diagram is welcome.>

## 3. Runtime requirements

<Operating system and version, language runtime and version, database engine and version and
required extensions, other system packages. Minimum CPU, memory and disk, with the reasoning.>

## 4. External prerequisites

<Everything outside the host that must exist first: DNS records, TLS certificates, mail relay
and its DNS (SPF, DKIM, DMARC), credentials that must be rotated before use, accounts. Mark
any hard prerequisite that blocks go-live.>

## 5. Host provisioning

<Ordered commands from a fresh OS install: packages, the service user, directories with owner
and mode, the database role and database, firewall. Idempotent.>

## 6. Obtaining a release

<How to fetch an exact, immutable version (tag or release artifact), how to verify it, and
where it is placed. Never a branch.>

## 7. Environment contract

<Every environment variable the code reads, in one table: Variable | Required | Default |
Meaning | Failure if missing or wrong. State where values are read from (file, process
environment) and which variables are process-environment only. Name the example file in the
repository that mirrors this table.>

## 8. Reverse proxy contract

<What the proxy must do: TLS termination, headers it must SET (never pass through from the
client), body size limit, timeouts, static file serving, paths it must never serve, how health
probes reach the app. Point to the sample config in the repository.>

## 9. Filesystem contract

<Every path the application reads or writes: code, virtual environment, environment files,
uploads, static files, logs, backups. Owner, mode, whether it is backed up, whether it may be
served.>

## 10. Process model

<Each long-lived process and scheduled unit: name, command, user, restart policy, how it stops
cleanly, how many copies may run, where it logs. Point to the unit files in the repository.>

## 11. Deploy sequence

<The ordered first-deploy commands after provisioning: install dependencies, write the
environment, migrate, one-time setup commands, collect static files, enable services and
timers, start. Each step with its expected outcome.>

## 12. First-boot bootstrap

<What a brand-new installation needs once, after the first deploy: the first administrator
account, first login steps, confirming outbound integrations (for example a test email).>

## 13. Scheduled jobs

<Every recurring job: command, schedule (with time zone), what it does, what happens if it is
missed, whether it is safe to run by hand.>

## 14. Upgrade sequence

<The ordered commands to move from one release to the next: backup first, fetch the new tag,
dependencies, migrations, one-time steps named in the release notes, restart, verify. Say which
steps cause downtime.>

## 15. Health endpoints

<Each probe: path, method, auth, exact success and failure responses, what it checks, how a
load balancer should use it.>

## 16. Verification checklist

<Commands with expected output that prove a deploy or upgrade worked: service status, probes,
version, a public read, security headers, a job run, the logs are clean.>

## 17. Backup and restore

<What is backed up, when, where, retention, and the exact restore commands. How to test a
restore. What is NOT backed up.>

## 18. Rollback

<How to return to the previous release: when code-only rollback is safe, when a database
restore is needed, the exact commands.>

## 19. Operations runbook

<Day-2 tasks: reading logs, restarting, rotating each secret and what each rotation breaks,
common incidents and their fix. Include a "Failure signatures" table: symptom | cause | fix.>

## 20. Security posture

<A summary a reviewer can check: transport, authentication surfaces, secrets handling, least
privilege of processes, what is logged and never logged, rate limits, known accepted risks.>

## 21. Agent decision rules

<Rules for an autonomous deployer: when to stop and ask a human, what never to run in
production, how to treat a failed step (stop, do not improvise), what counts as success.>

## 22. Gaps

<What this contract does not cover or what the deployment cannot yet do, each with its
consequence for the deployer. Specific; never padding.>
