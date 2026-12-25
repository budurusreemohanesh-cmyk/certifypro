"""Template management API router."""

import os
import uuid
import logging
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse, Response
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.deps import Context, organiser
from app.models.batch import Batch, BatchStatus
from app.models.template import Template
from app.routers.batches import draw
from app.routers.id_cards import read_design
from app.services import svg_engine
from app.services.files import send_thumbnail

logger = logging.getLogger("certifypro.routers.templates")

router = APIRouter()


@router.post("", status_code=status.HTTP_201_CREATED)
async def upload_template(
    file: UploadFile = File(...),
    name: Optional[str] = Form(None),
    design: Optional[str] = Form(None),
    context: Context = Depends(organiser), db: Session = Depends(get_db)
) -> Dict[str, Any]:
    """Uploads an SVG certificate template, extracts field schema, and saves to database.

    Args:
        file: Multipart uploaded SVG file.
        name: Optional custom template display name.
        db: Injected database session.

    Returns:
        Dict containing saved template details and extracted field schema.
    """
    filename = file.filename or "template.svg"
    ext = os.path.splitext(filename)[1].lower()

    if ext not in settings.ALLOWED_TEMPLATE_EXTENSIONS:
        logger.error("Template upload rejected for invalid extension: %s", ext)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid file extension '{ext}'. Allowed extensions: {settings.ALLOWED_TEMPLATE_EXTENSIONS}"
        )

    contents = await file.read()
    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    if len(contents) > max_bytes:
        logger.error("Template upload rejected for exceeding max size: %d bytes", len(contents))
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File size exceeds maximum limit of {settings.MAX_UPLOAD_SIZE_MB}MB"
        )

    try:
        svg_content = contents.decode("utf-8-sig")
    except UnicodeDecodeError as err:
        logger.error("Failed to decode template SVG content as UTF-8: %s", err)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File content is not valid UTF-8 text"
        ) from err

    try:
        svg_engine.check_template_svg(svg_content)
        field_schema = svg_engine.extract_field_schema(svg_content)
    except Exception as err:
        logger.error("Error extracting field schema from SVG template: %s", err)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(err)
        ) from err

    template_name = name.strip() if name and name.strip() else os.path.splitext(filename)[0]
    template = Template(
        club_id=context.club_id,
        design=read_design(design),
        name=template_name,
        svg_content=svg_content,
        field_schema=field_schema
    )

    db.add(template)
    db.commit()
    db.refresh(template)

    os.makedirs(settings.templates_dir, exist_ok=True)
    saved_filename = f"{template.id}.svg"
    filepath = os.path.join(settings.templates_dir, saved_filename)
    try:
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(svg_content)
    except IOError as err:
        logger.error("Failed to save template SVG file to disk: %s", err)
        # Record exists in DB, log error without breaking response

    logger.info("Successfully uploaded and created template ID: %s", template.id)
    return {
        "id": str(template.id),
        "name": template.name,
        "field_schema": template.field_schema,
        "created_at": template.created_at.isoformat(),
        "updated_at": template.updated_at.isoformat()
    }


@router.get("")
def list_templates(context: Context = Depends(organiser), db: Session = Depends(get_db)) -> List[Dict[str, Any]]:
    """Lists certificate templates, newest first, so they can be reused."""
    return [
        {
            "id": str(t.id),
            "name": t.name,
            "field_schema": t.field_schema,
            "created_at": t.created_at.isoformat(),
            "updated_at": t.updated_at.isoformat(),
            "editable": t.design is not None
        }
        for t in db.query(Template).filter(Template.club_id == context.club_id).order_by(Template.created_at.desc()).all()
    ]


@router.get("/{template_id}")
def get_template(
    template_id: uuid.UUID,
    context: Context = Depends(organiser), db: Session = Depends(get_db)
) -> Dict[str, Any]:
    """Retrieves template metadata and field schema by ID.

    Args:
        template_id: Template UUID.
        db: Injected database session.

    Returns:
        Dict containing template details and field schema.
    """
    template = db.query(Template).filter_by(id=template_id, club_id=context.club_id).first()
    if not template:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Template with ID '{template_id}' not found"
        )

    return {
        "id": str(template.id),
        "name": template.name,
        "field_schema": template.field_schema,
        "created_at": template.created_at.isoformat(),
        "updated_at": template.updated_at.isoformat(),
        "design": template.design
    }


