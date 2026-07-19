import os
import asyncio
import psycopg2
from telethon import TelegramClient

api_id = int(os.environ["TG_API_ID"])
api_hash = os.environ["TG_API_HASH"]

DB_CONFIG = {
    "host": "localhost",
    "port": 5432,
    "dbname": "mena_osint",
    "user": "postgres",
    "password": os.environ["DB_PASSWORD"]
}

SOURCES = {
    "Enab Baladi": "enabbaladi",
    "Al Jazeera": "AlJazeera",
    "Asharq News": "asharqnews",
    "Al-Masdar Online": "almasdaronline",
    "Shafaq News": "shafaaqnews",
}

MESSAGES_PER_RUN = 50


async def collect_for_source(client, conn, cur, source_name, handle):
    cur.execute("SELECT source_id FROM sources WHERE name = %s", (source_name,))
    row = cur.fetchone()
    if not row:
        print(f"  SKIP: source '{source_name}' not found in sources table.")
        return 0
    source_id = row[0]

    try:
        entity = await client.get_entity(handle)
    except Exception as e:
        print(f"  ERROR resolving @{handle}: {e}")
        return 0

    cur.execute(
        "SELECT channel_id FROM channels WHERE source_id = %s AND telegram_channel_id = %s",
        (source_id, entity.id)
    )
    row = cur.fetchone()
    if row:
        channel_id = row[0]
    else:
        cur.execute(
            "INSERT INTO channels (source_id, telegram_channel_id, language, is_active) "
            "VALUES (%s, %s, %s, %s) RETURNING channel_id",
            (source_id, entity.id, 'ar', True)
        )
        channel_id = cur.fetchone()[0]
        conn.commit()

    inserted_count = 0
    async for message in client.iter_messages(entity, limit=MESSAGES_PER_RUN):
        if not message.text:
            continue
        cur.execute(
            """
            INSERT INTO messages (channel_id, telegram_message_id, posted_at, raw_text)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (channel_id, telegram_message_id) DO NOTHING
            """,
            (channel_id, message.id, message.date, message.text)
        )
        if cur.rowcount > 0:
            inserted_count += 1

    conn.commit()
    return inserted_count


async def main():
    client = TelegramClient("mena_osint_session", api_id, api_hash)
    await client.start()

    conn = psycopg2.connect(**DB_CONFIG)
    cur = conn.cursor()

    total = 0
    for source_name, handle in SOURCES.items():
        print(f"Collecting from {source_name} (@{handle})...")
        count = await collect_for_source(client, conn, cur, source_name, handle)
        print(f"  -> {count} new messages inserted.")
        total += count

    print(f"\nDone. {total} new messages inserted across {len(SOURCES)} sources.")

    cur.execute("""
        INSERT INTO message_topics (message_id, topic_id, confidence_score)
        SELECT DISTINCT m.message_id, t.topic_id, 0.7
        FROM messages m
        CROSS JOIN topics t
        WHERE EXISTS (
            SELECT 1 FROM unnest(t.keywords) AS kw
            WHERE m.raw_text ILIKE '%' || kw || '%'
        )
        ON CONFLICT (message_id, topic_id) DO NOTHING
    """)
    topics_tagged = cur.rowcount

    cur.execute("""
        INSERT INTO message_regions (message_id, region_id)
        SELECT DISTINCT m.message_id, r.region_id
        FROM messages m
        CROSS JOIN regions r
        WHERE r.local_name IS NOT NULL
          AND m.raw_text ILIKE '%' || r.local_name || '%'
        ON CONFLICT (message_id, region_id) DO NOTHING
    """)
    regions_tagged = cur.rowcount

    conn.commit()
    print(f"Tagging: {topics_tagged} topic links, {regions_tagged} region links added.")

    cur.close()
    conn.close()
    await client.disconnect()


asyncio.run(main())