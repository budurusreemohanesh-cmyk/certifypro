"""ID Card Generator router: designs, batches, generation, downloads and verification."""

import glob
import json
import logging
import os
import uuid
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import pandas as pd
from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

import app.db as db_module
import pdf_export
from app.config import settings
from app.db import get_db
from app.deps import Context, organiser
from app.models.account import Club
from app.models.check_in import CheckIn
from app.models.id_card import IdCardTemplate, IdCardBatch, ParticipantCard, CardStatus
from app.services import batch_email, card_templates, clubs, demo, id_card_engine, photos
from app.services.app_settings import get_app_settings, verification_url
from app.services.security import limit
from app.services.files import read_table, safe_filename, sample_records, send_temporary_file, send_thumbnail, slugify

logger = logging.getLogger("certifypro.routers.id_cards")

router = APIRouter()

STARTER_TEMPLATE_NAME = "Classic Event Badge"

SAMPLE_PERSON = {
    "name": "Alex Mercer",
    "role": "Participant",
    "team_name": "ByteCrafters",
    "college": "City College",
    "phone": "00000 00000",
    "social_handle": "alex_codes",
    "registration_id": "EVENT-0001",
    "participant_id": "EVENT-0001",
    "seat_no": "A-12",
    "watermark": "MERCER",
}


def id_card_dir(*parts: str) -> str:
    """Storage folder for ID card files, created on first use."""
    path = os.path.join(settings.STORAGE_ROOT, "id_cards", *parts)
    os.makedirs(path, exist_ok=True)
    return path


def ensure_built_in_templates(db: Session) -> None:
    """Adds the design that ships with the app. Runs once at startup, so requests can't add it twice."""
    starter = db.query(IdCardTemplate).filter(
        IdCardTemplate.club_id.is_(None), IdCardTemplate.name == STARTER_TEMPLATE_NAME
    ).first()
    if not starter:
        db.add(IdCardTemplate(name=STARTER_TEMPLATE_NAME, is_default=True, **card_templates.starter_badge()))

    for old in db.query(IdCardTemplate).filter(IdCardTemplate.name == "GDG InnoHacks Official Badge"):
        if not old.config.get("template_type"):
            # Saved by an older version. Without a type it was drawn with the InnoHacks artwork.
            old.config = {**old.config, "template_type": "gdg_badge"}
    db.commit()


def find_id_batch_data_file(batch_id: uuid.UUID) -> Optional[str]:
    """Finds the stored participant data file path for an ID card batch on disk."""
    matches = glob.glob(os.path.join(glob.escape(id_card_dir("data")), f"{batch_id}.*"))
    return matches[0] if matches else None


def read_batch_table(batch_id: uuid.UUID) -> Optional[pd.DataFrame]:
    """Loads the spreadsheet uploaded for a batch, or None if it is gone."""
    path = find_id_batch_data_file(batch_id)
    return read_table(path, os.path.splitext(path)[1]) if path else None


def get_batch_or_404(batch_id: uuid.UUID, db: Session, context: Context) -> IdCardBatch:
    """Loads one of the club's batches or answers 404."""
    batch = db.query(IdCardBatch).filter_by(id=batch_id, club_id=context.club_id).first()
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found")
    return batch


def stored_path(relative: Optional[str]) -> Optional[str]:
    """Full path of a generated file, or None if it was never made or has been deleted."""
    if not relative:
        return None
    path = os.path.join(settings.STORAGE_ROOT, relative)
    return path if os.path.exists(path) else None


def has_all_files(card: ParticipantCard) -> bool:
    """Whether the PDF and both images of a card are still on disk."""
    return all(stored_path(p) for p in (card.pdf_path, card.front_png_path, card.back_png_path))


def get_template_or_404(template_id: uuid.UUID, db: Session, context: Context) -> IdCardTemplate:
    """Loads a design that belongs to the club or ships with the app."""
    template = db.query(IdCardTemplate).filter(
        IdCardTemplate.id == template_id,
        or_(IdCardTemplate.club_id == context.club_id, IdCardTemplate.club_id.is_(None)),
    ).first()
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")
    return template


def template_config(template: IdCardTemplate, event_name: str, url: str) -> Dict[str, Any]:
    """Everything the engine needs to draw a card with this design."""
    return {
        **(template.config or {}),
        "orientation": template.orientation,
        "width": template.width,
        "height": template.height,
        "event_name": event_name,
        "verification_url": url,
    }


def template_response(t: IdCardTemplate) -> Dict[str, Any]:
    """Template details without the SVG source, which can be several megabytes."""
    config = {k: v for k, v in (t.config or {}).items() if k not in ("front_svg", "back_svg")}
    return {
        "id": str(t.id),
        "name": t.name,
        "orientation": t.orientation,
        "width": t.width,
        "height": t.height,
        "config": config,
        "field_schema": t.field_schema,
        "is_default": t.is_default,
        "built_in": t.club_id is None,
        "editable": t.design is not None,
        "created_at": t.created_at.isoformat() if t.created_at else None,
    }


# --- Pydantic Request/Response Models ---

class PreviewRequest(BaseModel):
    """Which design to draw and what to put on it."""

    template_id: Optional[uuid.UUID] = None
    template_config: Optional[Dict[str, Any]] = None
    orientation: Optional[str] = "portrait"
    sample_data: Optional[Dict[str, Any]] = None
    event_name: Optional[str] = None
    # Shows this person's uploaded photo
    batch_id: Optional[uuid.UUID] = None
    row_index: Optional[int] = None


