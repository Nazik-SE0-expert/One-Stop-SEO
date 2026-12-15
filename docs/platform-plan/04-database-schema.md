# 04 · Database schema

Status: draft for approval · 2026-12-14 · PostgreSQL dialect; SQLite-compatible types via SQLAlchemy (JSON → JSONB on Postgres)

Conventions for every business table:
- `id bigint pk`
- `org_id bigint not null fk → organizations`, indexed, with a Row-Level Security policy
- `created_at`, `updated_at timestamptz`
- Soft delete only where noted

Tables marked **(exists)** are already in `backend/app/models.py` and will be migrated. Tables marked **(new)** are added by this plan.

## 1. Identity, tenancy, billing
```
users (exists, extended)          id, email uniq, name, password_hash, email_verified_at, totp_secret_enc,
                                  is_superadmin, last_login_at
organizations (new)               id, name, slug uniq, logo_url, brand_color, white_label bool, plan_id,
                                  stripe_customer_id, created_by
memberships (new)                 org_id, user_id, role enum(owner, admin, member, client_viewer), invited_by
                                  uniq(org_id, user_id)
invitations (new)                 org_id, email, role, token_hash, expires_at, accepted_at
password_resets (new)             user_id, token_hash, expires_at, used_at
refresh_tokens (new)              user_id, token_hash, expires_at, revoked_at, user_agent, ip
plans (new)                       code uniq, name, price_cents, interval, limits jsonb
                                  (projects, urls_per_crawl, seats, articles_per_month, leads_per_month, ...)
subscriptions (new)               org_id, plan_id, stripe_subscription_id, status, current_period_end, cancel_at
usage_events (new)                org_id, kind enum(crawl_url, ai_tokens, article, lead, report, api_call),
                                  qty, cost_cents nullable, ref_type, ref_id, at
                                  index(org_id, kind, at)
```

## 2. Clients, projects, sites
```
clients (new)                     org_id, name, contact_name, contact_email, logo_url, notes
projects (exists, extended)       + org_id, + client_id nullable; keeps business_name, niche, target_country, ...
sites (new)                       org_id, project_id, root_url, country, language, gsc_property nullable,
                                  ga4_property nullable, wp_connection_id nullable
```

## 3. Crawling and audit
```
crawls (new)                      org_id, site_id, status enum(queued, running, done, failed, cancelled),
                                  settings jsonb (depth, max_urls, js, user_agent), robots_txt text,
                                  sitemaps jsonb, urls_found, urls_crawled, errors, started_at, finished_at,
                                  health_score numeric nullable, score_breakdown jsonb
crawled_pages (exists, extended)  + org_id, + crawl_id, url, final_url, status_code, redirect_chain jsonb,
                                  canonical, indexable bool, noindex_reason, depth, inlinks, outlinks, title,
                                  meta_description, h1 jsonb, h2 jsonb, word_count, content_hash, simhash bigint,
                                  schema_types jsonb, load_ms, bytes, in_sitemap bool, found_via enum(link, sitemap, seed)
                                  uniq(crawl_id, url)
page_links (new)                  crawl_id, from_page_id, to_url, to_page_id nullable, anchor, rel, status_code,
                                  is_internal
page_images (new)                 crawl_id, page_id, src, alt, bytes nullable, status_code, width, height
issue_types (new, seed)           code uniq, name, category, default_severity, explanation, impact, fix_template,
                                  auto_fixable bool, docs_url
audit_issues (exists, extended)   + org_id, + crawl_id, + site_id, issue_code fk, page_id nullable (site-level if null),
                                  severity, evidence jsonb, data_label, fix_status enum(open, ignored, in_progress,
                                  fixed, verified), first_seen_crawl_id, last_seen_crawl_id, assignee_id
                                  index(site_id, issue_code, fix_status)
psi_runs (new)                    org_id, site_id, url, strategy, scores jsonb, cwv_field jsonb nullable,
                                  lab jsonb, fetched_at, raw_ref
```

## 4. Keywords, competitors, content
```
keywords (exists)                 + org_id, + site_id, source, data_label
competitors (exists)              + org_id
rank_snapshots (new)              org_id, site_id, keyword_id, engine, location, device, position nullable,
                                  url nullable, provider, fetched_at
content_documents (new)           org_id, site_id, keyword, url nullable, page_type, intent, language, country,
                                  audience, status enum(draft, in_review, approved, published), wp_post_id nullable,
                                  current_revision_id
content_revisions (new)           document_id, org_id, body_html, body_md, author enum(user, ai), model,
                                  prompt_version, score jsonb, created_by, created_at
content_briefs (new)              document_id, org_id, serp jsonb, entities jsonb, outline jsonb, faqs jsonb,
                                  titles jsonb, metas jsonb, links jsonb, sources jsonb
generated_pages (exists)          kept for the website builder
```

