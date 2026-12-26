from hashlib import sha256

from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine

from app.db.session import get_engine
from app.models import Base


def create_tables(engine: Engine | None = None) -> None:
    engine = engine or get_engine()
    with engine.begin() as connection:
        connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        Base.metadata.create_all(bind=connection)
        _migrate_rag_schema(connection)
        _migrate_mcp_schema(connection)


def _migrate_rag_schema(connection: Connection) -> None:
    connection.execute(
        text("ALTER TABLE documents ADD COLUMN IF NOT EXISTS filename VARCHAR(500)")
    )
    connection.execute(
        text("ALTER TABLE documents ADD COLUMN IF NOT EXISTS category VARCHAR(10)")
    )
    connection.execute(
        text("ALTER TABLE documents ADD COLUMN IF NOT EXISTS uploaded_at TIMESTAMPTZ")
    )
    connection.execute(
        text("ALTER TABLE documents ADD COLUMN IF NOT EXISTS file_hash VARCHAR(64)")
    )
    connection.execute(
        text("ALTER TABLE document_chunks ADD COLUMN IF NOT EXISTS chunk_index INTEGER")
    )
    connection.execute(
        text(
            "UPDATE documents SET filename = COALESCE(NULLIF(filename, ''), "
            "NULLIF(title, ''), NULLIF(source, ''), 'legacy-document-' || id::text) "
            "WHERE filename IS NULL OR filename = ''"
        )
    )
    connection.execute(
        text(
            "UPDATE documents SET uploaded_at = COALESCE(uploaded_at, created_at, "
            "CURRENT_TIMESTAMP) WHERE uploaded_at IS NULL"
        )
    )

    legacy_documents = connection.execute(
        text(
            "SELECT id, title, source FROM documents "
            "WHERE file_hash IS NULL ORDER BY id"
        )
    ).mappings().all()
    for document in legacy_documents:
        chunk_texts = connection.execute(
            text(
                "SELECT chunk_text FROM document_chunks "
                "WHERE document_id = :document_id ORDER BY id"
            ),
            {"document_id": document["id"]},
        ).scalars().all()
        extracted_text = "\n".join(chunk_texts)
        hash_source = (
            f"legacy:{document['id']}:{document['title']}:{document['source']}:"
            f"{extracted_text}"
        )
        connection.execute(
            text("UPDATE documents SET file_hash = :file_hash WHERE id = :document_id"),
            {
                "file_hash": sha256(hash_source.encode("utf-8")).hexdigest(),
                "document_id": document["id"],
            },
        )

    connection.execute(
        text(
            "WITH ranked_chunks AS ("
            "SELECT id, ROW_NUMBER() OVER (PARTITION BY document_id ORDER BY id) - 1 "
            "AS chunk_position FROM document_chunks) "
            "UPDATE document_chunks AS chunk SET chunk_index = ranked_chunks.chunk_position "
            "FROM ranked_chunks WHERE chunk.id = ranked_chunks.id "
            "AND chunk.chunk_index IS NULL"
        )
    )
    connection.execute(text("ALTER TABLE documents ALTER COLUMN filename SET NOT NULL"))
    connection.execute(
        text("ALTER TABLE documents ALTER COLUMN uploaded_at SET DEFAULT CURRENT_TIMESTAMP")
    )
    connection.execute(text("ALTER TABLE documents ALTER COLUMN uploaded_at SET NOT NULL"))
    connection.execute(text("ALTER TABLE documents ALTER COLUMN file_hash SET NOT NULL"))
    connection.execute(
        text("ALTER TABLE document_chunks ALTER COLUMN chunk_index SET NOT NULL")
    )
    connection.execute(
        text(
            "DO $$ BEGIN "
            "IF NOT EXISTS (SELECT 1 FROM pg_constraint "
            "WHERE conname = 'ck_documents_category' "
            "AND conrelid = 'documents'::regclass) THEN "
            "ALTER TABLE documents ADD CONSTRAINT ck_documents_category "
            "CHECK (category IS NULL OR category IN ('HR', 'IT')); "
            "END IF; END $$"
        )
    )
    connection.execute(
        text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_documents_file_hash "
            "ON documents (file_hash)"
        )
    )
    connection.execute(
        text("CREATE INDEX IF NOT EXISTS ix_documents_filename ON documents (filename)")
    )
    connection.execute(
        text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_document_chunks_document_index "
            "ON document_chunks (document_id, chunk_index)"
        )
    )
    connection.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_document_chunks_embedding_hnsw "
            "ON document_chunks USING hnsw (embedding vector_cosine_ops)"
        )
    )


def _migrate_mcp_schema(connection: Connection) -> None:
    connection.execute(
        text("ALTER TABLE employees ADD COLUMN IF NOT EXISTS designation VARCHAR(120)")
    )
    connection.execute(
        text("ALTER TABLE support_tickets ADD COLUMN IF NOT EXISTS category VARCHAR(80)")
    )
    connection.execute(
        text("ALTER TABLE support_tickets ADD COLUMN IF NOT EXISTS priority VARCHAR(30)")
    )
    connection.execute(
        text("ALTER TABLE support_tickets ADD COLUMN IF NOT EXISTS request_key VARCHAR(36)")
    )
    connection.execute(
        text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_support_tickets_request_key "
            "ON support_tickets (request_key)"
        )
    )


if __name__ == "__main__":
    create_tables()
