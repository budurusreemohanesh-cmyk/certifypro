"""Batch creation, column mapping, background generation, progress tracking, and zip export router."""

import os
import glob
import uuid
import zipfile
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
import pandas as pd
from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import String, cast
from sqlalchemy.orm import Session

import app.db as db_module
from app.config import settings
from app.db import get_db
from app.deps import Context, organiser
from app.models.template import Template
from app.models.batch import Batch, BatchStatus
from app.models.certificate import Certificate, CertificateStatus
from app.services import batch_email, card_templates, clubs, demo, svg_engine
from app.services.id_card_engine import generate_qr_code_data_uri
from app.services.app_settings import get_app_settings, verification_url
from app.services.files import read_table, sample_records, send_temporary_file, slugify
import pdf_export

logger = logging.getLogger("certifypro.routers.batches")

router = APIRouter()


def suggest_certificate_mapping(template: Template, columns: List[str]) -> Dict[str, str]:
    """Matches template placeholders to spreadsheet columns by name."""
    keys = [f["key"] for f in template.field_schema if f.get("source") == "spreadsheet"]
    exact = card_templates.suggest_mapping(columns, keys)
    # {{FULL_NAME}} should also find a column called "Name", and so on
    by_field = {card_templates.field_for(col): col for col in reversed(columns)}
    return {
        key: exact.get(key) or by_field[card_templates.field_for(key)]
        for key in keys
        if key in exact or (card_templates.field_for(key) and card_templates.field_for(key) in by_field)
    }


def find_batch_data_file(batch_id: uuid.UUID) -> Optional[str]:
    """Finds the stored data file path for a batch on disk.

    Args:
        batch_id: Batch UUID.

    Returns:
        Absolute filepath if found, else None.
    """
    pattern = os.path.join(settings.data_dir, f"{batch_id}.*")
    matches = glob.glob(pattern)
    return matches[0] if matches else None


def read_batch_table(batch_id: uuid.UUID) -> Optional[pd.DataFrame]:
    """Loads the spreadsheet uploaded for a batch, or None if it is gone."""
    path = find_batch_data_file(batch_id)
    return read_table(path, os.path.splitext(path)[1]) if path else None


def stored_path(relative: Optional[str]) -> Optional[str]:
    """Full path of a generated file, or None if it was never made or has been deleted."""
    if not relative:
        return None
    path = os.path.join(settings.STORAGE_ROOT, relative)
    return path if os.path.exists(path) else None


def has_outdated_link(cert: Certificate, public_app_url: str) -> bool:
    """Whether the certificate prints a verification link with an old web address."""
    printed = (cert.field_values or {}).get(settings.FIELD_KEY_VERIFICATION_URL)
    return printed is not None and printed != verification_url(public_app_url, cert.certificate_id)


def get_batch_or_404(batch_id: uuid.UUID, db: Session, context: Context) -> Batch:
    """Loads one of the club's batches or answers 404."""
    batch = db.query(Batch).filter_by(id=batch_id, club_id=context.club_id).first()
    if not batch:
        raise HTTPException(status_code=404, detail=f"Batch with ID '{batch_id}' not found")
    return batch


def draw(template: Template, field_values: Dict[str, Any]) -> str:
    """Fills in a template. The QR code is made here because it is too large to store."""
    link = field_values.get(settings.FIELD_KEY_VERIFICATION_URL)
    return svg_engine.render_certificate(
        template.svg_content, {**field_values, "QR_CODE": generate_qr_code_data_uri(link or "sample")}
    )


def resolve_field_values(
    template: Template, batch: Batch, row: pd.Series, cert_id: str, public_app_url: str
) -> Dict[str, Any]:
    """Values for every placeholder in the template, for one spreadsheet row."""
    field_values: Dict[str, Any] = {}
    for field in template.field_schema:
        key = field["key"]
        if key == "QR_CODE":
            # Keep the link, so an outdated code can be noticed later
            field_values[settings.FIELD_KEY_VERIFICATION_URL] = verification_url(public_app_url, cert_id)
        elif key == "EVENT_NAME" and not batch.column_mapping.get(key):
            field_values[key] = batch.event_name
        elif field.get("source") == "computed":
            field_values[key] = svg_engine.resolve_computed_field(key, cert_id, public_app_url)
        elif field.get("source") == "spreadsheet":
            # The mapping may be stored either way round: field -> column or column -> field
            mapped_col = batch.column_mapping.get(key) or next(
                (col for col, k in batch.column_mapping.items() if k == key), None
            )
            raw_val = row.get(mapped_col) if mapped_col else None
            field_values[key] = "" if pd.isna(raw_val) else str(raw_val).strip()

    # Ensure CERTIFICATE_ID is always present in field_values for audit
    field_values.setdefault(settings.FIELD_KEY_CERTIFICATE_ID, cert_id)
    return field_values


