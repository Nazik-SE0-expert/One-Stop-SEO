# Database maintenance log

## 2026-12-23 — Migrated timestamps corrected

**Problem.** The first SQLite → PostgreSQL copy (`backend/scripts/sqlite_to_postgres.py`) inserted SQLite's
timezone-less values into `timestamp with time zone` columns. The app always stored times in UTC, but PostgreSQL
(server timezone America/Los_Angeles, UTC-8 in December) read them as local time. Every copied time became
**8 hours too late**. Only the newest rows were visibly wrong, showing "in 4–5 h". All the others were also off, just less obviously.

**Evidence.**
- Every timestamp in every table was compared with the original SQLite file, row by row (by primary key).
- Every non-empty copied value was exactly +8:00:00 off; none matched, and none was off by any other amount.
- The SQLite values were UTC: the newest SQLite run is stamped 19:50 UTC, 15 minutes before the copy at 20:05 UTC. Read as local time, it would be dated after the copy.

**Scope.** 4,971 values in 3,437 rows across 16 tables: tasks, crawled_pages, agent_results, audit_log, leads,
keywords, projects, hunt_campaigns, local_audits, saved_keywords, users, organizations, memberships,
schema_migrations, api_cache and outreach_messages.

Not touched:
- 74 rows created after the copy, which were already correct;
- 1 value edited after the copy (`keyword_cluster_sets` 1 `updated_at`).

**Safety.**
1. **Backup:** a full `pg_dump -Fc` of `onestopseo` was saved to `%USERPROFILE%\pgbackups\onestopseo-before-timestamp-fix-20261223-071605Z.dump` (SHA-256 `04b14c5c…86d3`).
2. **Restore test:** the backup was restored into a scratch database. All 29 tables were identical, cell for cell.
3. **Dry run:** the change was run first and rolled back.
4. **Update:** one transaction. Each statement was keyed by primary key **and** by the exact wrong value. Committed only after checking:
   - the preview matched the plan for all 4,971 values;
   - 4,971 values were updated;
   - all 4,971 then equalled their SQLite original.

**Verification after the update.**
- **Against SQLite:** 0 values still shifted.
- **Against the backup:** a cell-by-cell diff showed exactly the 4,971 planned cells changed, each by −8 h, and nothing else. No rows were added or removed.
- **Foreign keys:** all 45 checked, no orphan rows.
- **Future dates:** the only values in the future are 2 cache expiry times, which are meant to be.
- **Tests:** the backend tests pass.

**Follow-up.**
- The copy script now marks SQLite times as UTC (commit 49c2a70).
- The AI SEO CEO:
  - re-synced its own copies of run times (115 updated);
  - closed its "runs dated in the future" finding after re-checking;
  - shows this record under **Command Center → Reports → Database maintenance**.

The full list of changes (table, primary key, column, old and new value) is in
`%USERPROFILE%\pgbackups\timestamp-fix-20261223-changes.json`. It is kept with the backup, not in git.

### Repeating the check or the fix

[`backend/scripts/fix_migrated_timestamps.py`](../backend/scripts/fix_migrated_timestamps.py) has four commands: `plan`, `apply` (a dry run unless
`--apply`; with `--apply` it refuses to run without `--backup FILE`, a pg_dump archive that `pg_restore --list` can
read; an empty plan exits without touching the database), `verify` (cell diff against a restored backup) and `record` (re-runs the checks and saves the report to
the Command Center). Run `plan` at any time. On this database it now reports `shifted values: 0`.

### Independent re-check (2026-12-23, later the same day)

| Check | Result |
|---|---|
| Live database vs SQLite original | 0 values still shifted |
| Backup file SHA-256 | equals the report's value (`04b14c5c…86d3`): unchanged since its restore test |
| Change log vs report | 4,971 values, 3,437 rows, 16 tables in both |
| CEO copies of run times | all 127 equal the platform's |
| Foreign keys / orphan rows | 45 checked, 0 orphans |
| Values dated in the future | only 2 cache expiry times (meant to be in the future) |