class MappingUpdateRequest(BaseModel):
    """Column matching and row choices for a draft batch."""

    column_mapping: Dict[str, str]
    excluded_row_indices: Optional[List[int]] = Field(default_factory=list)
    id_prefix: Optional[str] = None
    event_code: Optional[str] = None


# --- Background Worker ---

def _render_single_card_worker(item: Dict[str, Any]) -> Dict[str, Any]:
    """Worker task to render PNGs and a 2-page PDF for one card."""
    participant_id = item["participant_id"]
    file_stem = safe_filename(participant_id)
    try:
        # Only photos uploaded to this batch are used. Spreadsheet values must never open files or addresses.
        details = {**item["participant_data"], "photo_url": photos.photo_data(item["batch_id"], item["idx"])}
        front_svg = id_card_engine.generate_id_card_front_svg(details, item["card_cfg"])
        back_svg = id_card_engine.generate_id_card_back_svg(details, item["card_cfg"])

        front_png_path = os.path.join(id_card_dir("output", "png"), f"{file_stem}_front.png")
        back_png_path = os.path.join(id_card_dir("output", "png"), f"{file_stem}_back.png")
        pdf_path = os.path.join(id_card_dir("output", "pdf"), f"{file_stem}.pdf")
        blank = item["blank"]
        for svg, path, empty in ((front_svg, front_png_path, blank[0]), (back_svg, back_png_path, blank[1])):
            pdf_export.svg_to_png(svg, path, dpi=item["dpi"], blank=empty, inches=pdf_export.CARD_INCHES)
        id_card_engine.render_participant_card_pdf(front_svg, back_svg, pdf_path, blank)

        return {
            "idx": item["idx"],
            "success": True,
            "front_png_path": os.path.relpath(front_png_path, settings.STORAGE_ROOT),
            "back_png_path": os.path.relpath(back_png_path, settings.STORAGE_ROOT),
            "pdf_path": os.path.relpath(pdf_path, settings.STORAGE_ROOT),
            "verification_url": item["card_cfg"]["verification_url"],
        }
    except Exception as card_err:
        logger.error("Worker failed to render card for participant %s: %s", participant_id, card_err, exc_info=True)
        return {"idx": item["idx"], "success": False, "error": str(card_err)}


def card_task(
    batch: IdCardBatch, template: IdCardTemplate, row_index: int, participant_id: str, data: Dict[str, Any],
    app_settings: Dict[str, Any], blank: Any,
) -> Dict[str, Any]:
    """Everything a worker needs to draw one card, without touching the database."""
    return {
        "idx": row_index,
        "batch_id": batch.id,
        "participant_id": participant_id,
        "participant_data": data,
        "dpi": app_settings["output_dpi"],
        "blank": blank,
        "card_cfg": template_config(
            template, batch.event_name, verification_url(app_settings["public_app_url"], participant_id)
        ),
    }


def store_drawing(card: ParticipantCard, drawing: Dict[str, Any]) -> None:
    """Records the files a worker made."""
    card.front_png_path = drawing["front_png_path"]
    card.back_png_path = drawing["back_png_path"]
    card.pdf_path = drawing["pdf_path"]
    card.qr_payload = drawing["verification_url"]
    card.status = CardStatus.GENERATED
    card.error_message = None


def _count_cards(db: Session, batch_id: uuid.UUID, card_status: CardStatus) -> int:
    return db.query(ParticipantCard).filter(
        ParticipantCard.batch_id == batch_id, ParticipantCard.status == card_status
    ).count()


