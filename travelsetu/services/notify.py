from ..extensions import db
from ..models import Notification


def notify(user_id, message, link=None):
    """Adds an in-app notification. The caller commits."""
    if user_id:
        db.session.add(Notification(user_id=user_id, message=message[:300], link=link))
