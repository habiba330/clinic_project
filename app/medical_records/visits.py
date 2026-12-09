import sqlite3
from datetime import datetime

from database import get_db_connection


def add_visit(appointment_id, diagnosis, notes, visit_date):
    try:
        datetime.strptime(visit_date, "%Y-%m-%d")
    except ValueError:
        raise ValueError("Invalid date format! Use YYYY-MM-DD")

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute(
        "SELECT status FROM Appointments WHERE appointment_id = ?",
        (appointment_id,),
    )
    appointment = cursor.fetchone()

    if appointment is None:
        conn.close()
        raise ValueError("Appointment not found!")

    if appointment["status"] == "Cancelled":
        conn.close()
        raise ValueError("Cannot add a visit to a cancelled appointment!")

    try:
        cursor.execute(
            """
            INSERT INTO Visits (appointment_id, diagnosis, notes, visit_date)
            VALUES (?, ?, ?, ?)
        """,
            (appointment_id, diagnosis, notes, visit_date),
        )

        conn.commit()
    except sqlite3.IntegrityError:
        conn.close()
        raise ValueError("This appointment already has a visit!")

    visit_id = cursor.lastrowid
    conn.close()

    return visit_id


def get_patient_visits(patient_id):
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        SELECT Visits.*
        FROM Visits
        JOIN Appointments
        ON Visits.appointment_id = Appointments.appointment_id
        WHERE Appointments.patient_id = ?
    """,
        (patient_id,),
    )

    visits = cursor.fetchall()
    conn.close()

    return [dict(visit) for visit in visits]