@router.put("/{template_id}")
async def update_template(
    template_id: uuid.UUID,
    file: UploadFile = File(...),
    name: str = Form(...),
    design: str = Form(...),
    context: Context = Depends(organiser),
    db: Session = Depends(get_db)
) -> Dict[str, Any]:
    """Saves changes made in the design editor."""
    template = db.query(Template).filter_by(id=template_id, club_id=context.club_id).first()
    if not template or template.design is None:
        raise HTTPException(status_code=404, detail="Template not found")
    used = db.query(Batch).filter(Batch.template_id == template_id)
    if used.filter(Batch.status == BatchStatus.GENERATING).first():
        raise HTTPException(status_code=409, detail="Certificates with this design are being created right now. Save again in a minute.")
    if used.filter(Batch.completed_rows > 0).first():
        # Changing it would make restored certificates differ from the ones already handed out
        raise HTTPException(status_code=409, detail="Certificates were already issued with this design. Save it as a new design instead.")
    contents = await file.read()
    if len(contents) > settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024:
        raise HTTPException(status_code=413, detail=f"File size exceeds maximum limit of {settings.MAX_UPLOAD_SIZE_MB}MB")
    try:
        svg_content = contents.decode("utf-8")
        svg_engine.check_template_svg(svg_content)
        template.field_schema = svg_engine.extract_field_schema(svg_content)
    except ValueError as err:
        raise HTTPException(status_code=422, detail=str(err)) from err
    template.svg_content = svg_content
    template.name = name.strip()[:255] or template.name
    template.design = read_design(design)
    db.commit()
    return {"id": str(template.id), "name": template.name, "field_schema": template.field_schema}


@router.delete("/{template_id}", status_code=204)
def delete_template(
    template_id: uuid.UUID, context: Context = Depends(organiser), db: Session = Depends(get_db)
) -> None:
    """Deletes one of the club's designs that no batch uses."""
    template = db.query(Template).filter_by(id=template_id, club_id=context.club_id).first()
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")
    if db.query(Batch).filter(Batch.template_id == template_id).first():
        raise HTTPException(status_code=409, detail="A batch uses this design. Delete the batch first.")
    db.delete(template)
    db.commit()


@router.get("/{template_id}/thumbnail")
def certificate_thumbnail(
    template_id: uuid.UUID, context: Context = Depends(organiser), db: Session = Depends(get_db)
) -> FileResponse:
    """A small picture of a certificate design."""
    template = db.query(Template).filter_by(id=template_id, club_id=context.club_id).first()
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")
    labels = {field["key"]: field.get("label", field["key"]) for field in template.field_schema}
    return send_thumbnail(template.id, template.updated_at, lambda: draw(template, labels))


@router.post("/{template_id}/preview")
def preview_template_with_values(
    template_id: uuid.UUID,
    values: Dict[str, str] = Body(default_factory=dict),
    context: Context = Depends(organiser), db: Session = Depends(get_db)
) -> Dict[str, str]:
    """Draws the template with the given values, using field labels where a value is not given."""
    template = db.query(Template).filter_by(id=template_id, club_id=context.club_id).first()
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")
    labels = {field["key"]: field.get("label", field["key"]) for field in template.field_schema}
    return {"svg": draw(template, {**labels, **values})}


@router.get("/{template_id}/preview")
def preview_template(
    template_id: uuid.UUID,
    context: Context = Depends(organiser), db: Session = Depends(get_db)
) -> Response:
    """Renders a visual preview of the template SVG using field labels as placeholder values.

    Args:
        template_id: Template UUID.
        db: Injected database session.

    Returns:
        SVG XML response with placeholders rendered using humanized labels.
    """
    template = db.query(Template).filter_by(id=template_id, club_id=context.club_id).first()
    if not template:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Template with ID '{template_id}' not found"
        )

    preview_values = {}
    for field in template.field_schema:
        key = field.get("key")
        label = field.get("label", key)
        if key:
            preview_values[key] = label

    rendered_svg = draw(template, preview_values)
    # The design came from an upload, so never let a browser run anything inside it
    headers = {"Content-Security-Policy": "script-src 'none'; sandbox", "X-Content-Type-Options": "nosniff"}
    return Response(content=rendered_svg, media_type="image/svg+xml", headers=headers)
