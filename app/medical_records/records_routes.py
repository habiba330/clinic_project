from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth.security import get_current_user, require_role
from database import get_db_connection
from app.medical_records.visits import add_visit, get_patient_visits
from app.medical_records.prescriptions import (
    create_prescription,
    add_prescription_item,
    get_prescription,
)


router = APIRouter(prefix="/medical-records", tags=["Medical Records"])


class VisitCreate(BaseModel):
    appointment_id: int
    diagnosis: str = Field(min_length=1)
    notes: str | None = None
    visit_date: str  # format: YYYY-MM-DD


class PrescriptionCreate(BaseModel):
    visit_id: int


class PrescriptionItemCreate(BaseModel):
    medication: str = Field(min_length=1)
    dosage: str = Field(min_length=1)
    instructions: str | None = None
    duration: str | None = None


def fetch_one(sql, params):
    connection = get_db_connection()

    try:
        cursor = connection.cursor()
        cursor.execute(sql, params)
        return cursor.fetchone()

    finally:
        connection.close()


def get_profile_id(user_id, table, id_column):
    row = fetch_one(
        f"SELECT {id_column} FROM {table} WHERE user_id = ?",
        (user_id,)
    )

    if row is None:
        return None

    return row[0]


def raise_http_error(error):
    message = str(error)

    if "not found" in message.lower():
        raise HTTPException(status_code=404, detail=message)

    if "already has" in message:
        raise HTTPException(status_code=409, detail=message)

    raise HTTPException(status_code=400, detail=message)


def check_doctor_owns_appointment(appointment_id, current_user):
    # The doctor can only write records for his own appointments
    appointment = fetch_one(
        "SELECT doctor_id FROM Appointments WHERE appointment_id = ?",
        (appointment_id,)
    )

    if appointment is None:
        raise HTTPException(status_code=404, detail="Appointment not found!")

    doctor_id = get_profile_id(current_user["user_id"], "Doctors", "doctor_id")

    if appointment["doctor_id"] != doctor_id:
        raise HTTPException(
            status_code=403,
            detail="This appointment belongs to another doctor"
        )


def check_doctor_owns_visit(visit_id, current_user):
    visit = fetch_one(
        """
        SELECT Appointments.appointment_id
        FROM Visits
        JOIN Appointments
        ON Visits.appointment_id = Appointments.appointment_id
        WHERE Visits.visit_id = ?
        """,
        (visit_id,)
    )

    if visit is None:
        raise HTTPException(status_code=404, detail="Visit not found!")

    check_doctor_owns_appointment(visit["appointment_id"], current_user)


def get_prescription_owner(prescription_id):
    return fetch_one(
        """
        SELECT Appointments.patient_id, Appointments.doctor_id
        FROM Prescriptions
        JOIN Visits ON Prescriptions.visit_id = Visits.visit_id
        JOIN Appointments ON Visits.appointment_id = Appointments.appointment_id
        WHERE Prescriptions.prescription_id = ?
        """,
        (prescription_id,)
    )


@router.post("/visits")
def create_visit(
    data: VisitCreate,
    current_user: dict = Depends(require_role("Doctor"))
):
    check_doctor_owns_appointment(data.appointment_id, current_user)

    try:
        visit_id = add_visit(
            data.appointment_id,
            data.diagnosis,
            data.notes,
            data.visit_date
        )
    except ValueError as error:
        raise_http_error(error)

    return {"message": "Visit added successfully", "visit_id": visit_id}


@router.get("/patients/{patient_id}/visits")
def patient_visit_history(
    patient_id: int,
    current_user: dict = Depends(get_current_user)
):
    role = current_user["role"]

    if role == "Patient":
        own_id = get_profile_id(current_user["user_id"], "Patients", "patient_id")
        if own_id != patient_id:
            raise HTTPException(
                status_code=403,
                detail="You can only see your own medical records"
            )

    elif role == "Doctor":
        doctor_id = get_profile_id(current_user["user_id"], "Doctors", "doctor_id")
        treated = fetch_one(
            "SELECT 1 FROM Appointments WHERE doctor_id = ? AND patient_id = ?",
            (doctor_id, patient_id)
        )
        if treated is None:
            raise HTTPException(
                status_code=403,
                detail="This patient has no appointments with you"
            )

    return {"visits": get_patient_visits(patient_id)}


@router.post("/prescriptions")
def new_prescription(
    data: PrescriptionCreate,
    current_user: dict = Depends(require_role("Doctor"))
):
    check_doctor_owns_visit(data.visit_id, current_user)

    try:
        prescription_id = create_prescription(data.visit_id)
    except ValueError as error:
        raise_http_error(error)

    return {
        "message": "Prescription created successfully",
        "prescription_id": prescription_id
    }


@router.post("/prescriptions/{prescription_id}/items")
def new_prescription_item(
    prescription_id: int,
    data: PrescriptionItemCreate,
    current_user: dict = Depends(require_role("Doctor"))
):
    owner = get_prescription_owner(prescription_id)

    if owner is None:
        raise HTTPException(status_code=404, detail="Prescription not found!")

    doctor_id = get_profile_id(current_user["user_id"], "Doctors", "doctor_id")

    if owner["doctor_id"] != doctor_id:
        raise HTTPException(
            status_code=403,
            detail="This prescription belongs to another doctor"
        )

    try:
        item_id = add_prescription_item(
            prescription_id,
            data.medication,
            data.dosage,
            data.instructions,
            data.duration
        )
    except ValueError as error:
        raise_http_error(error)

    return {"message": "Medicine added successfully", "item_id": item_id}


@router.get("/prescriptions/{prescription_id}")
def read_prescription(
    prescription_id: int,
    current_user: dict = Depends(get_current_user)
):
    owner = get_prescription_owner(prescription_id)

    if owner is None:
        raise HTTPException(status_code=404, detail="Prescription not found!")

    role = current_user["role"]
    allowed = role == "Admin"

    if role == "Patient":
        allowed = owner["patient_id"] == get_profile_id(
            current_user["user_id"], "Patients", "patient_id"
        )

    if role == "Doctor":
        allowed = owner["doctor_id"] == get_profile_id(
            current_user["user_id"], "Doctors", "doctor_id"
        )

    if not allowed:
        raise HTTPException(
            status_code=403,
            detail="You don't have permission to see this prescription"
        )

    try:
        prescription, items = get_prescription(prescription_id)
    except ValueError as error:
        raise_http_error(error)

    return {"prescription": prescription, "items": items}
