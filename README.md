# MENA OSINT Monitoring Pipeline

A live pipeline that collects Arabic-language news from five vetted Telegram
channels across the Middle East, structures it in PostgreSQL, and flags
potential escalations using rolling-baseline spike detection.

## Why this exists

Most open-source Arabic-language monitoring relies on pre-cleaned,
English-language datasets. This project works with primary Arabic-language
sources directly, tags them by topic and geography, and surfaces volume
anomalies that could indicate an escalating situation, the same basic
approach used by commercial OSINT/risk firms, built from scratch with
documented source vetting.

## Architecture

```
Telegram (5 channels) → Python collector (Telethon) → PostgreSQL → SQL analysis
```

- **Collection**: Python script (`collector.py`) using Telethon, runs hourly
  via a scheduled task, pulls new messages, deduplicates automatically
- **Storage**: PostgreSQL, normalized schema (see below)
- **Tagging**: SQL-based keyword/place-name matching against `topics` and
  `regions`, runs automatically on every collection cycle
- **Analysis**: SQL queries, including a rolling 7-day-baseline spike
  detector

## Sources and methodology

Five sources were selected and vetted specifically for this project, not
assumed to be neutral. Each has documented ownership and bias notes stored
directly in the database schema (`sources.bias_notes`,
`sources.reliability_tier`):

| Source | Coverage focus | Ownership | Reliability tier |
|---|---|---|---|
| Enab Baladi | Syria | Independent (activist origin, 2011) | 1 |
| Al Jazeera | Gaza/Lebanon | State-linked (Qatar) | 2 |
| Asharq News | Pan-regional/economic | State-owned (Saudi PIF) | 3 |
| Al-Masdar Online | Yemen | Independent | 1 |
| Shafaq News | Iraq/Iran-aligned activity | Independent | 1 |

**Tier 1** = independent, no known state ownership. **Tier 2** = partial
state funding, credible but with a documented national interest. **Tier 3**
= majority state-owned, treated with more skepticism, especially on topics
touching the owning state's rivals.

No source was included without being checked against at least one
independent reference (Wikipedia, Wikidata, or the outlet's own verified
social accounts) to confirm it wasn't confused with a similarly-named but
compromised outlet. (Notably: "Al-Masdar Online," independent Yemeni outlet,
is easily confused with "Al-Masdar News/AMN," a Syria-focused outlet flagged
by researchers as a vector for pro-Assad, Russian-linked disinformation.
These are not the same organization.)

## Schema

Seven tables: `sources`, `channels`, `messages`, `topics`, `regions`,
`message_topics`, `message_regions`. Many-to-many join tables allow a single
message to be tagged with multiple topics and regions. Full constraints
(foreign keys, enum checks, uniqueness) are enforced at the database level,
not just in application code, tested against invalid inserts before any
real data was loaded (see `schema.sql`).

## Signature query: spike detection

```sql
WITH daily_counts AS (
    SELECT DATE(m.posted_at) AS day, t.topic_id, t.name AS topic, COUNT(*) AS message_count
    FROM messages m
    JOIN message_topics mt ON m.message_id = mt.message_id
    JOIN topics t ON mt.topic_id = t.topic_id
    GROUP BY DATE(m.posted_at), t.topic_id, t.name
),
with_baseline AS (
    SELECT
        day, topic, message_count,
        AVG(message_count) OVER (
            PARTITION BY topic_id
            ORDER BY day
            ROWS BETWEEN 7 PRECEDING AND 1 PRECEDING
        ) AS prior_avg
    FROM daily_counts
)
SELECT
    day, topic, message_count,
    ROUND(prior_avg::numeric, 1) AS baseline_avg,
    ROUND((message_count / NULLIF(prior_avg, 0))::numeric, 2) AS spike_ratio
FROM with_baseline
WHERE prior_avg IS NOT NULL
ORDER BY spike_ratio DESC NULLS LAST
LIMIT 20;
```

This compares each day's message volume per topic against the trailing
7-day average (excluding the day itself), flagging days where coverage
spiked well above baseline. In this dataset, it correctly surfaced a day
where Iraq/Iran-aligned activity coverage hit 9.5x its recent baseline
(38 messages vs. a baseline of 4.0), an actual anomaly worth analyst review,
not a false positive from noisy low-volume days.

## What this deliberately does NOT do

- Does not monitor militia-affiliated or extremist channels directly, only
  vetted news outlets and independent journalism
- Does not claim any source is unbiased, bias is documented and factored
  into the schema, not hidden
- Single-sourced for Syria (Enab Baladi only) by design, no second source
  was found meeting the same independence/verification bar at time of
  writing

## Status

Live and running. Collector executes hourly via Windows Task Scheduler,
tagging happens automatically on every cycle, no manual intervention
required for ongoing operation.
