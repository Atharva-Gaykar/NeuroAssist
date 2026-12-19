from sqlalchemy import Column, Integer, String, LargeBinary, DateTime, Text, ForeignKey
from sqlalchemy.orm import declarative_base
from sqlalchemy.orm import relationship
from datetime import datetime
from app.core.config import settings
from app.database.connection import engine
from sqlalchemy.dialects.postgresql import UUID
import uuid


Base=declarative_base()

class Patient(Base):
    __tablename__ = "patients"

    id = Column(Integer, primary_key=True, index=True)

    # non- sequential unique identifier  
    patient_uuid = Column(UUID(as_uuid=True),default=uuid.uuid4,unique=True,index=True,nullable=False)

    username = Column(String(100), index=True, nullable=False)

    email = Column(String(255), unique=True, index=True, nullable=False)

    password_hash = Column(String(60), nullable=False)  # bcrypt/argon2 hash only, never plaintext

    city = Column(String(100), nullable=True)

    state = Column(String(100), nullable=True)

    country = Column(String(100), nullable=True)
    # NULL until the MRI is classified; consider an Enum in production
    tumor_type = Column(String(100), nullable=True)

    # object-store key, set only after classification succeeds
    mri_file_key = Column(String(500), nullable=True)

    # replace all use
    user_chat_thread = Column(UUID(as_uuid=True), default=uuid.uuid4, unique=True, index=True, nullable=False)

    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)




async def create_table():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


import asyncio

# if __name__ == "__main__":
#     asyncio.run(create_table())
#     print("Table created successfully")


