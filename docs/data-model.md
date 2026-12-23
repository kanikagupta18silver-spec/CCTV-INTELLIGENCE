# Data model

- `cameras`: camera identity, department, coordinates, type, protocol adapter reference, status, heartbeat, zone, storage metadata and enable flag.
- `watchlist`: synthetic identifier, entity type, label, reason and active flag.
- `events`: event ID, camera ID, timestamp, normalized vehicle identifier, confidence, vehicle type, event type, bounding box and watchlist-match flag.
- `alerts`: alert ID, event/camera references, matched identifier/entity, confidence, severity, status, location and creation time.
- `audit_logs`: timestamp, action, target type/ID and details.

Indexes support entity movement-history lookup, per-camera chronological event lookup, and alert status/time lookup. Foreign keys link events to cameras and alerts to events.
