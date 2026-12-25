"""Makes a password reset link when email isn't set up.

Run on the server: python -m app.reset_password someone@example.com
"""

import sys

from app import db as database
from app.models import User
from app.routers.auth import create_reset_link

if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    database.init_db()
    with database.SessionLocal() as session:
        person = session.query(User).filter(User.email == sys.argv[1].strip().lower()).first()
        if not person:
            sys.exit("No account has that email.")
        print("Works once, for one hour:\n" + create_reset_link(session, person))
