# Worker readiness

Worker menulis heartbeat berkala. `/health` melaporkan readiness berdasarkan usia heartbeat saat `NEXA_WORKER_REQUIRED=1`.
