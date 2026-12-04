-- Extensions installed at database creation time.
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- Langfuse gets its own database
CREATE DATABASE langfuse;
