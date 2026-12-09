import sqlite3

from database import get_db_connection


def create_prescription(visit_id):
    conn = get_db_connection()

    try:
        cursor = conn.cursor()

        cursor.execute(
            "SELECT visit_id FROM Visits WHERE visit_id = ?",
            (visit_id,),
        )
        if cursor.fetchone() is None:
            raise ValueError("Visit not found!")

        cursor.execute(
            "SELECT prescription_id FROM Prescriptions WHERE visit_id = ?",
            (visit_id,),
        )
        if cursor.fetchone() is not None:
            raise ValueError("This visit already has a prescription!")

        cursor.execute(
            """
            INSERT INTO Prescriptions (visit_id, prescribed_at)
            VALUES (?, CURRENT_TIMESTAMP)
        """,
            (visit_id,),
        )

        conn.commit()

        prescription_id = cursor.lastrowid
        return prescription_id

    except sqlite3.Error as e:
        conn.rollback()
        raise ValueError(f"Error creating prescription: {e}")

    finally:
        conn.close()


def add_prescription_item(prescription_id, medication, dosage, instructions, duration):
    conn = get_db_connection()

    try:
        cursor = conn.cursor()

        cursor.execute(
            "SELECT prescription_id FROM Prescriptions WHERE prescription_id = ?",
            (prescription_id,),
        )
        if cursor.fetchone() is None:
            raise ValueError("Prescription not found!")

        cursor.execute(
            """
            INSERT INTO Prescription_Items
            (prescription_id, medication, dosage, instructions, duration)
            VALUES (?, ?, ?, ?, ?)
        """,
            (prescription_id, medication, dosage, instructions, duration),
        )

        conn.commit()
        return cursor.lastrowid

    except sqlite3.Error as e:
        conn.rollback()
        raise ValueError(f"Error adding medicine: {e}")

    finally:
        conn.close()


def get_prescription(prescription_id):
    conn = get_db_connection()

    try:
        cursor = conn.cursor()

        cursor.execute(
            """
            SELECT *
            FROM Prescriptions
            WHERE prescription_id = ?
        """,
            (prescription_id,),
        )

        prescription = cursor.fetchone()

        if prescription is None:
            return None, []

        cursor.execute(
            """
            SELECT *
            FROM Prescription_Items
            WHERE prescription_id = ?
        """,
            (prescription_id,),
        )

        items = cursor.fetchall()

        return dict(prescription), [dict(item) for item in items]

    except sqlite3.Error as e:
        raise ValueError(f"Error getting prescription: {e}")

    finally:
        conn.close()
