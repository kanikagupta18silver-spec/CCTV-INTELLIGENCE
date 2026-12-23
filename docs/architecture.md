# Architecture and scale-up notes

## Prototype flow
Synthetic camera adapters → FastAPI ingestion endpoint → Pydantic validation → SQLite event store → watchlist correlation → alert persistence → WebSocket broadcast → dashboard and map.

## Logical components
1. Camera registry stores camera metadata, source protocol reference, status, heartbeat and zone.
2. Source adapter abstraction represents SIMULATED feeds. Production adapters could be added for RTSP/ONVIF/vendor APIs.
3. Event ingestion validates camera ID, timestamp, identifier and confidence.
4. Watchlist service correlates normalized identifiers and creates alerts.
5. WebSocket hub publishes events and alert updates to connected dashboards.
6. GIS view plots camera locations and movement-history points.

## Scaling toward a large deployment
- **Edge:** local gateways buffer metadata, perform permitted inference, and send compact events rather than all raw video.
- **Regional:** regional ingestion services normalize vendor protocols and reduce WAN bandwidth.
- **Central:** central services manage identities, watchlists, global search and cross-region analytics.
- **Queues:** use Kafka or RabbitMQ for durable event streams; use idempotency keys and event IDs to avoid duplicate processing.
- **Storage:** PostgreSQL/PostGIS for relational and spatial metadata; partition event tables by time; object storage for authorized video clips with hot/warm/cold retention tiers.
- **Cache:** Redis for recent camera health, sessions and short-lived query results.
- **Video:** separate media plane from event/API plane. Use WebRTC for low-latency viewing and HLS for scalable delayed viewing where appropriate.
- **Availability:** multiple API instances behind a load balancer, health checks, backups, tested restore procedures and regional failover.
- **Security:** TLS, RBAC, least privilege, secrets manager, private camera networks, signed URLs, audit logs, rate limiting and retention policies.
- **Observability:** structured logs, metrics, traces, alerting and dashboards. Track event lag, dropped feeds, queue depth and alert delivery latency.
- **Capacity/cost:** cannot be responsibly estimated from camera count alone. Measure resolution, FPS, bitrate, retention, event rate, inference FPS, concurrency and availability targets before sizing bandwidth, GPUs and storage.

## Current limitations
SQLite and in-process WebSockets are suitable only for a local demo. Multi-instance deployments require a shared database and pub/sub or durable queue. Synthetic event generation is not AI inference. No real camera credentials or feeds are configured.
