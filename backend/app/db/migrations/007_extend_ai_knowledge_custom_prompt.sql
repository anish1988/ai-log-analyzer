
-- ============================================================================
-- AI LOG ANALYZER
-- Migration: 007_extend_ai_knowledge_custom_prompt
--
-- Purpose:
--     Extend the existing RAG knowledge store to support custom AI prompts.
--
-- Features:
--     - Default and custom knowledge separation
--     - Exact custom prompt matching
--     - Semantic custom prompt matching
--     - Default prompt compatibility
--     - Historical knowledge references
--     - User-level custom knowledge isolation
--
-- Important:
--     Existing knowledge records remain unchanged.
--     Existing records are classified as default knowledge.
--     Existing error embeddings are preserved.
--     Existing verification status is preserved.
--     Phase 3 automation continues using default knowledge.
-- ============================================================================


BEGIN;


-- ============================================================================
-- PROMPT INFORMATION
-- ============================================================================

ALTER TABLE ai_knowledge_items

    ADD COLUMN IF NOT EXISTS prompt_type
        VARCHAR(20) NOT NULL DEFAULT 'default',

    ADD COLUMN IF NOT EXISTS custom_prompt
        TEXT,

    ADD COLUMN IF NOT EXISTS custom_prompt_hash
        VARCHAR(64),

    ADD COLUMN IF NOT EXISTS custom_prompt_embedding
        VECTOR(1536),

    ADD COLUMN IF NOT EXISTS default_prompt_hash
        VARCHAR(64),

    ADD COLUMN IF NOT EXISTS parent_knowledge_id
        BIGINT,

    ADD COLUMN IF NOT EXISTS owner_user_id
        UUID;


-- ============================================================================
-- CONSTRAINTS
-- ============================================================================


-- ----------------------------------------------------------------------------
-- Supported prompt types
-- ----------------------------------------------------------------------------

DO $$
BEGIN

    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'chk_ai_knowledge_prompt_type'
          AND conrelid = 'ai_knowledge_items'::regclass
    ) THEN

        ALTER TABLE ai_knowledge_items
        ADD CONSTRAINT chk_ai_knowledge_prompt_type
        CHECK (
            prompt_type IN ('default', 'custom')
        );

    END IF;

END $$;


-- ----------------------------------------------------------------------------
-- Default and custom knowledge validation
-- ----------------------------------------------------------------------------

DO $$
BEGIN

    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'chk_ai_knowledge_prompt_fields'
          AND conrelid = 'ai_knowledge_items'::regclass
    ) THEN

        ALTER TABLE ai_knowledge_items
        ADD CONSTRAINT chk_ai_knowledge_prompt_fields
        CHECK (

            (
                prompt_type = 'default'

                AND custom_prompt IS NULL
                AND custom_prompt_hash IS NULL
                AND custom_prompt_embedding IS NULL
                AND default_prompt_hash IS NULL
                AND parent_knowledge_id IS NULL
                AND owner_user_id IS NULL
            )

            OR

            (
                prompt_type = 'custom'

                AND custom_prompt IS NOT NULL
                AND CHAR_LENGTH(BTRIM(custom_prompt))
                    BETWEEN 1 AND 5000

                AND custom_prompt_hash IS NOT NULL
                AND custom_prompt_hash ~ '^[0-9a-f]{64}$'

                AND custom_prompt_embedding IS NOT NULL
                AND embedding IS NOT NULL

                AND default_prompt_hash IS NOT NULL
                AND default_prompt_hash ~ '^[0-9a-f]{64}$'

                AND owner_user_id IS NOT NULL
            )

        );

    END IF;

END $$;


-- ----------------------------------------------------------------------------
-- Historical knowledge reference
-- ----------------------------------------------------------------------------

DO $$
BEGIN

    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'fk_ai_knowledge_parent'
          AND conrelid = 'ai_knowledge_items'::regclass
    ) THEN

        ALTER TABLE ai_knowledge_items
        ADD CONSTRAINT fk_ai_knowledge_parent
        FOREIGN KEY (parent_knowledge_id)
        REFERENCES ai_knowledge_items (id)
        ON DELETE SET NULL;

    END IF;

END $$;


-- ----------------------------------------------------------------------------
-- Custom knowledge ownership
-- ----------------------------------------------------------------------------

DO $$
BEGIN

    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'fk_ai_knowledge_owner'
          AND conrelid = 'ai_knowledge_items'::regclass
    ) THEN

        ALTER TABLE ai_knowledge_items
        ADD CONSTRAINT fk_ai_knowledge_owner
        FOREIGN KEY (owner_user_id)
        REFERENCES users (id)
        ON DELETE CASCADE;

    END IF;

END $$;


-- ----------------------------------------------------------------------------
-- Prevent direct self-reference
-- ----------------------------------------------------------------------------

DO $$
BEGIN

    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'chk_ai_knowledge_parent_reference'
          AND conrelid = 'ai_knowledge_items'::regclass
    ) THEN

        ALTER TABLE ai_knowledge_items
        ADD CONSTRAINT chk_ai_knowledge_parent_reference
        CHECK (
            parent_knowledge_id IS NULL
            OR parent_knowledge_id <> id
        );

    END IF;

END $$;


-- ============================================================================
-- INDEXES
-- ============================================================================


-- ----------------------------------------------------------------------------
-- Default and custom knowledge filtering
-- ----------------------------------------------------------------------------

CREATE INDEX IF NOT EXISTS idx_ai_knowledge_prompt_type
ON ai_knowledge_items (prompt_type);


-- ----------------------------------------------------------------------------
-- Exact custom prompt lookup
-- ----------------------------------------------------------------------------

CREATE INDEX IF NOT EXISTS idx_ai_knowledge_custom_prompt_hash
ON ai_knowledge_items (custom_prompt_hash)
WHERE prompt_type = 'custom';


-- ----------------------------------------------------------------------------
-- Default prompt compatibility
-- ----------------------------------------------------------------------------

CREATE INDEX IF NOT EXISTS idx_ai_knowledge_default_prompt_hash
ON ai_knowledge_items (default_prompt_hash)
WHERE prompt_type = 'custom';


-- ----------------------------------------------------------------------------
-- Historical knowledge lookup
-- ----------------------------------------------------------------------------

CREATE INDEX IF NOT EXISTS idx_ai_knowledge_parent_id
ON ai_knowledge_items (parent_knowledge_id)
WHERE parent_knowledge_id IS NOT NULL;


-- ----------------------------------------------------------------------------
-- Custom knowledge ownership
-- ----------------------------------------------------------------------------

CREATE INDEX IF NOT EXISTS idx_ai_knowledge_owner_user_id
ON ai_knowledge_items (owner_user_id)
WHERE prompt_type = 'custom';


-- ----------------------------------------------------------------------------
-- User-scoped custom knowledge retrieval
-- ----------------------------------------------------------------------------

CREATE INDEX IF NOT EXISTS idx_ai_knowledge_custom_lookup
ON ai_knowledge_items (
    owner_user_id,
    tier,
    log_type,
    default_prompt_hash,
    custom_prompt_hash
)
WHERE prompt_type = 'custom';


-- ============================================================================
-- CUSTOM PROMPT VECTOR INDEX
-- ============================================================================

CREATE INDEX IF NOT EXISTS idx_ai_knowledge_custom_prompt_embedding
ON ai_knowledge_items
USING hnsw (
    custom_prompt_embedding vector_cosine_ops
)
WHERE prompt_type = 'custom'
  AND custom_prompt_embedding IS NOT NULL;


COMMIT;