def process_id_batch_generation(batch_id: uuid.UUID) -> None:
    """Background task generating PNGs and 2-page PDFs in parallel.

    Safe to run again on a finished batch: cards that still have their files and an
    up-to-date QR link are kept, everything else is drawn again under the same ID.
    """
    db: Session = db_module.SessionLocal()
    try:
        batch = db.query(IdCardBatch).filter(IdCardBatch.id == batch_id).first()
        if not batch:
            logger.error("Background ID card generation failed: Batch %s not found", batch_id)
            return

        template = db.query(IdCardTemplate).filter(IdCardTemplate.id == batch.template_id).first()
        df = read_batch_table(batch_id)
        if not template or df is None:
            logger.error("Background ID card generation failed: template or data file missing for batch %s", batch_id)
            batch.status = "failed"
            db.commit()
            return

        batch.status = "generating"
        db.commit()

        app_settings = get_app_settings(db)
        excluded_set = set(batch.excluded_row_indices or [])
        prefix = batch.id_prefix or f"{batch.event_code}-P"

        existing_cards = db.query(ParticipantCard).filter(ParticipantCard.batch_id == batch_id).all()
        existing_by_row = {card.row_index: card for card in existing_cards}

        # Keep track of issued IDs to guarantee global uniqueness across all batches
        used_ids = {r[0] for r in db.query(ParticipantCard.participant_id).all() if r[0]}

        blank = id_card_engine.blank_card(template_config(template, batch.event_name, ""))

        tasks_to_run = []
        for idx, row in df.iterrows():
            if idx in excluded_set:
                continue

            card = existing_by_row.get(idx)
            if card and card.status == CardStatus.GENERATED and has_all_files(card) \
                    and card.qr_payload == verification_url(app_settings["public_app_url"], card.participant_id):
                continue

            row_num = idx + 1

            # Build record from column mapping
            participant_data: Dict[str, Any] = {}
            for field_key, col_name in batch.column_mapping.items():
                raw_val = row.get(col_name) if col_name else None
                participant_data[field_key] = "" if pd.isna(raw_val) else str(raw_val).strip()

            # Assign globally unique participant ID
            row_unique_id = row.get("Unique Participant ID")
            row_unique_id = "" if pd.isna(row_unique_id) else str(row_unique_id).strip()
            registration_id = participant_data.get("registration_id")
            if card and card.participant_id:
                participant_id = card.participant_id
            elif row_unique_id and row_unique_id not in used_ids:
                participant_id = row_unique_id
            elif registration_id and registration_id not in used_ids:
                participant_id = registration_id
            else:
                seq = row_num
                participant_id = id_card_engine.generate_participant_id(prefix, seq)
                while participant_id in used_ids:
                    seq += 1
                    participant_id = id_card_engine.generate_participant_id(prefix, seq)

            used_ids.add(participant_id)
            participant_data["participant_id"] = participant_id

            if not card:
                card = ParticipantCard(
                    batch_id=batch.id,
                    participant_id=participant_id,
                    row_index=idx,
                    issued_at=datetime.now(timezone.utc),
                )
                db.add(card)
                existing_by_row[idx] = card

            card.name = participant_data.get("name") or f"Participant {row_num}"
            card.role = participant_data.get("role")
            card.team_name = participant_data.get("team_name")
            card.college = participant_data.get("college")
            card.phone = participant_data.get("phone")
            card.photo_url = participant_data.get("photo_url")
            card.social_handle = participant_data.get("social_handle")
            card.field_values = participant_data
            card.status = CardStatus.PENDING
            card.error_message = None

            tasks_to_run.append(card_task(batch, template, idx, participant_id, participant_data, app_settings, blank))

        db.flush()
        batch.completed_rows = _count_cards(db, batch_id, CardStatus.GENERATED)
        batch.failed_rows = 0
        db.commit()

        if tasks_to_run:
            logger.info("Running parallel generation of %d cards with 8 workers...", len(tasks_to_run))
            with ThreadPoolExecutor(max_workers=8) as executor:
                futures = [executor.submit(_render_single_card_worker, t) for t in tasks_to_run]
                for future in as_completed(futures):
                    res = future.result()
                    card = existing_by_row[res["idx"]]
                    if res["success"]:
                        store_drawing(card, res)
                        batch.completed_rows += 1
                    else:
                        card.status = CardStatus.FAILED
                        card.error_message = res["error"]
                        batch.failed_rows += 1
                    db.commit()

        batch.status = "failed" if batch.failed_rows and not batch.completed_rows else "completed"
        batch.completed_at = datetime.now(timezone.utc)
        db.commit()
        logger.info("ID Card Batch %s finished: %d completed, %d failed", batch_id, batch.completed_rows, batch.failed_rows)

    except Exception as exc:
        logger.error("Unhandled error in ID card batch generation %s: %s", batch_id, exc, exc_info=True)
        db.rollback()
        batch = db.query(IdCardBatch).filter(IdCardBatch.id == batch_id).first()
        if batch:
            batch.status = "failed"
            db.commit()
    finally:
        db.close()


# --- Templates ---

@router.get("/templates")
def list_id_card_templates(context: Context = Depends(organiser), db: Session = Depends(get_db)) -> List[Dict[str, Any]]:
    """Lists the club's designs and the ones that ship with the app."""
    designs = db.query(IdCardTemplate).filter(
        or_(IdCardTemplate.club_id == context.club_id, IdCardTemplate.club_id.is_(None))
    ).order_by(IdCardTemplate.created_at)
    return [template_response(t) for t in designs]


def read_design(value: Optional[str]) -> Optional[Dict[str, Any]]:
    """Parses the design editor's own description of a design."""
    if not value:
        return None
    try:
        design = json.loads(value)
    except ValueError:
        design = None
    if not isinstance(design, dict) or design.get("version") != 1:
        raise HTTPException(status_code=422, detail="This design couldn't be read. Reload the page and try again.")
    return design


async def _read_svg(upload: UploadFile) -> str:
    contents = await upload.read()
    if os.path.splitext(upload.filename or "")[1].lower() not in settings.ALLOWED_TEMPLATE_EXTENSIONS:
        raise HTTPException(status_code=400, detail="Designs must be SVG files.")
    if len(contents) > settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024:
        raise HTTPException(status_code=413, detail=f"File exceeds limit of {settings.MAX_UPLOAD_SIZE_MB}MB")
    try:
        return contents.decode("utf-8-sig")
    except UnicodeDecodeError as err:
        raise HTTPException(status_code=400, detail="File content is not valid UTF-8 text") from err


@router.post("/templates", status_code=status.HTTP_201_CREATED)
async def upload_id_card_template(
    front: UploadFile = File(...),
    back: Optional[UploadFile] = File(None),
    name: Optional[str] = Form(None),
    design: Optional[str] = Form(None),
    context: Context = Depends(organiser), db: Session = Depends(get_db)
) -> Dict[str, Any]:
    """Saves an uploaded card design. Without a back side, a plain one with the QR code is added."""
    front_svg = await _read_svg(front)
    back_svg = await _read_svg(back) if back else None
    try:
        columns = card_templates.build_config(front_svg, back_svg)
    except ValueError as err:
        raise HTTPException(status_code=422, detail=str(err)) from err

    default_name = os.path.splitext(front.filename or "ID card design")[0]
    template = IdCardTemplate(
        club_id=context.club_id, name=(name or "").strip()[:255] or default_name[:255],
        design=read_design(design), **columns,
    )
    db.add(template)
    db.commit()
    db.refresh(template)
    return template_response(template)


