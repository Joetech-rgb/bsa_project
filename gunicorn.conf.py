"""
Gunicorn production configuration.
Tuned for a 2-4 core VPS with 2-4 GB RAM.
"""
import multiprocessing
import os

# ─── Bind ─────────────────────────────────────────────────────────────────────
bind = os.environ.get('GUNICORN_BIND', '0.0.0.0:8000')

# ─── Workers ──────────────────────────────────────────────────────────────────
workers = int(os.environ.get('GUNICORN_WORKERS', multiprocessing.cpu_count() * 2 + 1))
worker_class = 'sync'
worker_connections = 1000
threads = 2                  # Threads per worker for I/O-bound tasks
timeout = 120                # Kill worker if request takes > 120s
graceful_timeout = 30        # Grace period on reload
keepalive = 5

# ─── Security ─────────────────────────────────────────────────────────────────
limit_request_line = 4096
limit_request_fields = 100
limit_request_field_size = 8190
forwarded_allow_ips = '*'    # Trust X-Forwarded-For from Nginx

# ─── Logging ──────────────────────────────────────────────────────────────────
accesslog = 'logs/gunicorn_access.log'
errorlog = 'logs/gunicorn_error.log'
loglevel = 'warning'
access_log_format = '%(h)s %(l)s %(u)s %(t)s "%(r)s" %(s)s %(b)s "%(f)s" "%(a)s" %(D)sµs'

# ─── Process ──────────────────────────────────────────────────────────────────
proc_name = 'bsa_gunicorn'
pidfile = 'logs/gunicorn.pid'
daemon = False               # Systemd manages the process, not gunicorn

# ─── Server hooks ─────────────────────────────────────────────────────────────
def on_starting(server):
    server.log.info('BSA Gunicorn starting up...')

def worker_exit(server, worker):
    server.log.warning(f'Worker {worker.pid} exited')