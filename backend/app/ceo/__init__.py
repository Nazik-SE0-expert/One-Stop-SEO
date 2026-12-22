"""AI SEO CEO: researches, monitors, analyses and advises. Read-only towards the platform.

It reads the platform database through a read-only connection (`ceo.db.platform_engine`), reads public sources
(official Google feeds, GitHub, competitor pages that robots.txt allows) and writes only to its own intelligence
database (`ceo.db.ceo_engine`). It never starts platform workflows, edits content, changes settings or deploys.
`tests/test_ceo_readonly.py` checks these boundaries.
"""