def process_batch_generation(batch_id: uuid.UUID) -> None:
    """Background task processing row-by-row certificate generation for a batch.

    Safe to run again: certificates that still have their file and an up-to-date link
    are kept, everything else is drawn again under the same certificate ID.

    Args:
        batch_id: UUID of the batch job to generate certificates for.
    """
    db: Session = db_module.SessionLocal()
    try:
        batch = db.query(Batch).filter(Batch.id == batch_id).first()
        if not batch:
            logger.error("Background generation job failed: Batch ID %s not found", batch_id)
            return

        template = db.query(Template).filter(Template.id == batch.template_id).first()
        df = read_batch_table(batch_id)
        if not template or df is None:
            logger.error("Background generation job failed: template or data file missing for batch %s", batch_id)
            batch.status = BatchStatus.FAILED
            db.commit()
            return

        for folder in (settings.output_svg_dir, settings.output_pdf_dir, settings.output_png_dir):
            os.makedirs(folder, exist_ok=True)

        # Failed rows are tried again from scratch
        db.query(Certificate).filter(
            Certificate.batch_id == batch_id, Certificate.status == CertificateStatus.FAILED
        ).delete()
        batch.completed_rows = 0
        batch.failed_rows = 0
        batch.status = BatchStatus.GENERATING
        db.commit()

        app_settings = get_app_settings(db)
        public_app_url = app_settings["public_app_url"]
        blank = draw(template, {f["key"]: " " for f in template.field_schema})
        own = {c.certificate_id: c for c in db.query(Certificate).filter(Certificate.batch_id == batch_id)}
        taken = {r[0] for r in db.query(Certificate.certificate_id).filter(Certificate.batch_id != batch_id)}

        for idx, row in df.iterrows():
            row_num = idx + 1
            try:
                # Another batch for the same event may already use the plain ID
                cert_id = svg_engine.generate_certificate_id(batch.event_name, index=row_num)
                longer_id = svg_engine.generate_certificate_id(f"{batch.event_name} {batch_id.hex[:6]}", index=row_num)
                if longer_id in own or (cert_id in taken and cert_id not in own):
                    cert_id = longer_id

                certificate = own.get(cert_id)
                if certificate and stored_path(certificate.pdf_path) and not has_outdated_link(certificate, public_app_url):
                    batch.completed_rows += 1
                    continue

                if certificate:
                    # Already issued: keep what it says, only refresh the link
                    field_values = dict(certificate.field_values)
                    if settings.FIELD_KEY_VERIFICATION_URL in field_values:
                        field_values[settings.FIELD_KEY_VERIFICATION_URL] = verification_url(public_app_url, cert_id)
                else:
                    field_values = resolve_field_values(template, batch, row, cert_id, public_app_url)

                rendered_svg = draw(template, field_values)

                svg_full_path = os.path.join(settings.output_svg_dir, f"{cert_id}.svg")
                pdf_full_path = os.path.join(settings.output_pdf_dir, f"{cert_id}.pdf")
                png_full_path = os.path.join(settings.output_png_dir, f"{cert_id}.png")
                with open(svg_full_path, "w", encoding="utf-8") as f:
                    f.write(rendered_svg)
                pdf_export.svg_to_pdf(rendered_svg, pdf_full_path, blank=blank)
                pdf_export.svg_to_png(rendered_svg, png_full_path, dpi=app_settings["output_dpi"], blank=blank)

                if not certificate:
                    certificate = Certificate(
                        batch_id=batch.id,
                        certificate_id=cert_id,
                        status=CertificateStatus.GENERATED,
                        issued_at=datetime.now(timezone.utc)
                    )
                    db.add(certificate)
                certificate.field_values = field_values
                certificate.row_index = int(idx)
                certificate.svg_path = os.path.relpath(svg_full_path, settings.STORAGE_ROOT)
                certificate.pdf_path = os.path.relpath(pdf_full_path, settings.STORAGE_ROOT)
                certificate.png_path = os.path.relpath(png_full_path, settings.STORAGE_ROOT)
                batch.completed_rows += 1

            except Exception as row_err:
                logger.error("Error processing row %d for batch %s: %s", row_num, batch_id, row_err, exc_info=True)
                db.add(Certificate(
                    batch_id=batch.id,
                    row_index=int(idx),
                    certificate_id=f"{settings.FAILED_CERTIFICATE_PREFIX}-{batch_id.hex[:6]}-{row_num}",
                    field_values={},
                    status=CertificateStatus.FAILED,
                    error_message=str(row_err),
                    issued_at=datetime.now(timezone.utc)
                ))
                batch.failed_rows += 1

            # Commit often so the progress bar moves
            if row_num % 5 == 0:
                db.commit()

        # Update batch completion status
        if batch.failed_rows > 0 and batch.completed_rows == 0:
            batch.status = BatchStatus.FAILED
        else:
            batch.status = BatchStatus.COMPLETED

        batch.completed_at = datetime.now(timezone.utc)
        db.commit()
        logger.info("Batch %s processing completed: %d succeeded, %d failed", batch_id, batch.completed_rows, batch.failed_rows)

    except Exception as exc:
        logger.error("Unhandled exception in process_batch_generation for batch %s: %s", batch_id, exc, exc_info=True)
        db.rollback()
        batch = db.query(Batch).filter(Batch.id == batch_id).first()
        if batch:
            batch.status = BatchStatus.FAILED
            db.commit()
    finally:
        db.close()


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_batch(
    template_id: uuid.UUID = Form(...),
    event_name: str = Form(...),
    file: UploadFile = File(...),
    context: Context = Depends(organiser), db: Session = Depends(get_db)
) -> Dict[str, Any]:
    """Uploads spreadsheet data file, creates draft batch, and extracts detected column headers.

    Args:
        template_id: Target template UUID.
        event_name: Event name string.
        file: Multipart uploaded CSV or XLSX spreadsheet file.
        db: Injected database session.

    Returns:
        Dict containing batch details, draft status, and detected column names.
    """
    template = db.query(Template).filter_by(id=template_id, club_id=context.club_id).first()
    if not template:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Template with ID '{template_id}' not found"
        )

    filename = file.filename or "data.csv"
    ext = os.path.splitext(filename)[1].lower()

    if ext not in settings.ALLOWED_DATA_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid data file extension '{ext}'. Allowed extensions: {settings.ALLOWED_DATA_EXTENSIONS}"
        )

    contents = await file.read()
    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    if len(contents) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File size exceeds maximum limit of {settings.MAX_UPLOAD_SIZE_MB}MB"
        )

    try:
        df = read_table(contents, ext)
    except Exception as err:
        logger.error("Failed to parse uploaded spreadsheet data file: %s", err)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unable to parse spreadsheet file: {err}"
        ) from err

    if df.empty:
        raise HTTPException(status_code=400, detail="This spreadsheet has no participant rows.")
    if context.club.is_demo and len(df) > demo.MOST_ROWS:
        raise HTTPException(status_code=403, detail=f"The demo is limited to {demo.MOST_ROWS} people per batch.")

    detected_columns = df.columns.tolist()
    total_rows = len(df)

    batch = Batch(
        club_id=context.club_id,
        template_id=template_id,
        event_name=event_name.strip(),
        column_mapping={},
        status=BatchStatus.DRAFT,
        total_rows=total_rows
    )
    db.add(batch)
    db.commit()
    db.refresh(batch)

    os.makedirs(settings.data_dir, exist_ok=True)
    saved_filepath = os.path.join(settings.data_dir, f"{batch.id}{ext}")
    try:
        with open(saved_filepath, "wb") as f:
            f.write(contents)
    except IOError as err:
        logger.error("Failed to save batch data file to disk: %s", err)

    logger.info("Created batch ID %s for event '%s' with %d rows", batch.id, batch.event_name, total_rows)
    return {
        "id": str(batch.id),
        "template_id": str(batch.template_id),
        "event_name": batch.event_name,
        "status": batch.status.value,
        "total_rows": batch.total_rows,
        "completed_rows": batch.completed_rows,
        "failed_rows": batch.failed_rows,
        "detected_columns": detected_columns,
        "suggested_mapping": suggest_certificate_mapping(template, detected_columns),
        "created_at": batch.created_at.isoformat()
    }


