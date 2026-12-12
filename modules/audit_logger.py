from datetime import datetime
from models import AuditLog

def log_action(db, user_id=None, action: str = "", entity_type: str = None, entity_id: int = None, details: str = None):
    entry = AuditLog(
        user_id=user_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        details=details,
        timestamp=datetime.utcnow(),
    )
    db.add(entry)
    # caller owns commit (we're usually inside get_db context)
    return entry
