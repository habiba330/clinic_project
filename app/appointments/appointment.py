import sqlite3
from database import get_db_connection as get_connection
from datetime import datetime, timedelta


def add_appointment(doctor_id, patient_id, appointment_datetime, reason):
    check_doctor_availability(doctor_id, appointment_datetime)
    connection = get_connection()
    cursor = connection.cursor()

    # Check if patient exists
    cursor.execute(
        "SELECT patient_id FROM Patients WHERE patient_id = ?",
        (patient_id,))
    if cursor.fetchone() is None:
        connection.close()
        raise ValueError("Patient not found!")

    try:
        cursor.execute("""
            INSERT INTO Appointments
            (doctor_id, patient_id, appointment_datetime, status, reason)
            VALUES (?, ?, ?, ?, ?)
        """, (doctor_id, patient_id, appointment_datetime, "Pending", reason))
        connection.commit()
    except sqlite3.IntegrityError:
        connection.close()
        raise ValueError("Doctor already has an appointment at this time!")

    appointment_id = cursor.lastrowid
    connection.close()

    return appointment_id


def view_appointments():
    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute("SELECT * FROM Appointments ORDER BY appointment_id")

    appointments = cursor.fetchall()

    connection.close()

    return [dict(row) for row in appointments]


def update_appointment(appointment_id, new_datetime):
    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute(
        "SELECT doctor_id, status FROM Appointments WHERE appointment_id = ?",
        (appointment_id,)
    )

    appointment = cursor.fetchone()

    if appointment is None:
        connection.close()
        raise ValueError("Appointment not found!")
    if appointment[1] == "Cancelled":
        connection.close()
        raise ValueError("Cannot update a cancelled appointment!")
    doctor_id = appointment[0]

    connection.close()

    check_doctor_availability(doctor_id, new_datetime, appointment_id)

    connection = get_connection()
    cursor = connection.cursor()

    try:
        cursor.execute(
            "UPDATE Appointments SET appointment_datetime = ? WHERE appointment_id = ?",
            (new_datetime, appointment_id)
        )
        connection.commit()
    except sqlite3.IntegrityError:
        connection.close()
        raise ValueError("Doctor already has an appointment at this time!")

    connection.close()

    return True


def cancel_appointment(appointment_id):
    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute(
        "SELECT appointment_id, status FROM Appointments WHERE appointment_id = ?",
        (appointment_id,))

    appointment = cursor.fetchone()

    if appointment is None:
        connection.close()
        raise ValueError("Appointment not found!")

    if appointment[1] == "Cancelled":
        connection.close()
        raise ValueError("Appointment is already cancelled!")

    cursor.execute(
        "UPDATE Appointments SET status = ? WHERE appointment_id = ?",
        ("Cancelled", appointment_id))

    connection.commit()
    connection.close()

    return True


def check_doctor_availability(doctor_id, appointment_datetime, exclude_appointment_id=None):
    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute(
        "SELECT doctor_id FROM Doctors WHERE doctor_id = ?",
        (doctor_id,)
    )

    if cursor.fetchone() is None:
        connection.close()
        raise ValueError("Doctor not found!")
    try:
        appointment_date = datetime.strptime(
            appointment_datetime, "%Y-%m-%d %H:%M")
    except ValueError:
        connection.close()
        raise ValueError("Invalid date format! Use YYYY-MM-DD HH:MM")

    day = appointment_date.strftime("%A")
    appointment_time = appointment_date.strftime("%H:%M")

    cursor.execute("""
        SELECT start_time, end_time
        FROM Doctor_Schedules
        WHERE doctor_id = ?
        AND day_of_week = ?
    """, (doctor_id, day))

    schedules = cursor.fetchall()

    if not schedules:
        connection.close()
        raise ValueError("Doctor does not work on this day!")

    available = False

    for start_time, end_time in schedules:
        if start_time <= appointment_time < end_time:
            available = True
            break

    if not available:
        connection.close()
        raise ValueError("Doctor is not available at this time!")

    cursor.execute("""
        SELECT appointment_id
        FROM Appointments
        WHERE doctor_id = ?
        AND appointment_datetime = ?
        AND status != 'Cancelled'
        AND appointment_id != ?
    """, (doctor_id, appointment_datetime, exclude_appointment_id or -1))

    if cursor.fetchone() is not None:
        connection.close()
        raise ValueError("Doctor already has an appointment at this time!")

    connection.close()
    return True


