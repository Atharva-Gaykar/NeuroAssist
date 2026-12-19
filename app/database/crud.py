from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete
from datetime import datetime
from app.database.models import Patient
import uuid

async def get_patient_by_email(
    db: AsyncSession,
    email: str,
):
    result = await db.execute(
        select(Patient).filter_by(email=email)
    )

    return result.scalars().first()



async def create_patient(db: AsyncSession, patient_data: dict):
    new_patient = Patient(
        username=patient_data["username"],
        email=patient_data["email"],
        password_hash=patient_data["password"],
        city=patient_data.get("city"),
        patient_uuid=uuid.uuid4(),
        state=patient_data.get("state"),
        country=patient_data.get("country"),
    )
    db.add(new_patient)
    await db.commit()
    await db.refresh(new_patient)
    return new_patient

# This will return None when any one of the conditions is not met, i.e., if the patient doesn't exist or if the tumor_type is already set. This prevents overwriting existing tumor_type data.
async def update_patient_data(db: AsyncSession, patient_uuid: uuid.UUID, tumor_type: str, file_key: str,):

    result = await db.execute(
        select(Patient).where(Patient.patient_uuid == patient_uuid, Patient.tumor_type.is_(None))
    )

    # This will return None when any one of the conditions is not met, i.e., if the patient doesn't exist or if the tumor_type is already set. This prevents overwriting existing tumor_type data.
    patient = result.scalars().first()

    if patient is None:
        return None  # not found, or already processed

    patient.tumor_type = tumor_type
    patient.mri_file_key = file_key
    patient.user_chat_thread = uuid.uuid4()

    await db.commit()
    await db.refresh(patient)

    
    return patient

# db.execute(select(...)) doesn't return a Patient. It returns a Result object, a wrapper around the rows the query matched. Each row is a tuple-like object, even when you select only one thing. scalar_one_or_none() unwraps it into the single value you want.

# - commit() → Save changes to the database.
# - refresh() → Get the latest saved data from the database into your Python object.