@router.patch("/{batch_id}/mapping")
def update_column_mapping(
    batch_id: uuid.UUID,
    payload: Dict[str, Any],
    context: Context = Depends(organiser), db: Session = Depends(get_db)
) -> Dict[str, Any]:
    """Validates and updates column mapping for a draft batch.

    Args:
        batch_id: Batch UUID.
        payload: JSON body containing 'column_mapping' dict.
        db: Injected database session.

    Returns:
        Dict containing updated batch details and status.
    """
    batch = get_batch_or_404(batch_id, db, context)


    template = db.query(Template).filter(Template.id == batch.template_id).first()
    if not template:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Associated template with ID '{batch.template_id}' not found"
        )

    column_mapping = payload.get("column_mapping", payload)
    if not isinstance(column_mapping, dict):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Payload must contain a valid 'column_mapping' dictionary"
        )

    if batch.status == BatchStatus.GENERATING or batch.completed_rows:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Certificates were already issued from this batch, so its setup is locked."
        )

    df = read_batch_table(batch_id)
    if df is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Spreadsheet data file for batch '{batch_id}' not found on disk"
        )

    spreadsheet_columns = df.columns.tolist()

    errors = svg_engine.validate_column_mapping(
        template.field_schema,
        spreadsheet_columns,
        column_mapping
    )

    if errors:
        logger.warning("Column mapping validation failed for batch %s: %s", batch_id, errors)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=errors
        )

    batch.column_mapping = column_mapping
    batch.status = BatchStatus.VALIDATING
    db.commit()
    db.refresh(batch)

    logger.info("Successfully updated column mapping for batch %s", batch_id)
    return {
        "id": str(batch.id),
        "template_id": str(batch.template_id),
        "event_name": batch.event_name,
        "status": batch.status.value,
        "column_mapping": batch.column_mapping,
        "total_rows": batch.total_rows,
        "completed_rows": batch.completed_rows,
        "failed_rows": batch.failed_rows,
        "created_at": batch.created_at.isoformat()
    }


