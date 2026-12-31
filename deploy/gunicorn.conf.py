# Gunicorn configuration for the NeXa gateway. Secrets come from the environment.
import os

bind = os.environ.get('NEXA_GATEWAY_BIND', '127.0.0.1:8787')
workers = int(os.environ.get('NEXA_GATEWAY_WORKERS', '2'))
threads = int(os.environ.get('NEXA_GATEWAY_THREADS', '4'))
timeout = 60
graceful_timeout = 30
accesslog = '-'
errorlog = '-'
