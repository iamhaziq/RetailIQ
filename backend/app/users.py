"""Manage accounts:

python -m app.users add <username> <admin|inventory_manager|purchasing_manager>
python -m app.users list
python -m app.users remove <username>
"""

import sys
from datetime import datetime, timezone
from getpass import getpass

from sqlalchemy import select

from .db import Base, SessionLocal, engine
from .models import User
from .services import auth


def add(session, username: str, role: str, password: str) -> None:
    """Create the account, or reset its password and role if it exists."""
    if role not in auth.ROLES:
        raise ValueError(f"Role must be one of: {', '.join(auth.ROLES)}")
    name = username.strip().lower()
    user = session.scalar(select(User).where(User.username == name))
    if user is None:
        user = User(username=name, created_at=datetime.now(timezone.utc))
        session.add(user)
    user.role, user.password_hash = role, auth.hash_password(password)
    session.commit()


def main(args: list[str]) -> None:
    Base.metadata.create_all(engine)
    with SessionLocal() as session:
        if args[:1] == ["add"] and len(args) == 3:
            password = getpass("Password: ")
            if password != getpass("Again: "):
                sys.exit("The passwords differ.")
            try:
                add(session, args[1], args[2], password)
            except ValueError as error:
                sys.exit(str(error))
            print("Saved.")
        elif args == ["list"]:
            for user in session.scalars(select(User).order_by(User.username)):
                print(f"{user.username}\t{user.role}")
        elif args[:1] == ["remove"] and len(args) == 2:
            user = session.scalar(select(User).where(User.username == args[1].strip().lower()))
            if user is None:
                sys.exit("No such account.")
            session.delete(user)
            session.commit()
            print("Removed.")
        else:
            sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
