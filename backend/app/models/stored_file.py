from sqlalchemy import Column, Integer, String, ForeignKey, UniqueConstraint
from app.database import Base


class StoredFile(Base):
    """Authoritative ownership for uploaded files, independent of log text."""
    __tablename__ = "stored_files"
    __table_args__ = (UniqueConstraint("category", "filename"),)

    id = Column(Integer, primary_key=True)
    category = Column(String, nullable=False)
    filename = Column(String, nullable=False)
    owner_user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    elder_id = Column(Integer, ForeignKey("users.id"), nullable=True)
