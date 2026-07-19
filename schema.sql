-- MENA Arabic-Language OSINT Monitoring Pipeline
-- Schema v1

CREATE TABLE sources (
    source_id SERIAL PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    telegram_handle TEXT,
    country_focus TEXT,
    ownership_type TEXT CHECK (ownership_type IN ('independent', 'state-linked', 'state-owned')),
    bias_notes TEXT,
    reliability_tier INT CHECK (reliability_tier BETWEEN 1 AND 3)
);

CREATE TABLE channels (
    channel_id SERIAL PRIMARY KEY,
    source_id INT NOT NULL REFERENCES sources(source_id) ON DELETE CASCADE,
    telegram_channel_id BIGINT,
    language TEXT CHECK (language IN ('ar', 'en')),
    is_active BOOLEAN DEFAULT TRUE,
    UNIQUE (source_id, language)
);

CREATE TABLE topics (
    topic_id SERIAL PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    keywords TEXT[]
);

CREATE TABLE regions (
    region_id SERIAL PRIMARY KEY,
    country TEXT NOT NULL,
    admin1 TEXT,
    lat FLOAT,
    long FLOAT,
    UNIQUE (country, admin1)
);

CREATE TABLE messages (
    message_id BIGSERIAL PRIMARY KEY,
    channel_id INT NOT NULL REFERENCES channels(channel_id) ON DELETE CASCADE,
    telegram_message_id BIGINT,
    posted_at TIMESTAMP NOT NULL,
    raw_text TEXT,
    cleaned_text TEXT,
    fatalities_mentioned INT CHECK (fatalities_mentioned >= 0),
    fatalities_source_confidence TEXT CHECK (fatalities_source_confidence IN ('confirmed', 'claimed', 'unclear')),
    scraped_at TIMESTAMP DEFAULT NOW(),
    UNIQUE (channel_id, telegram_message_id)
);

CREATE TABLE message_topics (
    message_id BIGINT NOT NULL REFERENCES messages(message_id) ON DELETE CASCADE,
    topic_id INT NOT NULL REFERENCES topics(topic_id) ON DELETE CASCADE,
    confidence_score FLOAT CHECK (confidence_score BETWEEN 0 AND 1),
    PRIMARY KEY (message_id, topic_id)
);

CREATE TABLE message_regions (
    message_id BIGINT NOT NULL REFERENCES messages(message_id) ON DELETE CASCADE,
    region_id INT NOT NULL REFERENCES regions(region_id) ON DELETE CASCADE,
    PRIMARY KEY (message_id, region_id)
);

-- Indexes for the queries we'll actually run (time-series + topic/region filters)
CREATE INDEX idx_messages_posted_at ON messages(posted_at);
CREATE INDEX idx_messages_channel ON messages(channel_id);
CREATE INDEX idx_message_topics_topic ON message_topics(topic_id);
CREATE INDEX idx_message_regions_region ON message_regions(region_id);
