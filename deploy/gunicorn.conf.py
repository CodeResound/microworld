"""Gunicorn settings for the Microworld API (deploy.md §10 (Process model)).

Loaded by deploy/systemd/microworld-web.service. Reads one variable from the
process environment, WEB_CONCURRENCY; everything else is fixed here.
"""

import os

# Only nginx on this host talks to gunicorn; never bind a public interface.
bind = "127.0.0.1:8000"

# Sync workers: the API is short request/response work. Rule of thumb
# 2 x CPU cores + 1; each worker holds one PostgreSQL connection
# (DB_CONN_MAX_AGE keeps it open between requests).
workers = int(os.environ.get("WEB_CONCURRENCY", "3"))
worker_class = "sync"
timeout = 30
graceful_timeout = 30

# Recycle workers now and then so a slow leak cannot grow without bound.
max_requests = 1000
max_requests_jitter = 100

# Trust forwarded headers only from nginx on the loopback, and only the one
# scheme header nginx sets. gunicorn's default also trusts X-Forwarded-Ssl and
# X-Forwarded-Protocol; nginx clears those, and this keeps a client from using
# them if a proxy config ever forgets to.
forwarded_allow_ips = "127.0.0.1"
secure_scheme_headers = {"X-FORWARDED-PROTO": "https"}

# Errors to stderr, which systemd's journal keeps (deploy.md §19 (Operations runbook)).
# No access log here: nginx keeps one, and a second copy would repeat every
# request path, including the tokened unsubscribe path nginx deliberately omits.
accesslog = None
errorlog = "-"
loglevel = "info"
