# Archive search playbook (phase 2)

Purpose: searchable b-roll and transcripts across old projects, for comparison videos,
Shorts, and thumbnails.

## Software

- Not built yet (phase 2). Planned: SQLite catalog plus text embeddings, all local.

## Plan

- Do not reorganize old project folders. Add `_ai` sidecars in place.
- Central catalog, probably SQLite, pointing at each project's index files.
- Backlog newest and highest-value categories first, at lowest priority, overnight.
- Embeddings over transcripts and segment descriptions once the catalog exists.
- Record published URL and which segments got used, per project.

## Status

Phase 2. Starts after current-project prep works on real videos.
Schema decisions in phase 1 must not block this. See `docs/decisions.md`.