@router.post("/{batch_id}/generate")
def trigger_generation(
    batch_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    context: Context = Depends(organiser), db: Session = Depends(get_db)
) -> Dict[str, Any]:
    """Triggers background bulk generation task for a validated batch.

    Args:
        batch_id: Batch UUID.
        background_tasks: FastAPI background tasks queue.
        db: Injected database session.

    Returns:
        Dict containing generation trigger message and status.
    """
    batch = get_batch_or_404(batch_id, db, context)


    if not batch.column_mapping:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot trigger generation without setting column_mapping"
        )

    if batch.status == BatchStatus.GENERATING:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This batch is already being generated."
        )

    batch.status = BatchStatus.GENERATING
    batch.completed_rows = 0
    batch.failed_rows = 0
    db.commit()

    background_tasks.add_task(process_batch_generation, batch_id)
    logger.info("Enqueued background generation task for batch %s", batch_id)
    return {
        "message": "Certificate generation started",
        "batch_id": str(batch.id),
        "status": batch.status.value
    }


@router.get("/{batch_id}/progress")
def get_batch_progress(
    batch_id: uuid.UUID,
    context: Context = Depends(organiser), db: Session = Depends(get_db)
) -> Dict[str, Any]:
    """Retrieves live completion progress counters and status from database.

    Args:
        batch_id: Batch UUID.
        db: Injected database session.

    Returns:
        Dict containing live completed_rows, total_rows, failed_rows, and status.
    """
    batch = get_batch_or_404(batch_id, db, context)


    return {
        "id": str(batch.id),
        "status": batch.status.value,
        "total_rows": batch.total_rows,
        "completed_rows": batch.completed_rows,
        "failed_rows": batch.failed_rows,
        "created_at": batch.created_at.isoformat(),
        "completed_at": batch.completed_at.isoformat() if batch.completed_at else None
    }


