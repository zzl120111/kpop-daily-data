# Observation collector contract

Platform adapters must output normalized observations conforming to `schemas/observation.schema.json`. Keep rank, stream, view, follower and sales observations separate by platform and metric. Never fabricate a value when a source does not publish it; use null with an explicit status. Preserve event_date separately from collected_at and include timezone.

Before implementing an adapter, document API/page access, rate limits, terms-of-service review, coverage, failure modes and provenance. Do not bypass authentication, paywalls, bot protection or platform restrictions. Secrets are runtime environment variables only.

Pipeline entry: `python tools/observation_pipeline.py observations.json --dry-run` to validate, then omit `--dry-run` to append partitioned JSONL records. Duplicate IDs fail closed; existing records are never silently overwritten.
