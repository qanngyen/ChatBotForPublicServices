"""Create the two initial local accounts; never reset an existing password."""
import argparse
import secrets
import sys
from pathlib import Path

from sqlalchemy import select, update

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from app import create_app
from extensions import db
from models.conversation import Conversation
from models.user import User
from services.auth_service import create_user


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--claim-legacy', action='store_true', help='Assign previously anonymous conversations to the initial staff account')
    args = parser.parse_args()
    app = create_app()
    credentials = []
    with app.app_context():
        staff_id = None
        for username, name, role in [('nguoidan', 'Người dân', 'citizen'), ('hanhchinh', 'Nhân sự hành chính công', 'staff')]:
            user = db.session.scalar(select(User).where(User.username == username))
            if user:
                if user.role != role:
                    raise RuntimeError('Existing account has an unexpected role; no changes were committed')
            else:
                password = secrets.token_urlsafe(15)
                user = create_user(username, password, name, role)
                credentials.append((username, password, role))
            if role == 'staff':
                staff_id = user.id
        if args.claim_legacy:
            result = db.session.execute(update(Conversation).where(Conversation.user_id.is_(None)).values(user_id=staff_id))
            print('Legacy conversations assigned to staff:', result.rowcount)
        db.session.commit()
    for username, password, role in credentials:
        print(f'NEW ACCOUNT | {role} | {username} | {password}')
    if not credentials:
        print('Both accounts already exist; passwords were not changed.')


if __name__ == '__main__':
    main()
