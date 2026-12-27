-- PostgreSQL migration: developer email verification and password recovery.
-- Apply once before deploying the email-auth feature to an existing database.
-- The statements are idempotent and safe after the ORM has created the new token table.

ALTER TABLE developer_accounts
    ADD COLUMN IF NOT EXISTS email_verified BOOLEAN NOT NULL DEFAULT FALSE;

ALTER TABLE developer_accounts
    ADD COLUMN IF NOT EXISTS session_version INTEGER NOT NULL DEFAULT 0;

CREATE TABLE IF NOT EXISTS developer_auth_tokens (
    id BIGSERIAL PRIMARY KEY,
    account_id BIGINT NOT NULL REFERENCES developer_accounts(id) ON DELETE CASCADE,
    token_hash VARCHAR(64) NOT NULL UNIQUE,
    purpose VARCHAR(32) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    used_at TIMESTAMPTZ NULL
);

CREATE INDEX IF NOT EXISTS ix_developer_auth_tokens_account_id
    ON developer_auth_tokens(account_id);
CREATE INDEX IF NOT EXISTS ix_developer_auth_tokens_token_hash
    ON developer_auth_tokens(token_hash);
CREATE INDEX IF NOT EXISTS ix_developer_auth_tokens_purpose
    ON developer_auth_tokens(purpose);
