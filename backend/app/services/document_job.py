import io
import logging
import uuid
from pathlib import Path
from typing import Any

from sqlmodel import Session, col, func, select

from app.core import db as core_db
from app.core.storage import StorageProvider, storage
from app.models import (
    DocumentJob,
    DocumentJobCreate,
    DocumentJobResourceType,
    DocumentJobStatus,
    DocumentType,
    get_datetime_utc,
)
from app.services.document import DocumentService
from app.services.document_renderer import DocumentRenderer, PdfRasterizer

logger = logging.getLogger(__name__)


class DocumentJobNotFoundError(LookupError):
    """Raised when a DocumentJob record cannot be found."""


class DocumentJobConflictError(ValueError):
    """Raised when a DocumentJob cannot transition from its current status."""


class DocumentJobService:
    @staticmethod
    def create_job(*, session: Session, job_in: DocumentJobCreate) -> DocumentJob:
        """Persist a new DocumentJob record atomically."""
        db_job = DocumentJob.model_validate(job_in)
        session.add(db_job)
        session.commit()
        session.refresh(db_job)
        return db_job

    @staticmethod
    def get_job(*, session: Session, job_id: uuid.UUID) -> DocumentJob | None:
        """Fetch a DocumentJob by primary key."""
        return session.get(DocumentJob, job_id)

    @staticmethod
    def list_jobs(
        *,
        session: Session,
        skip: int = 0,
        limit: int = 100,
    ) -> tuple[list[DocumentJob], int]:
        """Return paginated DocumentJobs ordered newest-first and their total count."""
        statement = select(DocumentJob).order_by(col(DocumentJob.created_at).desc())
        count = session.exec(select(func.count()).select_from(DocumentJob)).one()
        items = list(session.exec(statement.offset(skip).limit(limit)).all())
        return items, count

    @staticmethod
    def enqueue_job(
        session: Session,
        resource_type: DocumentJobResourceType,
        resource_id: uuid.UUID | None = None,
        snapshot_data: dict[str, Any] | None = None,
        idempotency_key: str | None = None,
    ) -> DocumentJob:
        """
        Enqueues an asynchronous document rendering job with idempotency check.
        """
        if resource_type == DocumentJobResourceType.STATEMENT:
            # ADR-0005: Statement snapshots are deferred until process_job
            frozen_snapshot = dict(snapshot_data or {})
        else:
            frozen_snapshot = DocumentRenderer.build_snapshot(
                session=session,
                resource_type=resource_type,
                resource_id=resource_id,
                snapshot_override=snapshot_data,
            )

        if idempotency_key:
            existing = session.exec(
                select(DocumentJob).where(
                    DocumentJob.idempotency_key == idempotency_key
                )
            ).first()
            if existing is not None:
                if (
                    existing.resource_type != resource_type
                    or existing.resource_id != resource_id
                ):
                    raise DocumentJobConflictError(
                        "Idempotency key belongs to another document."
                    )
                if existing.status in {
                    DocumentJobStatus.PENDING,
                    DocumentJobStatus.PROCESSING,
                    DocumentJobStatus.SUCCEEDED,
                }:
                    return existing
                existing.status = DocumentJobStatus.PENDING
                existing.snapshot_data = frozen_snapshot
                existing.error_code = None
                existing.error_message = None
                existing.updated_at = get_datetime_utc()
                session.add(existing)
                session.commit()
                session.refresh(existing)
                return existing
        else:
            idempotency_key = f"{resource_type.value}-{resource_id or uuid.uuid4()}-{uuid.uuid4().hex[:8]}"

        job_in = DocumentJobCreate(
            resource_type=resource_type,
            resource_id=resource_id,
            idempotency_key=idempotency_key,
            snapshot_data=frozen_snapshot,
        )

        db_job = DocumentJob.model_validate(job_in)
        db_job.status = DocumentJobStatus.PENDING
        session.add(db_job)
        session.commit()
        session.refresh(db_job)
        return db_job

    @classmethod
    def process_job_in_background(cls, job_id: uuid.UUID) -> None:
        """Process a document job in a fresh DB session for FastAPI BackgroundTasks."""
        with Session(core_db.engine) as session:
            try:
                cls.process_job(session=session, job_id=job_id)
            except Exception:
                logger.exception(
                    "Background processing failed for document job %s", job_id
                )

    @classmethod
    def process_job(
        cls,
        session: Session,
        job_id: uuid.UUID,
        *,
        storage_provider: StorageProvider = storage,
        pdf_rasterizer: PdfRasterizer | None = None,
    ) -> DocumentJob:
        """
        Processes a pending document job into SUCCEEDED status with generated PDF artifact.
        """
        job = session.get(DocumentJob, job_id)
        if not job:
            raise ValueError("Document job not found")

        job.status = DocumentJobStatus.PROCESSING
        job.updated_at = get_datetime_utc()
        session.add(job)
        session.commit()

        try:
            snapshot = job.snapshot_data or {}
            if job.resource_type == DocumentJobResourceType.STATEMENT or not snapshot:
                snapshot = DocumentRenderer.build_snapshot(
                    session=session,
                    resource_type=job.resource_type,
                    resource_id=job.resource_id,
                    snapshot_override=snapshot,
                )
            rendered = DocumentRenderer.render_pdf(
                snapshot,
                resource_type=job.resource_type,
                job_id=job.id,
                rasterizer=pdf_rasterizer,
            )
            filename = rendered.filename
            entity_type = rendered.entity_type
            entity_id = rendered.entity_id
            if entity_id is None:
                raise ValueError("Rendered document has no entity ID")

            if not rendered.pdf_bytes:
                raise ValueError("DocumentRenderer did not produce PDF bytes")

            sensitivity = {}
            if (
                job.resource_type == DocumentJobResourceType.QUOTATION
                and job.resource_id
            ):
                from app.models import Product, QuotationRevision

                revision = session.get(QuotationRevision, job.resource_id)
                product = (
                    session.get(Product, revision.product_id) if revision else None
                )
                if not product or product.is_medical:
                    sensitivity["sensitivity"] = "medical"
            doc = DocumentService.store_document(
                session=session,
                file=io.BytesIO(rendered.pdf_bytes),
                filename=filename,
                entity_type=entity_type,
                entity_id=entity_id,
                document_type=DocumentType.OTHER,
                mime_type="application/pdf",
                metadata={
                    **sensitivity,
                    "document_job_id": str(job.id),
                    "resource_type": job.resource_type.value,
                    "filename": filename,
                    "pipeline": "playwright_headless",
                },
                folder=f"documents/{job.resource_type.value.lower()}",
                storage_provider=storage_provider,
                commit=False,
            )

            # Mark job succeeded and link persisted Document without mutating snapshot_data
            job.status = DocumentJobStatus.SUCCEEDED
            job.document_id = doc.id
            job.attempt_count += 1
            job.updated_at = get_datetime_utc()
            job.error_message = None
            session.add(job)
            session.commit()
            session.refresh(job)
            return job

        except Exception as e:
            logger.exception("Failed to process document job %s: %s", job_id, e)
            job.status = DocumentJobStatus.FAILED
            job.attempt_count += 1
            job.error_message = str(e)
            job.updated_at = get_datetime_utc()
            session.add(job)
            session.commit()
            session.refresh(job)
            raise

    @classmethod
    def retry_job(cls, *, session: Session, job_id: uuid.UUID) -> DocumentJob:
        """Retry processing for a FAILED or stuck PENDING DocumentJob."""
        job = cls.get_job(session=session, job_id=job_id)
        if not job:
            raise DocumentJobNotFoundError("Document job not found")
        if job.status not in {DocumentJobStatus.FAILED, DocumentJobStatus.PENDING}:
            raise DocumentJobConflictError(
                f"Document job in status '{job.status.value}' cannot be manually processed"
            )
        try:
            return cls.process_job(session=session, job_id=job_id)
        except Exception:
            session.refresh(job)
            return job

    @staticmethod
    def resolve_download_artifact(
        session: Session,
        job_id: uuid.UUID,
        *,
        storage_provider: StorageProvider = storage,
    ) -> tuple[Path, str]:
        """Resolve the persisted PDF file path and download filename for a completed job."""
        job = session.get(DocumentJob, job_id)
        if not job:
            raise LookupError("Document job not found")

        if job.status != DocumentJobStatus.SUCCEEDED:
            raise ValueError(
                f"Document artifact is not ready for download (status: {job.status.value})"
            )

        if not job.document_id:
            raise LookupError("Generated document reference not found")

        artifact = DocumentService.resolve_download(
            session=session,
            document_id=job.document_id,
            storage_provider=storage_provider,
        )
        return artifact.path, artifact.filename
