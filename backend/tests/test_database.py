import os
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import Mock, patch
from uuid import uuid4

from pgvector.sqlalchemy import Vector
from sqlalchemy import text
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Session

from app.config import Settings
from app.db.init_db import create_tables
from app.db.session import create_database_engine
from app.models import Base, Document, DocumentChunk, Employee, LeaveBalance
from app.rag.embeddings import EMBEDDING_DIMENSIONS, generate_embedding
from app.rag.repository import find_similar_document_chunks, search_policy_chunks
from app.repositories.employees import (
    get_employee_by_id,
    get_leave_balances_for_employee,
)


class DatabaseModelTests(unittest.TestCase):
    def test_database_url_uses_the_exact_environment_variable(self) -> None:
        url = "postgresql://workmate:secret@ep-example.neon.tech/workmate?sslmode=require"
        with patch.dict(os.environ, {"DATABASE_URL": url}):
            configured_settings = Settings(_env_file=None)

        self.assertIsNotNone(configured_settings.database_url)
        self.assertEqual(configured_settings.database_url.get_secret_value(), url)

    def test_rag_settings_use_environment_values(self) -> None:
        values = {
            "POLICY_DOCUMENTS_DIR": "data/policies",
            "EMBEDDING_MODEL_NAME": "local/example-model",
            "RAG_TOP_K": "7",
            "RAG_SIMILARITY_THRESHOLD": "0.72",
        }
        with patch.dict(os.environ, values):
            configured_settings = Settings(_env_file=None)

        self.assertEqual(
            configured_settings.policy_documents_dir,
            Path(__file__).resolve().parents[1] / "data" / "policies",
        )
        self.assertEqual(configured_settings.embedding_model_name, "local/example-model")
        self.assertEqual(configured_settings.rag_top_k, 7)
        self.assertEqual(configured_settings.rag_similarity_threshold, 0.72)

    def test_engine_uses_postgresql_with_psycopg(self) -> None:
        engine = create_database_engine(
            "postgresql://workmate:secret@ep-example.neon.tech/workmate?sslmode=require"
        )
        try:
            self.assertEqual(engine.dialect.name, "postgresql")
            self.assertEqual(engine.dialect.driver, "psycopg")
        finally:
            engine.dispose()

    def test_engine_rejects_non_postgresql_urls(self) -> None:
        with self.assertRaisesRegex(ValueError, "PostgreSQL with Psycopg 3"):
            create_database_engine("example+driver://user:secret@host/database")

    def test_models_register_structured_and_rag_tables(self) -> None:
        self.assertEqual(
            set(Base.metadata.tables),
            {
                "employees",
                "leave_balances",
                "support_tickets",
                "documents",
                "document_chunks",
            },
        )

    def test_document_chunk_uses_384_dimensional_pgvector_and_jsonb(self) -> None:
        embedding_type = DocumentChunk.__table__.c.embedding.type

        self.assertIsInstance(embedding_type, Vector)
        self.assertEqual(embedding_type.dim, EMBEDDING_DIMENSIONS)
        self.assertEqual(
            DocumentChunk.__table__.c["metadata"].type.__class__.__name__, "JSONB"
        )

    def test_embedding_generation_validates_size_and_normalizes(self) -> None:
        model = Mock()
        model.encode.return_value = [[0.25] * EMBEDDING_DIMENSIONS]
        with patch("app.rag.embeddings.get_embedding_model", return_value=model):
            embedding = generate_embedding("annual leave policy")

        self.assertEqual(len(embedding), EMBEDDING_DIMENSIONS)
        model.encode.assert_called_once_with(
            ["annual leave policy"],
            batch_size=1,
            normalize_embeddings=True,
            show_progress_bar=False,
        )

    def test_cosine_retrieval_uses_pgvector_operator(self) -> None:
        session = Mock()
        session.scalars.return_value.all.return_value = []

        chunks = find_similar_document_chunks(session, [0.0] * EMBEDDING_DIMENSIONS)

        self.assertEqual(chunks, [])
        statement = session.scalars.call_args.args[0]
        self.assertIn("<=>", str(statement.compile(dialect=postgresql.dialect())))

    def test_invalid_embedding_and_limit_are_rejected(self) -> None:
        session = Mock()
        with self.assertRaisesRegex(ValueError, "384 dimensions"):
            find_similar_document_chunks(session, [0.0])
        with self.assertRaisesRegex(ValueError, "between 1 and 100"):
            find_similar_document_chunks(
                session, [0.0] * EMBEDDING_DIMENSIONS, limit=0
            )


