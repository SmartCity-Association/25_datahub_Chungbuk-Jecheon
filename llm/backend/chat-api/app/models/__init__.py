from common.privacy import redact_pii
from sqlalchemy import event, func, select
from sqlalchemy.orm import DeclarativeBase, column_property


class Base(DeclarativeBase):
    pass


from app.models.conversation import ChatSession  # noqa: E402
from app.models.feedback import Feedback  # noqa: E402
from app.models.message import ChatMessage  # noqa: E402


@event.listens_for(Base, "before_insert", propagate=True)
@event.listens_for(Base, "before_update", propagate=True)
def _redact_chat_storage(mapper, connection, target) -> None:
    """Last boundary for every ORM write, including error/feedback routes."""
    fields = {
        "chat_messages": (
            "content", "sources", "follow_up_questions", "response_metadata", "rich_response", "files",
        ),
        "chat_sessions": ("title",),
        "feedbacks": ("comment",),
    }.get(target.__tablename__, ())
    for field in fields:
        setattr(target, field, redact_pii(getattr(target, field, None)))

# Attach a server-side computed count so that ConversationResponse.message_count
# is populated automatically via `from_attributes=True`.
ChatSession.message_count = column_property(
    select(func.count(ChatMessage.id))
    .where(ChatMessage.session_id == ChatSession.id)
    .correlate_except(ChatMessage)
    .scalar_subquery(),
)

__all__ = ["Base", "ChatSession", "ChatMessage", "Feedback"]