@router.get("/{batch_id}/download-zip")
def download_batch_zip(
    batch_id: uuid.UUID,
    context: Context = Depends(organiser), db: Session = Depends(get_db)
) -> FileResponse:
    """Bundles all generated PDF certificates for a batch into a downloadable ZIP archive.

    Args:
        batch_id: Batch UUID.
        db: Injected database session.

    Returns:
        FileResponse streaming ZIP archive file.
    """
    batch = get_batch_or_404(batch_id, db, context)


    certificates = db.query(Certificate).filter(
        Certificate.batch_id == batch_id,
        Certificate.status == CertificateStatus.GENERATED
    ).all()

    if not certificates:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"No generated certificates found for batch '{batch_id}'"
        )

    paths = [stored_path(cert.pdf_path) for cert in certificates]
    missing = paths.count(None)
    if missing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Files are missing for {missing} of {len(paths)} certificates. Generate the batch again to restore them."
        )

    def build(target: str) -> None:
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zip_file:
            for path in paths:
                zip_file.write(path, arcname=os.path.basename(path))

    return send_temporary_file(build, f"{slugify(batch.event_name)}-certificates.zip", "application/zip")


@router.get("/{batch_id}/certificates")
def get_batch_certificates(
    batch_id: uuid.UUID,
    status_filter: Optional[str] = None,
    context: Context = Depends(organiser), db: Session = Depends(get_db)
) -> List[Dict[str, Any]]:
    """Retrieves all certificate records for a batch, optionally filtered by status.

    Args:
        batch_id: Batch UUID.
        status_filter: Optional status string filter ('pending', 'generated', 'failed').
        db: Injected database session.

    Returns:
        List of certificate dict records.
    """
    batch = get_batch_or_404(batch_id, db, context)


    query = db.query(Certificate).filter(Certificate.batch_id == batch_id)
    if status_filter and status_filter.strip():
        query = query.filter(Certificate.status == status_filter.strip().lower())

    certificates = query.all()
    return [
        {
            "id": str(cert.id),
            "batch_id": str(cert.batch_id),
            "certificate_id": cert.certificate_id,
            "field_values": cert.field_values,
            "svg_path": cert.svg_path,
            "pdf_path": cert.pdf_path,
            "png_path": cert.png_path,
            "qr_code_path": cert.qr_code_path,
            "status": cert.status.value,
            "error_message": cert.error_message,
            "issued_at": cert.issued_at.isoformat()
        }
        for cert in certificates
    ]


def certificate_title(cert: Certificate) -> str:
    """The recipient's name if the template has one, otherwise the first printed value."""
    values = cert.field_values or {}
    printed = {k: str(v) for k, v in values.items() if k not in settings.COMPUTED_FIELD_KEYS and v}
    named = next((v for k, v in printed.items() if card_templates.field_for(k) == "name"), None)
    return named or next(iter(printed.values()), cert.certificate_id)


@router.get("/{batch_id}")
def get_batch(
    batch_id: uuid.UUID,
    search: Optional[str] = None,
    status_filter: Optional[CertificateStatus] = None,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    context: Context = Depends(organiser), db: Session = Depends(get_db)
) -> Dict[str, Any]:
    """Batch details, what is needed to finish a draft, and one page of certificates."""
    batch = get_batch_or_404(batch_id, db, context)

    query = db.query(Certificate).filter(Certificate.batch_id == batch_id)
    if status_filter:
        query = query.filter(Certificate.status == status_filter)
    if search and search.strip():
        # Certificates have free-form fields, so search the ID and all printed values
        text = search.strip()
        query = query.filter(
            Certificate.certificate_id.icontains(text, autoescape=True)
            | cast(Certificate.field_values, String).icontains(text, autoescape=True)
        )
    total = query.count()
    page = query.order_by(Certificate.issued_at, Certificate.certificate_id).offset(offset).limit(limit).all()

    columns: List[str] = []
    samples: List[Dict[str, Any]] = []
    try:
        df = read_batch_table(batch_id)
        if df is not None:
            columns, samples = df.columns.tolist(), sample_records(df)
    except Exception as err:
        logger.warning("Could not read data file for batch %s: %s", batch_id, err)

    generated = db.query(Certificate).filter(
        Certificate.batch_id == batch_id, Certificate.status == CertificateStatus.GENERATED
    ).all()
    public_app_url = get_app_settings(db)["public_app_url"]
    return {
        **batch_summary(batch),
        "detected_columns": columns,
        "suggested_mapping": suggest_certificate_mapping(batch.template, columns),
        "sample_records": samples,
        "email": batch_email.summary(db, Certificate, batch_id),
        "email_column": batch_email.suggest_column(columns),
        "missing_files": sum(not stored_path(c.pdf_path) for c in generated),
        "outdated_links": sum(has_outdated_link(c, public_app_url) for c in generated),
        "certificates_total": total,
        "certificates": [
            {
                "id": str(c.id),
                "certificate_id": c.certificate_id,
                "title": certificate_title(c),
                "status": c.status.value,
                "error_message": c.error_message,
                "issued_at": c.issued_at.isoformat(),
                "email": c.email,
                "email_status": c.email_status,
                "email_error": c.email_error,
            }
            for c in page
        ],
    }