TEST_DATABASE_URL = os.getenv("WORKMATE_MCP_TEST_DATABASE_URL")


@unittest.skipUnless(
    TEST_DATABASE_URL,
    "Set WORKMATE_MCP_TEST_DATABASE_URL to an isolated test database.",
)
class NeonIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.engine = create_database_engine(TEST_DATABASE_URL)
        create_tables(cls.engine)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.engine.dispose()

    def test_postgres_connection_and_pgvector_extension(self) -> None:
        with self.engine.connect() as connection:
            self.assertEqual(connection.execute(text("SELECT 1")).scalar_one(), 1)
            extension_exists = connection.execute(
                text(
                    "SELECT EXISTS "
                    "(SELECT 1 FROM pg_extension WHERE extname = 'vector')"
                )
            ).scalar_one()

        self.assertTrue(extension_exists)

    def test_employee_and_leave_balance_retrieval(self) -> None:
        suffix = uuid4().hex
        with self.engine.connect() as connection:
            session = Session(bind=connection, expire_on_commit=False)
            try:
                employee = Employee(
                    employee_number=f"TEST-{suffix[:20]}",
                    full_name="WorkMate Integration Test",
                    email=f"workmate-{suffix}@example.invalid",
                )
                session.add(employee)
                session.flush()
                session.add(
                    LeaveBalance(
                        employee_id=employee.id,
                        leave_type="annual",
                        balance_days=Decimal("12.50"),
                    )
                )
                session.flush()

                found_employee = get_employee_by_id(session, employee.id)
                balances = get_leave_balances_for_employee(session, employee.id)

                self.assertIsNotNone(found_employee)
                self.assertEqual(found_employee.employee_number, employee.employee_number)
                self.assertEqual(len(balances), 1)
                self.assertEqual(balances[0].balance_days, Decimal("12.50"))
            finally:
                session.rollback()
                session.close()

    def test_invalid_employee_id_returns_none(self) -> None:
        with self.engine.connect() as connection:
            with Session(bind=connection) as session:
                self.assertIsNone(get_employee_by_id(session, -1))
                self.assertIsNone(get_employee_by_id(session, 2_147_483_647))
                self.assertIsNone(get_leave_balances_for_employee(session, -1))

    def test_pgvector_search_finds_inserted_policy_chunk(self) -> None:
        suffix = uuid4().hex
        embedding = [0.0] * EMBEDDING_DIMENSIONS
        embedding[0] = 1.0

        with self.engine.connect() as connection:
            session = Session(bind=connection, expire_on_commit=False)
            try:
                document = Document(
                    filename=f"it_security_{suffix}.txt",
                    category="IT",
                    file_hash=(suffix * 2),
                    title=f"it_security_{suffix}.txt",
                    source=f"it_security_{suffix}.txt",
                )
                session.add(document)
                session.flush()
                session.add(
                    DocumentChunk(
                        document_id=document.id,
                        chunk_text="Use multi-factor authentication.",
                        embedding=embedding,
                        chunk_index=0,
                        chunk_metadata={"page_number": None, "category": "IT"},
                    )
                )
                session.flush()

                matches = search_policy_chunks(
                    session,
                    embedding,
                    limit=3,
                    similarity_threshold=0.99,
                )

                self.assertEqual(len(matches), 1)
                self.assertEqual(matches[0][0].chunk_text, "Use multi-factor authentication.")
                self.assertEqual(matches[0][1].category, "IT")
                self.assertAlmostEqual(matches[0][2], 1.0, places=4)
            finally:
                session.rollback()
                session.close()


if __name__ == "__main__":
    unittest.main()