## 5. Reporting
```
integrations (new)                org_id, kind enum(gsc, ga4, psi, wordpress, dataforseo, serper, surfer, places,
                                  esp, smtp, hubspot, pipedrive, stripe), status, config jsonb (non-secret),
                                  secret_enc bytea, key_version, connected_by, last_ok_at, last_error
metric_snapshots (new)            org_id, site_id, source enum(gsc, ga4), date, dimension (query, page, country,
                                  device, none), dimension_value, clicks, impressions, ctr, position, sessions,
                                  conversions
                                  uniq(site_id, source, date, dimension, dimension_value)
reports (new)                     org_id, site_id, client_id, period_start, period_end, compare_start,
                                  compare_end, status enum(draft, approved, sent, failed), data jsonb
                                  (the delta table), ai_narrative jsonb, pdf_path, approved_by, sent_at
report_schedules (new)            org_id, site_id, day_of_month, recipients jsonb, enabled, next_run_at
```

## 6. Leads and CRM
```
lead_searches (new)               org_id, country, city, niche, criteria jsonb, provider, status, results_count
leads (new)                       org_id, search_id, business_name, website nullable, category, address, city,
                                  country, phone, public_email nullable, email_source_url, provider,
                                  provider_place_id, rating nullable, reviews_count nullable,
                                  website_status enum(none, ok, broken, redirect, slow),
                                  score int, score_breakdown jsonb, stage enum(new, audited, contacted, replied,
                                  proposal, won, lost), owner_id, next_follow_up_at, deleted_at
                                  uniq(org_id, provider, provider_place_id)
lead_audits (new)                 lead_id, org_id, issues jsonb, psi jsonb, summary, evidence jsonb, audited_at
outreach_messages (new)           org_id, lead_id, channel enum(email), subject, body, status enum(draft, approved,
                                  sent, bounced, replied), approved_by, sent_at, provider_message_id
suppression_list (new)            org_id, email_hash, reason, added_at          uniq(org_id, email_hash)
contacts (exists)                 kept (consent + unsubscribe), + org_id
crm_notes (new)                   org_id, lead_id, author_id, body, created_at
```

## 7. Agents, approvals, fixes, logs
```
tasks (exists)                    + org_id, + celery_id, + progress jsonb
agent_results (exists)            + org_id, + prompt_version, + model, + evidence_ids jsonb, data_label
evidence (new)                    org_id, kind (http_response, html_snippet, provider_payload, metric_table),
                                  ref, content jsonb or text, sha256, captured_at
approvals (exists)                + org_id, kind enum(content, fix, outreach, report, publish), target ref
wp_connections (new)              org_id, site_id, base_url, username, app_password_enc, key_version,
                                  capabilities jsonb, verified_at
site_fixes (new)                  org_id, site_id, issue_id, approval_id, action (set_title, set_meta, add_alt,
                                  set_canonical, add_schema, fix_link, noindex_toggle), target (post_id, field),
                                  before jsonb (snapshot), after jsonb, status enum(proposed, approved, applied,
                                  verified, failed, rolled_back), applied_at, verified_at, rolled_back_at
audit_log (exists)                + org_id, actor_id, action, target_type, target_id, ip, meta jsonb
webhooks (new)                    org_id, url, events jsonb, secret_enc, enabled
monitor_schedules (exists)        + org_id
```

## 8. Migration plan

**Done in Phase 0 (2026-12-14):** `organizations`, `memberships`, `schema_migrations` and `projects.org_id` exist. Every user got a personal workspace (owner) and all existing projects were moved into it (backup taken first). Tables below a project (`tasks`, `crawled_pages`, `approvals`, ...) are isolated *through* their `project_id`. The single gate `get_owned_project()` checks membership of the project's organisation, and an automated route sweep test proves every id-taking route returns 404 to outsiders. `org_id` is copied onto child tables only when a table is queried without a project (e.g. leads), as each phase adds it.

Migrations run with a small built-in runner (`app/migrations.py`, numbered steps recorded in `schema_migrations`), because it has no extra dependency and works on SQLite and Postgres. Moving to Alembic stays optional for production.

1. Add Alembic and a baseline migration that matches the current models.
2. Create `organizations` and `memberships`. Create one org per existing user (owner role) and back-fill `org_id` on every table from `projects.user_id`.
3. Make `org_id` NOT NULL, then add indexes and, on Postgres, the RLS policies.
4. Add new tables per phase (each phase is one migration set).
