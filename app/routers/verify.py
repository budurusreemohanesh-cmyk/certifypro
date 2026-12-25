"""Certificate verification public lookup API router."""

import logging
from typing import Any, Dict
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.certificate import Certificate
from app.routers.id_cards import issuer
from app.services.security import limit

logger = logging.getLogger("certifypro.routers.verify")

router = APIRouter()


@router.get("/{certificate_id:path}")
def verify_certificate(
    certificate_id: str,
    request: Request,
    db: Session = Depends(get_db)
) -> Dict[str, Any]:
    """Public verification lookup endpoint returning resolved certificate field values and issuance timestamp.

    Args:
        certificate_id: Unique public certificate identifier string.
        db: Injected database session.

    Returns:
        Dict containing certificate_id, resolved field_values, status, event and issue date.
    """
    limit(request, "verify", 120, 60)
    certificate = db.query(Certificate).filter(
        Certificate.certificate_id == certificate_id
    ).first()

    if not certificate:
        logger.warning("Verification lookup failed for nonexistent certificate_id: %s", certificate_id)
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Certificate with ID '{certificate_id}' not found"
        )

    logger.info("Verification lookup succeeded for certificate_id: %s", certificate_id)
    return {
        "certificate_id": certificate.certificate_id,
        "status": certificate.status.value,
        "issued_at": certificate.issued_at.isoformat(),
        "event_name": certificate.batch.event_name,
        "field_values": certificate.field_values,
        "issued_by": issuer(certificate.batch.club_id, db)
    }