# ---------------------------------------------------------------
# Available slots and doctor schedules
# ---------------------------------------------------------------

SLOT_MINUTES = 30  # length of one appointment slot

WEEK_DAYS = [
    "Sunday", "Monday", "Tuesday", "Wednesday",
    "Thursday", "Friday", "Saturday",
]


def get_available_slots(doctor_id, date):
    try:
        day_date = datetime.strptime(date, "%Y-%m-%d")
    except ValueError:
        raise ValueError("Invalid date format! Use YYYY-MM-DD")

    day = day_date.strftime("%A")

    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute(
        "SELECT doctor_id FROM Doctors WHERE doctor_id = ?",
        (doctor_id,)
    )
    if cursor.fetchone() is None:
        connection.close()
        raise ValueError("Doctor not found!")

    cursor.execute("""
        SELECT start_time, end_time
        FROM Doctor_Schedules
        WHERE doctor_id = ?
        AND day_of_week = ?
        ORDER BY start_time
    """, (doctor_id, day))
    schedules = cursor.fetchall()

    cursor.execute("""
        SELECT appointment_datetime
        FROM Appointments
        WHERE doctor_id = ?
        AND appointment_datetime LIKE ?
        AND status != 'Cancelled'
    """, (doctor_id, date + "%"))
    booked = {row[0] for row in cursor.fetchall()}

    connection.close()

    slots = []

    for start_time, end_time in schedules:
        current = datetime.strptime(date + " " + start_time, "%Y-%m-%d %H:%M")
        end = datetime.strptime(date + " " + end_time, "%Y-%m-%d %H:%M")

        while current < end:
            slot = current.strftime("%Y-%m-%d %H:%M")
            if slot not in booked:
                slots.append(slot)
            current += timedelta(minutes=SLOT_MINUTES)

    return slots


def view_doctor_schedule(doctor_id):
    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute(
        "SELECT doctor_id FROM Doctors WHERE doctor_id = ?",
        (doctor_id,)
    )
    if cursor.fetchone() is None:
        connection.close()
        raise ValueError("Doctor not found!")

    cursor.execute("""
        SELECT schedule_id, doctor_id, day_of_week, start_time, end_time
        FROM Doctor_Schedules
        WHERE doctor_id = ?
        ORDER BY schedule_id
    """, (doctor_id,))
    schedules = cursor.fetchall()

    connection.close()

    return [dict(row) for row in schedules]


def add_doctor_schedule(doctor_id, day_of_week, start_time, end_time):
    if day_of_week not in WEEK_DAYS:
        raise ValueError("Invalid day! Use a day name like Sunday")

    try:
        start = datetime.strptime(start_time, "%H:%M").strftime("%H:%M")
        end = datetime.strptime(end_time, "%H:%M").strftime("%H:%M")
    except ValueError:
        raise ValueError("Invalid time format! Use HH:MM")

    if start >= end:
        raise ValueError("Start time must be before end time!")

    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute(
        "SELECT doctor_id FROM Doctors WHERE doctor_id = ?",
        (doctor_id,)
    )
    if cursor.fetchone() is None:
        connection.close()
        raise ValueError("Doctor not found!")

    cursor.execute("""
        SELECT schedule_id
        FROM Doctor_Schedules
        WHERE doctor_id = ?
        AND day_of_week = ?
        AND start_time < ?
        AND end_time > ?
    """, (doctor_id, day_of_week, end, start))

    if cursor.fetchone() is not None:
        connection.close()
        raise ValueError("This time overlaps with an existing schedule!")

    cursor.execute("""
        INSERT INTO Doctor_Schedules (doctor_id, day_of_week, start_time, end_time)
        VALUES (?, ?, ?, ?)
    """, (doctor_id, day_of_week, start, end))

    connection.commit()
    schedule_id = cursor.lastrowid
    connection.close()

    return schedule_id


def delete_doctor_schedule(schedule_id):
    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute(
        "SELECT schedule_id FROM Doctor_Schedules WHERE schedule_id = ?",
        (schedule_id,)
    )
    if cursor.fetchone() is None:
        connection.close()
        raise ValueError("Schedule not found!")

    cursor.execute(
        "DELETE FROM Doctor_Schedules WHERE schedule_id = ?",
        (schedule_id,)
    )

    connection.commit()
    connection.close()

    return True
