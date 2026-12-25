"""The public demo: a throwaway club filled with made-up people."""

import os
import uuid
from typing import Tuple

from sqlalchemy.orm import Session

from app.models import Club, IdCardBatch, IdCardTemplate, User
from app.services import clubs
from app.services.security import hash_password, new_token

MOST_AT_ONCE = 50
MOST_ROWS = 25

PEOPLE = """Name,Team Name,Registration ID,Role,College
Asha Rao,Circuit Breakers,{0}-01,Team Lead,City College
Ben Mathew,Circuit Breakers,{0}-02,Participant,City College
Chen Wei,Night Owls,{0}-03,Team Lead,Lakeside Institute
Diya Kapoor,Night Owls,{0}-04,Participant,Lakeside Institute
Elena Rossi,Organisers,{0}-05,Mentor,Hill Valley University
Farid Khan,Organisers,{0}-06,Volunteer,Hill Valley University
"""


def add_sample_event(db: Session, club: Club) -> uuid.UUID:
    """Adds one event with made-up people that is ready to generate."""
    from app.routers.id_cards import STARTER_TEMPLATE_NAME, id_card_dir

    code = uuid.uuid4().hex[:6].upper()
    template = db.query(IdCardTemplate).filter(
        IdCardTemplate.club_id.is_(None), IdCardTemplate.name == STARTER_TEMPLATE_NAME
    ).one()
    batch = IdCardBatch(
        club_id=club.id, template_id=template.id, event_name="Robo Fest", event_code="ROBO", id_prefix=f"DEMO-{code}",
        column_mapping={
            "name": "Name", "team_name": "Team Name", "registration_id": "Registration ID", "role": "Role", "college": "College",
        },
        excluded_row_indices=[], status="generating", total_rows=6,
    )
    db.add(batch)
    db.commit()
    with open(os.path.join(id_card_dir("data"), f"{batch.id}.csv"), "w", encoding="utf-8") as file:
        file.write(PEOPLE.format(f"DEMO-{code}"))
    return batch.id


def create(db: Session, expires_at: int) -> Tuple[User, Club, uuid.UUID]:
    """Makes the demo person, club and one batch that is ready to generate."""
    # Nobody can sign in to this account later: its password is thrown away
    user = User(name="Demo visitor", email=f"demo-{uuid.uuid4().hex}@example.invalid", password_hash=hash_password(new_token()))
    db.add(user)
    db.flush()
    club = clubs.create_club(db, user, "Demo Robotics Club", expires_at)
    return user, club, add_sample_event(db, club)


def generate(batch_id: uuid.UUID) -> None:
    """Draws the demo cards after the visitor has been let in."""
    from app.routers.id_cards import process_id_batch_generation
    process_id_batch_generation(batch_id)
