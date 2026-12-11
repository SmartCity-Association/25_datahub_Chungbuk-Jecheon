-- Idempotent patch: rag-worker INSERT ... ON CONFLICT (run_id) needs this index.
-- Apply if: psycopg2 "no unique or exclusion constraint matching the ON CONFLICT specification"
-- Prerequisites: chat_messages.run_id column exists (alembic c2e3f4a5b6c7).
--
--   docker compose exec -T postgres psql -U llm_user -d llm_rag -f - < infra/data/postgres/manual/apply_chat_messages_run_id_index.sql

CREATE UNIQUE INDEX IF NOT EXISTS uq_chat_messages_run_id
    ON chat_messages (run_id)
    WHERE run_id IS NOT NULL;
