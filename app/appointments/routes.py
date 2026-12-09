from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from auth.security import get_current_user, require_role
from database import get_db_connection
from app.appointments.appointment import (
    add_appointment,
    view_appointments,
    update_appointment,
    cancel_appointment,
    get_available_slots,
    view_doctor_schedule,
    add_doctor_schedule,
    delete_doctor_schedule,
)


router = APIRouter(prefix="/appointments", tags=["Appointments"])


class AppointmentCreate(BaseModel):
    doctor_id: int
    appointment_datetime: str  # format: YYYY-MM-DD HH:MM
    reason: str | None = None


class AppointmentUpdate(BaseModel):
    new_datetime: str  # format: YYYY-MM-DD HH:MM


def get_profile_id(user_id, table, id_column):
    # Find the patient_id or doctor_id that belongs to the logged-in user
    connection = get_db_connection()

    try:
        cursor = connection.cursor()
        cursor.execute(
            f"SELECT {id_column} FROM {table} WHERE user_id = ?",
            (user_id,)
        )
        row = cursor.fetchone()

        if row is None:
            return None

        return row[0]

    finally:
        connection.close()


def raise_http_error(error):
    # Turn an error message from appointment.py into an HTTP error
    message = str(error)

    if "not found" in message.lower():
        raise HTTPException(status_code=404, detail=message)

    if "already has an appointment" in message:
        raise HTTPException(status_code=409, detail=message)

    raise HTTPException(status_code=400, detail=message)


def get_allowed_appointment(appointment_id, current_user):
    # Return the appointment only if this user is allowed to touch it
    appointment = None

    for item in view_appointments():
        if item["appointment_id"] == appointment_id:
            appointment = item
            break

    if appointment is None:
        raise HTTPException(status_code=404, detail="Appointment not found!")

    role = current_user["role"]

    if role == "Admin":
        return appointment

    if role == "Patient":
        patient_id = get_profile_id(current_user["user_id"], "Patients", "patient_id")
        if appointment["patient_id"] == patient_id:
            return appointment

    if role == "Doctor":
        doctor_id = get_profile_id(current_user["user_id"], "Doctors", "doctor_id")
        if appointment["doctor_id"] == doctor_id:
            return appointment

    raise HTTPException(
        status_code=403,
        detail="You don't have permission to access this appointment"
    )


@router.post("")
def create_appointment(
    data: AppointmentCreate,
    current_user: dict = Depends(require_role("Patient"))
):
    patient_id = get_profile_id(current_user["user_id"], "Patients", "patient_id")

    if patient_id is None:
        raise HTTPException(status_code=404, detail="Patient profile not found!")

    try:
        appointment_id = add_appointment(
            data.doctor_id,
            patient_id,
            data.appointment_datetime,
            data.reason
        )
    except ValueError as error:
        raise_http_error(error)

    return {
        "message": "Appointment added successfully",
        "appointment_id": appointment_id
    }


@router.get("")
def list_appointments(current_user: dict = Depends(get_current_user)):
    appointments = view_appointments()
    role = current_user["role"]

    if role == "Patient":
        patient_id = get_profile_id(current_user["user_id"], "Patients", "patient_id")
        appointments = [a for a in appointments if a["patient_id"] == patient_id]

    elif role == "Doctor":
        doctor_id = get_profile_id(current_user["user_id"], "Doctors", "doctor_id")
        appointments = [a for a in appointments if a["doctor_id"] == doctor_id]

    return {"appointments": appointments}


@router.put("/{appointment_id}")
def change_appointment(
    appointment_id: int,
    data: AppointmentUpdate,
    current_user: dict = Depends(get_current_user)
):
    get_allowed_appointment(appointment_id, current_user)

    try:
        update_appointment(appointment_id, data.new_datetime)
    except ValueError as error:
        raise_http_error(error)

    return {"message": "Appointment updated successfully"}


@router.post("/{appointment_id}/cancel")
def cancel_my_appointment(
    appointment_id: int,
    current_user: dict = Depends(get_current_user)
):
    get_allowed_appointment(appointment_id, current_user)

    try:
        cancel_appointment(appointment_id)
    except ValueError as error:
        raise_http_error(error)

    return {"message": "Appointment cancelled successfully"}


class ScheduleCreate(BaseModel):
    day_of_week: str  # example: Sunday
    start_time: str   # format: HH:MM
    end_time: str     # format: HH:MM


@router.get("/available")
def available_slots(
    doctor_id: int,
    date: str,
    current_user: dict = Depends(get_current_user)
):
    try:
        slots = get_available_slots(doctor_id, date)
    except ValueError as error:
        raise_http_error(error)

    return {"doctor_id": doctor_id, "date": date, "available_slots": slots}


@router.get("/schedule/{doctor_id}")
def doctor_schedule(
    doctor_id: int,
    current_user: dict = Depends(get_current_user)
):
    try:
        schedules = view_doctor_schedule(doctor_id)
    except ValueError as error:
        raise_http_error(error)

    return {"schedules": schedules}


@router.post("/schedule")
def new_schedule(
    data: ScheduleCreate,
    current_user: dict = Depends(require_role("Doctor"))
):
    doctor_id = get_profile_id(current_user["user_id"], "Doctors", "doctor_id")

    if doctor_id is None:
        raise HTTPException(status_code=404, detail="Doctor profile not found!")

    try:
        schedule_id = add_doctor_schedule(
            doctor_id,
            data.day_of_week,
            data.start_time,
            data.end_time
        )
    except ValueError as error:
        raise_http_error(error)

    return {"message": "Schedule added successfully", "schedule_id": schedule_id}


@router.delete("/schedule/{schedule_id}")
def remove_schedule(
    schedule_id: int,
    current_user: dict = Depends(require_role("Doctor"))
):
    doctor_id = get_profile_id(current_user["user_id"], "Doctors", "doctor_id")

    connection = get_db_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(
            "SELECT doctor_id FROM Doctor_Schedules WHERE schedule_id = ?",
            (schedule_id,)
        )
        schedule = cursor.fetchone()
    finally:
        connection.close()

    if schedule is None:
        raise HTTPException(status_code=404, detail="Schedule not found!")

    if schedule["doctor_id"] != doctor_id:
        raise HTTPException(
            status_code=403,
            detail="This schedule belongs to another doctor"
        )

    try:
        delete_doctor_schedule(schedule_id)
    except ValueError as error:
        raise_http_error(error)

    return {"message": "Schedule deleted successfully"}
