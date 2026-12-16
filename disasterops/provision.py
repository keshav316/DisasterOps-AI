import argparse
from getpass import getpass

from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .config import Settings
from .models import Account, CitizenEmail, now
from .schemas import EmailUpdate, Operator
from .services.auth import password_hasher


def main():
    parser = argparse.ArgumentParser(
        description="Create a local research operator account"
    )
    parser.add_argument("role", choices=["dispatcher", "responder"])
    parser.add_argument("username")
    parser.add_argument("--email", default=None, help="Optional login email")
    args = parser.parse_args()
    password = getpass("Password (at least 8 characters): ")
    if password != getpass("Confirm password: "):
        parser.error("Passwords do not match")
    try:
        data = Operator(username=args.username, password=password)
        email_data = EmailUpdate(email=args.email) if args.email else None
    except ValueError:
        parser.error("Username, email, or password does not meet the requirements")
    settings = Settings()
    engine = create_engine(
        settings.postgres_url(),
        hide_parameters=True,
        connect_args=settings.connect_args(),
    )
    with Session(engine) as db:
        acc = Account(
            username=data.username,
            role=args.role,
            password_hash=password_hasher.hash(password),
        )
        db.add(acc)
        try:
            db.flush()
            if email_data:
                db.add(
                    CitizenEmail(
                        account_id=acc.id, email=email_data.email, verified_at=now()
                    )
                )
            db.commit()
        except IntegrityError:
            parser.error("Username or email unavailable")
    print(f"Created {args.role} account {data.username}")


if __name__ == "__main__":
    main()
