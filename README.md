# K-POP DAILY · Data Center

This repository is the authoritative store for artist entities, daily snapshots, platform observations, source metadata, generation policy and quality audits.

## Core contracts
- `schemas/generation-policy.json`: ordinal generations (1st, 2nd, 3rd …) based on the official group debut year. Current project convention: 1996–2002, 2003–2011, 2012–2017, 2018–2022, 2023 onward. This is a project convention, not an official industry standard.
- `schemas/group.schema.json`: canonical group entity fields.
- `schemas/observation.schema.json`: traceable platform observations.
- `db/index.json`: active encrypted artist package, encryption metadata, quality summary and both current/legacy generation policies.
- `tools/migrate_generation.py`: non-destructive ordinal migration and one-time key rotation. Preserves old generation labels and prior encrypted package.

## Security
No passphrase is embedded in scripts. One-time migration requires GitHub Actions secrets `KPD_OLD_PASSWORD` and `KPD_NEW_PASSWORD`; routine audit/repair uses `KPD_DATA_PASSWORD` after rotation. See Vault security policy.

## Data integrity
Missing values remain missing. Conflicting source fields are preserved and audited. Aliases produce duplicate candidates; they do not authorize automatic entity merges. Platform metrics remain separate and are never summed across services.

## Compatibility
KPD1/KPD2 readers and old manifest fields remain during migration. New policy metadata is added alongside legacy fields; old encrypted packages are retained for rollback and historical recovery.

## Normalized observations
- `registries/platforms.json` and `registries/sources.json` are the source/platform registries.
- `observations/index.json` lists immutable date/platform partitions.
- `tools/observation_pipeline.py` validates normalized JSON/JSONL, rejects duplicate IDs and updates the partition manifest.
- Run `python tools/observation_pipeline.py input.json --dry-run` before ingestion. Unit tests run in `data-quality.yml`.

- `schemas/news-article.schema.json`, `schemas/social-account.schema.json`, `schemas/social-content.schema.json`: news verification and public social-account/post/comment snapshots. Collection must respect platform terms and public visibility.


## Official API collection
- Daily GitHub Actions workflow: `.github/workflows/collect-official-data.yml` (02:17 UTC).
- Apple Music Korea chart ranks use Apple's public RSS feed; no paid developer membership or token is required.
- YouTube views/likes/comments require `YOUTUBE_API_KEY` and curated official video mappings in `catalog/youtube-videos.json`.
- Spotify track popularity requires `SPOTIFY_CLIENT_ID` and `SPOTIFY_CLIENT_SECRET`; popularity is a 0–100 index, never represented as streams.
- Populate `catalog/tracks.json` with canonical `entity_id`, ISRC, and platform IDs. The encrypted artist/song package is not automatically decrypted by the collector; catalog mappings are added after secure library migration.
- Missing credentials or missing mappings produce an explicit no-data message; no synthetic values are written. Add the secrets under Settings → Secrets and variables → Actions. Use platform developer dashboards to issue credentials; do not commit tokens.


## Generation policy safety
- The user's defined fifth generation remains 2018-01-01 through 2022-12-31; sixth generation starts 2023-01-01.
- Generations 1–4 are represented as ordinal placeholders until their boundaries are explicitly defined. The migration never shifts fifth/sixth labels to fourth/fifth or guesses missing boundaries.
- To migrate the encrypted library, configure `KPD_OLD_PASSWORD` and `KPD_NEW_PASSWORD` under Settings → Secrets and variables → Actions, then run `Migrate artist generations to ordinal policy` manually. After a successful migration, update `KPD_DATA_PASSWORD` to the new password if maintenance workflows use it. Never paste passwords into chat or commit them. Plaintext database content is never committed.


## Free data collection
- Apple Music Korea chart ranks use Apple's public RSS feed; no paid developer membership or token is required.
- YouTube Data API has a free quota but requires a Google API key; Spotify Web API credentials can be created without a paid Spotify subscription, but the API returns popularity, not stream counts.
- The historical archive importer reads saved daily snapshots. For scheduled access to the private archive repository, configure a free fine-grained GitHub token as `ARCHIVE_READ_TOKEN` with Contents: Read-only on `kpop-daily-archive-001`.
- No paid data provider is required by the current ingestion path. Missing API credentials never produce fabricated data.


## Public plaintext artist-library export

The dashboard no longer prompts for a decryption password. It reads `public/artist-library.json` directly when that file exists. To create it locally from the existing encrypted package:

```bash
python -m pip install cryptography
python tools/export_plaintext_library_local.py
```

The script asks for the existing passphrase interactively (input is hidden), decrypts only on the local machine, and writes `public/artist-library.json`. It does not transmit the passphrase or the plaintext file. If you then commit/upload that JSON to this repository, it becomes publicly readable through GitHub Pages/raw content. Do not publish private contact details or other sensitive personal information. The encrypted source package remains unchanged.