def get_certificate_or_404(certificate_id: uuid.UUID, db: Session, context: Context) -> Certificate:
    """Loads one of the club's certificates by its database ID or answers 404."""
    certificate = db.query(Certificate).join(Batch).filter(
        Certificate.id == certificate_id, Batch.club_id == context.club_id
    ).first()
    if not certificate:
        raise HTTPException(status_code=404, detail="Certificate not found")
    return certificate


@router.get("/certificates/{certificate_id}/preview")
def preview_certificate(certificate_id: uuid.UUID, context: Context = Depends(organiser), db: Session = Depends(get_db)) -> Dict[str, str]:
    """Draws one issued certificate from its saved values."""
    certificate = get_certificate_or_404(certificate_id, db, context)
    return {"svg": draw(certificate.batch.template, certificate.field_values)}


@router.get("/certificates/{certificate_id}/download")
def download_certificate(certificate_id: uuid.UUID, context: Context = Depends(organiser), db: Session = Depends(get_db)) -> FileResponse:
    """Downloads one certificate as a PDF."""
    certificate = get_certificate_or_404(certificate_id, db, context)
    path = stored_path(certificate.pdf_path)
    if not path:
        raise HTTPException(status_code=409, detail="This certificate's file is missing. Generate the batch again to restore it.")
    return FileResponse(path, media_type="application/pdf", filename=f"{certificate.certificate_id}.pdf")


@router.post("/{batch_id}/email/test")
def send_test_email(
    batch_id: uuid.UUID, form: batch_email.EmailRequest, context: Context = Depends(organiser), db: Session = Depends(get_db)
) -> Dict[str, str]:
    """Sends the first person's email to the organiser."""
    batch = get_batch_or_404(batch_id, db, context)
    return batch_email.send_test(db, context, Certificate, batch, read_batch_table(batch_id), form, certificate_title)


@router.post("/{batch_id}/email", status_code=202)
def email_certificates(
    batch_id: uuid.UUID, form: batch_email.EmailRequest, tasks: BackgroundTasks,
    context: Context = Depends(organiser), db: Session = Depends(get_db)
) -> Dict[str, int]:
    """Emails everyone their own certificate in the background."""
    batch = get_batch_or_404(batch_id, db, context)
    return batch_email.start(db, context, Certificate, batch, read_batch_table(batch_id), form, tasks, certificate_title)


@router.delete("/{batch_id}", status_code=204)
def delete_batch(
    batch_id: uuid.UUID, context: Context = Depends(organiser), db: Session = Depends(get_db)
) -> None:
    """Deletes a batch with its certificates and files."""
    batch = get_batch_or_404(batch_id, db, context)
    if batch.status == BatchStatus.GENERATING:
        raise HTTPException(status_code=409, detail="This batch is still being created. Delete it when it has finished.")
    clubs.delete_batch(db, batch)


def batch_summary(b: Batch) -> Dict[str, Any]:
    """Fields shown wherever a batch is listed."""
    return {
        "id": str(b.id),
        "template_id": str(b.template_id),
        "template_name": b.template.name if b.template else None,
        "event_name": b.event_name,
        "column_mapping": b.column_mapping,
        "status": b.status.value,
        "total_rows": b.total_rows,
        "completed_rows": b.completed_rows,
        "failed_rows": b.failed_rows,
        "created_at": b.created_at.isoformat(),
        "completed_at": b.completed_at.isoformat() if b.completed_at else None
    }


@router.get("")
@router.get("/")
def list_batches(
    limit: int = 100,
    offset: int = 0,
    context: Context = Depends(organiser), db: Session = Depends(get_db)
) -> List[Dict[str, Any]]:
    """Retrieves all certificate generation batches ordered by creation date.

    Args:
        limit: Max records to return.
        offset: Record pagination offset.
        db: Injected database session.

    Returns:
        List of batch records.
    """
    batches = db.query(Batch).filter(Batch.club_id == context.club_id).order_by(Batch.created_at.desc()).offset(offset).limit(limit).all()
    return [batch_summary(b) for b in batches]
