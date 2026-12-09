from fastapi import APIRouter, Depends

from auth.security import get_current_user
from database import get_db_connection


router = APIRouter(prefix="/doctors", tags=["Doctors"])


@router.get("")
def search_doctors(
    specialty_id: int | None = None,
    specialty: str | None = None,
    current_user: dict = Depends(get_current_user)
):
    # Search doctors by specialty (id or name). With no filter: list all doctors.
    sql = """
        SELECT Doctors.doctor_id,
               Doctors.name,
               Doctors.phone,
               Specialties.specialty_id,
               Specialties.specialty_name
        FROM Doctors
        JOIN Specialties
        ON Doctors.specialty_id = Specialties.specialty_id
        WHERE 1 = 1
    """
    params = []

    if specialty_id is not None:
        sql += " AND Specialties.specialty_id = ?"
        params.append(specialty_id)

    if specialty:
        sql += " AND LOWER(Specialties.specialty_name) LIKE ?"
        params.append("%" + specialty.strip().lower() + "%")

    sql += " ORDER BY Doctors.name"

    connection = get_db_connection()

    try:
        cursor = connection.cursor()
        cursor.execute(sql, params)
        doctors = cursor.fetchall()

        return {"doctors": [dict(doctor) for doctor in doctors]}

    finally:
        connection.close()