@router.get("/templates/{template_id}")
def get_id_card_template(template_id: uuid.UUID, context: Context = Depends(organiser), db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Retrieves specific ID card template settings and field schema."""
    template = get_template_or_404(template_id, db, context)
    return {**template_response(template), "design": template.design}


@router.put("/templates/{template_id}")
async def update_id_card_template(
    template_id: uuid.UUID,
    front: UploadFile = File(...),
    back: UploadFile = File(...),
    name: str = Form(...),
    design: str = Form(...),
    context: Context = Depends(organiser),
    db: Session = Depends(get_db)
) -> Dict[str, Any]:
    """Saves changes made in the design editor."""
    template = db.query(IdCardTemplate).filter_by(id=template_id, club_id=context.club_id).first()
    if not template or template.design is None:
        raise HTTPException(status_code=404, detail="Template not found")
    if db.query(IdCardBatch).filter(IdCardBatch.template_id == template_id, IdCardBatch.status == "generating").first():
        raise HTTPException(status_code=409, detail="Cards with this design are being created right now. Save again in a minute.")
    if db.query(IdCardBatch).filter(IdCardBatch.template_id == template_id, IdCardBatch.completed_rows > 0).first():
        # Changing it would make restored cards differ from the ones already handed out
        raise HTTPException(status_code=409, detail="Cards were already issued with this design. Save it as a new design instead.")
    try:
        columns = card_templates.build_config(await _read_svg(front), await _read_svg(back))
    except ValueError as err:
        raise HTTPException(status_code=422, detail=str(err)) from err
    for column, value in columns.items():
        setattr(template, column, value)
    template.name = name.strip()[:255] or template.name
    template.design = read_design(design)
    db.commit()
    return template_response(template)


@router.delete("/templates/{template_id}", status_code=204)
def delete_id_card_template(
    template_id: uuid.UUID, context: Context = Depends(organiser), db: Session = Depends(get_db)
) -> None:
    """Deletes one of the club's designs that no batch uses."""
    template = db.query(IdCardTemplate).filter_by(id=template_id, club_id=context.club_id).first()
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")
    if db.query(IdCardBatch).filter(IdCardBatch.template_id == template_id).first():
        raise HTTPException(status_code=409, detail="A batch uses this design. Delete the batch first.")
    db.delete(template)
    db.commit()


@router.get("/templates/{template_id}/thumbnail")
def id_card_thumbnail(
    template_id: uuid.UUID, context: Context = Depends(organiser), db: Session = Depends(get_db)
) -> FileResponse:
    """A small picture of the front of a design."""
    template = get_template_or_404(template_id, db, context)
    cfg = template_config(template, "Your event", "sample")
    return send_thumbnail(
        template.id, template.updated_at, lambda: id_card_engine.generate_id_card_front_svg(SAMPLE_PERSON, cfg)
    )


@router.post("/templates/preview")
def preview_id_card_template(req: PreviewRequest, context: Context = Depends(organiser), db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Renders Front and Back SVG strings for live preview using provided sample data and design."""
    sample = req.sample_data or SAMPLE_PERSON
    url = verification_url(get_app_settings(db)["public_app_url"], str(sample.get("participant_id") or "EVENT-0001"))
    if req.template_id:
        template = get_template_or_404(req.template_id, db, context)
        cfg = template_config(template, req.event_name or "Your event", url)
    else:
        cfg = dict(req.template_config or {})
        if cfg.get("template_type") == "custom":
            raise HTTPException(status_code=400, detail="Use template_id to preview an uploaded design")
        cfg["orientation"] = req.orientation or cfg.get("orientation", "portrait")
        cfg.setdefault("verification_url", url)

    sample = dict(sample)
    sample["photo_url"] = None
    if req.batch_id and req.row_index is not None:
        get_batch_or_404(req.batch_id, db, context)
        sample["photo_url"] = photos.photo_data(req.batch_id, req.row_index)

    return {
        "front_svg": id_card_engine.generate_id_card_front_svg(sample, cfg),
        "back_svg": id_card_engine.generate_id_card_back_svg(sample, cfg),
        "orientation": cfg["orientation"],
        "sample_data": sample,
    }


# --- Batches ---

@router.post("/batches", status_code=status.HTTP_201_CREATED)
async def create_id_card_batch(
    template_id: uuid.UUID = Form(...),
    event_name: str = Form(...),
    event_code: Optional[str] = Form(None),
    id_prefix: Optional[str] = Form(None),
    file: UploadFile = File(...),
    context: Context = Depends(organiser), db: Session = Depends(get_db)
) -> Dict[str, Any]:
    """Uploads participant spreadsheet (CSV/XLSX), inspects headers, parses sample rows, and suggests column mapping."""
    template = get_template_or_404(template_id, db, context)
    if not event_name.strip():
        raise HTTPException(status_code=422, detail="Enter an event name.")

    ext = os.path.splitext(file.filename or "participants.csv")[1].lower()
    if ext not in settings.ALLOWED_DATA_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid data file extension '{ext}'. Allowed extensions: {settings.ALLOWED_DATA_EXTENSIONS}"
        )

    contents = await file.read()
    if len(contents) > settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024:
        raise HTTPException(status_code=413, detail=f"File exceeds limit of {settings.MAX_UPLOAD_SIZE_MB}MB")

    try:
        df = read_table(contents, ext)
    except Exception as err:
        logger.error("Failed to parse uploaded participant file: %s", err)
        raise HTTPException(status_code=400, detail=f"Unable to parse spreadsheet: {err}") from err
    if df.empty:
        raise HTTPException(status_code=400, detail="This spreadsheet has no participant rows.")
    if context.club.is_demo and len(df) > demo.MOST_ROWS:
        raise HTTPException(status_code=403, detail=f"The demo is limited to {demo.MOST_ROWS} people per batch.")

    detected_columns = df.columns.tolist()
    suggested_mapping = card_templates.suggest_mapping(
        detected_columns, [field["key"] for field in template.field_schema]
    )

    batch_id = uuid.uuid4()
    with open(os.path.join(id_card_dir("data"), f"{batch_id}{ext}"), "wb") as f:
        f.write(contents)

    code = (event_code or "").strip().upper() or slugify(event_name).upper()[:20].strip("-")
    batch = IdCardBatch(
        id=batch_id,
        club_id=context.club_id,
        template_id=template_id,
        event_name=event_name.strip()[:255],
        event_code=code[:50],
        id_prefix=((id_prefix or "").strip().upper() or code)[:50],
        column_mapping=suggested_mapping,
        excluded_row_indices=[],
        status="draft",
        total_rows=len(df),
        completed_rows=0,
        failed_rows=0,
    )
    db.add(batch)
    db.commit()
    db.refresh(batch)

    return {
        **batch_summary(batch),
        "detected_columns": detected_columns,
        "suggested_mapping": suggested_mapping,
        "sample_records": sample_records(df, 10),
    }


def batch_summary(b: IdCardBatch) -> Dict[str, Any]:
    """Fields shown wherever a batch is listed."""
    return {
        "id": str(b.id),
        "event_name": b.event_name,
        "event_code": b.event_code,
        "id_prefix": b.id_prefix,
        "template_id": str(b.template_id),
        "template_name": b.template.name if b.template else None,
        "status": b.status,
        "total_rows": b.total_rows - len(b.excluded_row_indices or []),
        "completed_rows": b.completed_rows,
        "failed_rows": b.failed_rows,
        "created_at": b.created_at.isoformat() if b.created_at else None,
        "completed_at": b.completed_at.isoformat() if b.completed_at else None,
    }


@router.get("/batches")
def list_id_card_batches(context: Context = Depends(organiser), db: Session = Depends(get_db)) -> List[Dict[str, Any]]:
    """Lists all ID card batches sorted newest first."""
    return [batch_summary(b) for b in db.query(IdCardBatch).filter(IdCardBatch.club_id == context.club_id).order_by(IdCardBatch.created_at.desc()).all()]


@router.get("/batches/{batch_id}")
def get_id_card_batch(
    batch_id: uuid.UUID,
    search: Optional[str] = None,
    status_filter: Optional[CardStatus] = None,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    context: Context = Depends(organiser), db: Session = Depends(get_db)
) -> Dict[str, Any]:
    """Retrieves batch details and paginated participant cards."""
    b = get_batch_or_404(batch_id, db, context)

    query = db.query(ParticipantCard).filter(ParticipantCard.batch_id == batch_id)
    if status_filter:
        query = query.filter(ParticipantCard.status == status_filter)
    if search and search.strip():
        text = search.strip()
        query = query.filter(
            ParticipantCard.name.icontains(text, autoescape=True)
            | ParticipantCard.participant_id.icontains(text, autoescape=True)
            | ParticipantCard.team_name.icontains(text, autoescape=True)
            | ParticipantCard.college.icontains(text, autoescape=True)
        )

    total_cards = query.count()
    cards = query.order_by(ParticipantCard.row_index.asc()).offset(offset).limit(limit).all()

    detected_columns: List[str] = []
    samples: List[Dict[str, Any]] = []
    try:
        df = read_batch_table(batch_id)
        if df is not None:
            detected_columns, samples = df.columns.tolist(), sample_records(df)
    except Exception as err:
        logger.warning("Could not read data file for batch %s: %s", batch_id, err)

    generated = db.query(ParticipantCard).filter(
        ParticipantCard.batch_id == batch_id, ParticipantCard.status == CardStatus.GENERATED
    ).all()
    base_url = get_app_settings(db)["public_app_url"]

    return {
        **batch_summary(b),
        "column_mapping": b.column_mapping,
        "excluded_row_indices": b.excluded_row_indices,
        "detected_columns": detected_columns,
        "sample_records": samples,
        "uses_photos": any(field["key"] == "photo_url" for field in b.template.field_schema),
        "email": batch_email.summary(db, ParticipantCard, batch_id),
        "present": db.query(CheckIn).filter(CheckIn.batch_id == batch_id).count(),
        "email_column": batch_email.suggest_column(detected_columns),
        "missing_files": sum(not has_all_files(c) for c in generated),
        "outdated_links": sum(c.qr_payload != verification_url(base_url, c.participant_id) for c in generated),
        "cards_total": total_cards,
        "cards": [
            {
                "id": str(c.id),
                "participant_id": c.participant_id,
                "row_index": c.row_index,
                "name": c.name,
                "role": c.role,
                "team_name": c.team_name,
                "college": c.college,
                "phone": c.phone,
                "has_photo": os.path.exists(photos.photo_path(batch_id, c.row_index)),
                "email": c.email,
                "email_status": c.email_status,
                "email_error": c.email_error,
                "status": c.status.value,
                "error_message": c.error_message,
                "pdf_path": c.pdf_path,
                "front_png_path": c.front_png_path,
                "back_png_path": c.back_png_path,
                "issued_at": c.issued_at.isoformat() if c.issued_at else None,
            }
            for c in cards
        ]
    }


@router.post("/batches/{batch_id}/validate")
def validate_id_batch_records(batch_id: uuid.UUID, context: Context = Depends(organiser), db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Validates all participant records in batch data against required fields and duplicate IDs."""
    batch = get_batch_or_404(batch_id, db, context)
    df = read_batch_table(batch_id)
    if df is None:
        raise HTTPException(status_code=404, detail="The spreadsheet for this batch is missing. Create the batch again.")

    existing_ids_set: set = set()
    row_errors: List[Dict[str, Any]] = []
    for idx, row in df.iterrows():
        raw_dict = row.to_dict()
        is_valid, _, errors = id_card_engine.validate_participant_row(
            row_idx=idx,
            raw_record=raw_dict,
            column_mapping=batch.column_mapping,
            existing_ids_set=existing_ids_set
        )
        if not is_valid:
            row_errors.append({
                "row_index": idx,
                "row_number": idx + 2,
                "errors": errors,
                "raw_data": {str(k): ("" if pd.isna(v) else str(v)) for k, v in raw_dict.items()}
            })

    return {
        "batch_id": str(batch.id),
        "total_rows": len(df),
        "valid_rows_count": len(df) - len(row_errors),
        "invalid_rows_count": len(row_errors),
        "invalid_row_indices": [e["row_index"] for e in row_errors],
        "row_errors": row_errors,
    }


@router.patch("/batches/{batch_id}/mapping")
def update_id_batch_mapping(
    batch_id: uuid.UUID,
    req: MappingUpdateRequest,
    context: Context = Depends(organiser), db: Session = Depends(get_db)
) -> Dict[str, Any]:
    """Updates spreadsheet column mapping, excluded row indices, and ID format prefix."""
    batch = get_batch_or_404(batch_id, db, context)
    if batch.status == "generating" or batch.completed_rows:
        raise HTTPException(status_code=409, detail="Cards were already issued from this batch, so its setup is locked.")

    batch.column_mapping = req.column_mapping
    if req.excluded_row_indices is not None:
        batch.excluded_row_indices = req.excluded_row_indices
    if req.id_prefix:
        batch.id_prefix = req.id_prefix.strip().upper()
    if req.event_code:
        batch.event_code = req.event_code.strip().upper()

    db.commit()
    db.refresh(batch)
    return {
        "id": str(batch.id),
        "column_mapping": batch.column_mapping,
        "excluded_row_indices": batch.excluded_row_indices,
        "id_prefix": batch.id_prefix,
        "event_code": batch.event_code,
        "status": batch.status,
    }


@router.post("/batches/{batch_id}/generate")
def start_id_card_generation(
    batch_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    context: Context = Depends(organiser), db: Session = Depends(get_db)
) -> Dict[str, Any]:
    """Enqueues background task to generate participant cards, QR codes, and print-ready PDFs."""
    batch = get_batch_or_404(batch_id, db, context)
    if not batch.column_mapping:
        raise HTTPException(status_code=400, detail="Column mapping must be saved before generating cards")
    if batch.status == "generating":
        raise HTTPException(status_code=409, detail="This batch is already being generated.")

    batch.status = "generating"
    batch.completed_rows = 0
    batch.failed_rows = 0
    db.commit()

    background_tasks.add_task(process_id_batch_generation, batch.id)
    return {
        "batch_id": str(batch.id),
        "status": batch.status,
        "message": "ID card generation started in background",
    }


@router.get("/batches/{batch_id}/progress")
def get_id_batch_progress(batch_id: uuid.UUID, context: Context = Depends(organiser), db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Live progress polling endpoint for ID card batch generation."""
    batch = get_batch_or_404(batch_id, db, context)
    total = batch.total_rows - len(batch.excluded_row_indices or [])
    processed = batch.completed_rows + batch.failed_rows
    return {
        "id": str(batch.id),
        "status": batch.status,
        "total_rows": batch.total_rows,
        "effective_total": total,
        "completed_rows": batch.completed_rows,
        "failed_rows": batch.failed_rows,
        "percent_complete": min(100.0, round(processed / total * 100, 1)) if total > 0 else 0.0,
        "is_finished": batch.status in ["completed", "failed"],
    }


# --- Export & Download Endpoints ---

def get_card_or_404(card_id: uuid.UUID, db: Session, context: Context) -> ParticipantCard:
    """Loads one of the club's cards or answers 404."""
    card = db.query(ParticipantCard).join(IdCardBatch).filter(
        ParticipantCard.id == card_id, IdCardBatch.club_id == context.club_id
    ).first()
    if not card:
        raise HTTPException(status_code=404, detail="Card not found")
    return card


@router.get("/cards/{card_id}/preview")
def preview_card(card_id: uuid.UUID, context: Context = Depends(organiser), db: Session = Depends(get_db)) -> Dict[str, str]:
    """Draws one issued card from its saved details and its own design."""
    card = get_card_or_404(card_id, db, context)
    url = verification_url(get_app_settings(db)["public_app_url"], card.participant_id)
    cfg = template_config(card.batch.template, card.batch.event_name, url)
    data = {
        **card.field_values, "participant_id": card.participant_id,
        "photo_url": photos.photo_data(card.batch_id, card.row_index),
    }
    return {
        "front_svg": id_card_engine.generate_id_card_front_svg(data, cfg),
        "back_svg": id_card_engine.generate_id_card_back_svg(data, cfg),
    }


@router.get("/cards/{card_id}/download")
def download_individual_card_pdf(card_id: uuid.UUID, context: Context = Depends(organiser), db: Session = Depends(get_db)) -> FileResponse:
    """Downloads individual 2-page print-ready card PDF."""
    card = get_card_or_404(card_id, db, context)
    path = stored_path(card.pdf_path)
    if not path:
        raise HTTPException(status_code=409, detail="This card's file is missing. Generate the batch again to restore it.")
    return FileResponse(path, media_type="application/pdf", filename=f"{safe_filename(card.participant_id)}.pdf")


def cards_ready_for_export(batch_id: uuid.UUID, db: Session) -> List[ParticipantCard]:
    """Generated cards of a batch, refusing to export if any file is gone.

    Skipping missing cards silently would leave people without a card on event day.
    """
    cards = db.query(ParticipantCard).filter(
        ParticipantCard.batch_id == batch_id, ParticipantCard.status == CardStatus.GENERATED
    ).order_by(ParticipantCard.row_index.asc()).all()
    if not cards:
        raise HTTPException(status_code=400, detail="No cards have been generated in this batch yet.")

    missing = sum(not has_all_files(c) for c in cards)
    if missing:
        raise HTTPException(
            status_code=409,
            detail=f"Files are missing for {missing} of {len(cards)} cards. Generate the batch again to restore them."
        )
    return cards


@router.get("/batches/{batch_id}/download-pdf")
def download_bulk_merged_pdf(batch_id: uuid.UUID, context: Context = Depends(organiser), db: Session = Depends(get_db)) -> FileResponse:
    """Merges all generated card PDFs into a single multi-page PDF."""
    batch = get_batch_or_404(batch_id, db, context)
    paths = [stored_path(c.pdf_path) for c in cards_ready_for_export(batch_id, db)]

    def build(target: str) -> None:
        import fitz
        with fitz.open() as merged:
            for path in paths:
                with fitz.open(path) as card_pdf:
                    merged.insert_pdf(card_pdf)
            # garbage=4 stores artwork shared by every card once instead of once per card
            merged.save(target, garbage=4, deflate=True)

    return send_temporary_file(build, f"{slugify(batch.event_name)}-id-cards.pdf", "application/pdf")


@router.get("/batches/{batch_id}/download-sheet")
def download_a4_print_sheets(batch_id: uuid.UUID, context: Context = Depends(organiser), db: Session = Depends(get_db)) -> FileResponse:
    """Downloads multi-card A4 sheets (4 card fronts per sheet) ready for physical card printing."""
    batch = get_batch_or_404(batch_id, db, context)
    paths = [stored_path(c.pdf_path) for c in cards_ready_for_export(batch_id, db)]
    return send_temporary_file(
        lambda target: id_card_engine.render_a4_sheet_pdf(paths, target),
        f"{slugify(batch.event_name)}-a4-sheets.pdf",
        "application/pdf",
    )


@router.get("/batches/{batch_id}/download-zip")
def download_id_cards_zip(batch_id: uuid.UUID, context: Context = Depends(organiser), db: Session = Depends(get_db)) -> FileResponse:
    """Creates and returns a ZIP archive containing all individual card PDFs and PNGs."""
    batch = get_batch_or_404(batch_id, db, context)
    cards = cards_ready_for_export(batch_id, db)

    def build(target: str) -> None:
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zf:
            for c in cards:
                for folder, relative in (("pdf", c.pdf_path), ("png", c.front_png_path), ("png", c.back_png_path)):
                    path = stored_path(relative)
                    zf.write(path, arcname=f"{folder}/{os.path.basename(path)}")

    return send_temporary_file(build, f"{slugify(batch.event_name)}-id-cards.zip", "application/zip")


# --- Photos ---

def photo_overview(batch: IdCardBatch) -> Dict[str, Any]:
    """Who has a photo and who still needs one."""
    df = read_batch_table(batch.id)
    if df is None:
        raise HTTPException(status_code=404, detail="The spreadsheet for this batch is missing. Create the batch again.")
    everyone = photos.people(df, batch.column_mapping, batch.excluded_row_indices or [])
    missing = [p for p in everyone if not os.path.exists(photos.photo_path(batch.id, p["row_index"]))]
    return {
        "total": len(everyone),
        "with_photo": len(everyone) - len(missing),
        "missing": [{key: p[key] for key in ("row_index", "name", "id")} for p in missing],
    }


@router.get("/batches/{batch_id}/photos")
def read_photos(
    batch_id: uuid.UUID, context: Context = Depends(organiser), db: Session = Depends(get_db)
) -> Dict[str, Any]:
    """Photo progress for a batch."""
    return photo_overview(get_batch_or_404(batch_id, db, context))


@router.post("/batches/{batch_id}/photos")
def upload_photos(
    batch_id: uuid.UUID,
    files: List[UploadFile] = File(...),
    row_index: Optional[int] = Form(None),
    context: Context = Depends(organiser),
    db: Session = Depends(get_db)
) -> Dict[str, Any]:
    """Saves photos, matching each file name to a person unless one row is given."""
    batch = get_batch_or_404(batch_id, db, context)
    if batch.completed_rows or batch.status == "generating":
        raise HTTPException(status_code=409, detail="Cards were already created. Change photos from the person's own card.")
    df = read_batch_table(batch_id)
    everyone = photos.people(df, batch.column_mapping, batch.excluded_row_indices or []) if df is not None else []
    problems = []
    for upload in files[:100]:
        name = upload.filename or "photo"
        rows = [row_index] if row_index is not None else photos.match(name, everyone)
        if len(rows) > 1:
            problems.append({"file": name, "reason": f"matches {len(rows)} people. Name the file with a personal ID."})
        elif not rows or not any(p["row_index"] == rows[0] for p in everyone):
            problems.append({"file": name, "reason": "doesn't match any ID or name in the spreadsheet."})
        else:
            try:
                photos.save_photo(batch_id, rows[0], upload.file.read(photos.MOST_BYTES + 1))
            except ValueError as error:
                problems.append({"file": name, "reason": f"{error}."})
    return {**photo_overview(batch), "problems": problems}


@router.post("/cards/{card_id}/photo")
def replace_card_photo(
    card_id: uuid.UUID, file: UploadFile = File(...), context: Context = Depends(organiser), db: Session = Depends(get_db)
) -> Dict[str, str]:
    """Changes the photo on a card that was already created, and draws the card again."""
    card = get_card_or_404(card_id, db, context)
    batch = card.batch
    if batch.status == "generating":
        raise HTTPException(status_code=409, detail="This batch is still being created. Try again when it has finished.")
    try:
        photos.save_photo(batch.id, card.row_index, file.file.read(photos.MOST_BYTES + 1))
    except ValueError as error:
        raise HTTPException(status_code=422, detail=f"This file {error}.") from error
    blank = id_card_engine.blank_card(template_config(batch.template, batch.event_name, ""))
    data = {**card.field_values, "participant_id": card.participant_id}
    drawing = _render_single_card_worker(
        card_task(batch, batch.template, card.row_index, card.participant_id, data, get_app_settings(db), blank)
    )
    if not drawing["success"]:
        raise HTTPException(status_code=500, detail="The photo was saved, but the card couldn't be drawn again.")
    store_drawing(card, drawing)
    db.commit()
    return {"message": "Photo changed"}


# --- Email and deletion ---

def _name_of(card: ParticipantCard) -> str:
    return card.name


@router.post("/batches/{batch_id}/email/test")
def send_test_email(
    batch_id: uuid.UUID, form: batch_email.EmailRequest, context: Context = Depends(organiser), db: Session = Depends(get_db)
) -> Dict[str, str]:
    """Sends the first person's email to the organiser."""
    batch = get_batch_or_404(batch_id, db, context)
    return batch_email.send_test(db, context, ParticipantCard, batch, read_batch_table(batch_id), form, _name_of)


@router.post("/batches/{batch_id}/email", status_code=202)
def email_cards(
    batch_id: uuid.UUID, form: batch_email.EmailRequest, tasks: BackgroundTasks,
    context: Context = Depends(organiser), db: Session = Depends(get_db)
) -> Dict[str, int]:
    """Emails everyone their own card in the background."""
    batch = get_batch_or_404(batch_id, db, context)
    return batch_email.start(db, context, ParticipantCard, batch, read_batch_table(batch_id), form, tasks, _name_of)


@router.delete("/batches/{batch_id}", status_code=204)
def delete_id_card_batch(
    batch_id: uuid.UUID, context: Context = Depends(organiser), db: Session = Depends(get_db)
) -> None:
    """Deletes a batch with its people, files, photos and attendance."""
    batch = get_batch_or_404(batch_id, db, context)
    if batch.status == "generating":
        raise HTTPException(status_code=409, detail="This batch is still being created. Delete it when it has finished.")
    clubs.delete_batch(db, batch)


# --- Verification Endpoint ---

def issuer(club_id: Optional[uuid.UUID], db: Session) -> Optional[Dict[str, Any]]:
    """The club shown on the public verification page."""
    club = db.get(Club, club_id) if club_id else None
    return {"name": club.name, "logo": club.logo} if club else None


@router.get("/verify/{participant_id:path}")
def verify_participant_id_card(participant_id: str, request: Request, db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Server-side participant credential verification with valid, revoked, and not-found states."""
    limit(request, "verify", 120, 60)
    clean_id = participant_id.strip()
    card = db.query(ParticipantCard).filter(func.upper(ParticipantCard.participant_id) == clean_id.upper()).first()

    if not card:
        return {
            "status": "not_found",
            "valid": False,
            "message": f"Participant ID '{clean_id}' was not found in the issuance registry.",
            "participant_id": clean_id,
        }

    if card.is_revoked:
        return {
            "status": "revoked",
            "valid": False,
            "message": "This credential has been officially revoked.",
            "participant_id": card.participant_id,
            "event_name": card.batch.event_name if card.batch else "Hackathon Event",
            "revoked_at": card.issued_at.isoformat() if card.issued_at else None,
        }

    if card.status != CardStatus.GENERATED:
        return {
            "status": "pending",
            "valid": False,
            "message": "This ID card has not completed generation.",
            "participant_id": card.participant_id,
        }

    # Valid credential response without leaking private details like contact phone
    return {
        "status": "valid",
        "valid": True,
        "participant_id": card.participant_id,
        "name": card.name,
        "role": card.role or "Participant",
        "team_name": card.team_name,
        "college": card.college,
        "event_name": card.batch.event_name if card.batch else "Hackathon Event",
        "issued_at": card.issued_at.isoformat() if card.issued_at else None,
        "issued_by": issuer(card.batch.club_id, db),
    }
