"""
Integration tests for the Clinic Appointment System.

These tests run the WHOLE flow (register, login, appointments, visits,
prescriptions) through the real API, on a TEMPORARY COPY of the database.
Your real database file is never touched.

How to run (from the project folder):
    python -m unittest test_integration -v
"""

import os
import shutil
import sqlite3
import tempfile
import unittest
from datetime import date, timedelta

if not os.environ.get("SECRET_KEY"):
    os.environ["SECRET_KEY"] = "test-secret-key-for-tests"

from fastapi.testclient import TestClient
from pwdlib import PasswordHash

import database
import main


REAL_DB = "database/Clinic_System_Final.db"
DOCTOR_PASSWORD = "Doctor123"


def next_weekday(weekday):
    # weekday: Monday = 0 ... Sunday = 6. Returns a future date as text.
    today = date.today()
    days_ahead = (weekday - today.weekday()) % 7 or 7
    return (today + timedelta(days=days_ahead)).isoformat()


class ClinicIntegrationTests(unittest.TestCase):

    def setUp(self):
        # 1. Work on a temporary copy of the database
        self.temp_dir = tempfile.mkdtemp()
        self.temp_db = os.path.join(self.temp_dir, "test.db")
        shutil.copyfile(REAL_DB, self.temp_db)
        self.old_path = database.DATABASE_PATH
        database.DATABASE_PATH = self.temp_db

        # 2. Give the demo doctors a real password so they can log in
        hashed = PasswordHash.recommended().hash(DOCTOR_PASSWORD)
        connection = sqlite3.connect(self.temp_db)
        connection.execute("UPDATE Users SET password_hash = ? WHERE user_id IN (4, 5)", (hashed,))
        connection.commit()
        connection.close()

        self.client = TestClient(main.app)

        # 3. Dates: doctor 1 works on Sunday (10:00-14:00)
        # (8 weeks ahead, so it does not collide with bookings you made by hand)
        self.sunday = (date.fromisoformat(next_weekday(6)) + timedelta(weeks=8)).isoformat()
        self.slot = self.sunday + " 10:00"

        # 4. Two patients and two doctors, all logged in
        self.patient1 = self.register_and_login("Patient One", "p1@test.com")
        self.patient2 = self.register_and_login("Patient Two", "p2@test.com")
        self.doctor1 = self.login("ahmed@test.com", DOCTOR_PASSWORD)
        self.doctor2 = self.login("sara@test.com", DOCTOR_PASSWORD)

    def tearDown(self):
        database.DATABASE_PATH = self.old_path
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    # ---------- helpers ----------
    def login(self, email, password):
        response = self.client.post("/auth/login", json={"email": email, "password": password})
        self.assertEqual(response.status_code, 200, response.text)
        return {"Authorization": "Bearer " + response.json()["access_token"]}

    def register_and_login(self, name, email):
        response = self.client.post("/auth/register", json={
            "name": name, "email": email, "password": "Test12345", "phone": "01012345678"
        })
        self.assertEqual(response.status_code, 200, response.text)
        return self.login(email, "Test12345")

    def patient_id_of(self, email):
        connection = sqlite3.connect(self.temp_db)
        row = connection.execute(
            "SELECT patient_id FROM Patients WHERE user_id = (SELECT user_id FROM Users WHERE email = ?)",
            (email,),
        ).fetchone()
        connection.close()
        return row[0]

    def book(self, headers, doctor_id=1, when=None):
        return self.client.post("/appointments", headers=headers, json={
            "doctor_id": doctor_id,
            "appointment_datetime": when or self.slot,
            "reason": "Checkup",
        })

    def book_and_visit(self):
        appointment_id = self.book(self.patient1).json()["appointment_id"]
        response = self.client.post("/medical-records/visits", headers=self.doctor1, json={
            "appointment_id": appointment_id, "diagnosis": "Flu",
            "notes": "Rest", "visit_date": self.sunday,
        })
        self.assertEqual(response.status_code, 200, response.text)
        return appointment_id, response.json()["visit_id"]

    # ---------- appointments ----------
    def test_patient_can_book_appointment(self):
        response = self.book(self.patient1)
        self.assertEqual(response.status_code, 200)
        self.assertIn("appointment_id", response.json())

    def test_same_doctor_same_time_is_blocked(self):
        self.book(self.patient1)
        response = self.book(self.patient2)
        self.assertEqual(response.status_code, 409)

    def test_doctor_cannot_book_as_patient(self):
        response = self.book(self.doctor1)
        self.assertEqual(response.status_code, 403)

    def test_booking_outside_working_hours_is_rejected(self):
        response = self.book(self.patient1, when=self.sunday + " 20:00")
        self.assertEqual(response.status_code, 400)

    def test_available_slots_hide_booked_time(self):
        before = self.client.get(
            f"/appointments/available?doctor_id=1&date={self.sunday}", headers=self.patient1
        ).json()["available_slots"]
        self.assertIn(self.slot, before)

        self.book(self.patient1)

        after = self.client.get(
            f"/appointments/available?doctor_id=1&date={self.sunday}", headers=self.patient1
        ).json()["available_slots"]
        self.assertNotIn(self.slot, after)

    def test_patient_sees_only_own_appointments(self):
        self.book(self.patient1)
        mine = self.client.get("/appointments", headers=self.patient1).json()["appointments"]
        others = self.client.get("/appointments", headers=self.patient2).json()["appointments"]
        self.assertEqual(len(mine), 1)
        self.assertEqual(len(others), 0)

    def test_update_and_cancel_own_appointment(self):
        appointment_id = self.book(self.patient1).json()["appointment_id"]

        update = self.client.put(
            f"/appointments/{appointment_id}", headers=self.patient1,
            json={"new_datetime": self.sunday + " 11:00"},
        )
        self.assertEqual(update.status_code, 200)

        cancel = self.client.post(f"/appointments/{appointment_id}/cancel", headers=self.patient1)
        self.assertEqual(cancel.status_code, 200)

        cancel_again = self.client.post(f"/appointments/{appointment_id}/cancel", headers=self.patient1)
        self.assertEqual(cancel_again.status_code, 400)

    def test_other_patient_cannot_cancel(self):
        appointment_id = self.book(self.patient1).json()["appointment_id"]
        response = self.client.post(f"/appointments/{appointment_id}/cancel", headers=self.patient2)
        self.assertEqual(response.status_code, 403)

    # ---------- doctor schedules ----------
    def test_doctor_manages_own_schedule(self):
        add = self.client.post("/appointments/schedule", headers=self.doctor1, json={
            "day_of_week": "Friday", "start_time": "09:00", "end_time": "12:00"
        })
        self.assertEqual(add.status_code, 200)
        schedule_id = add.json()["schedule_id"]

        other_doctor = self.client.delete(f"/appointments/schedule/{schedule_id}", headers=self.doctor2)
        self.assertEqual(other_doctor.status_code, 403)

        own = self.client.delete(f"/appointments/schedule/{schedule_id}", headers=self.doctor1)
        self.assertEqual(own.status_code, 200)

    # ---------- doctors ----------
    def test_search_doctor_by_specialty(self):
        response = self.client.get("/doctors?specialty=cardio", headers=self.patient1)
        names = [doctor["name"] for doctor in response.json()["doctors"]]
        self.assertEqual(names, ["Sara Mostafa"])

    # ---------- medical records ----------
    def test_only_the_doctor_of_the_appointment_can_add_visit(self):
        appointment_id = self.book(self.patient1).json()["appointment_id"]
        body = {"appointment_id": appointment_id, "diagnosis": "Flu", "visit_date": self.sunday}

        patient = self.client.post("/medical-records/visits", headers=self.patient1, json=body)
        other_doctor = self.client.post("/medical-records/visits", headers=self.doctor2, json=body)
        right_doctor = self.client.post("/medical-records/visits", headers=self.doctor1, json=body)
        again = self.client.post("/medical-records/visits", headers=self.doctor1, json=body)

        self.assertEqual(patient.status_code, 403)
        self.assertEqual(other_doctor.status_code, 403)
        self.assertEqual(right_doctor.status_code, 200)
        self.assertEqual(again.status_code, 409)

    def test_prescription_flow(self):
        _, visit_id = self.book_and_visit()

        created = self.client.post("/medical-records/prescriptions", headers=self.doctor1, json={"visit_id": visit_id})
        self.assertEqual(created.status_code, 200)
        prescription_id = created.json()["prescription_id"]

        duplicate = self.client.post("/medical-records/prescriptions", headers=self.doctor1, json={"visit_id": visit_id})
        self.assertEqual(duplicate.status_code, 409)

        item = self.client.post(
            f"/medical-records/prescriptions/{prescription_id}/items", headers=self.doctor1,
            json={"medication": "Panadol", "dosage": "500mg", "instructions": "After food", "duration": "5 days"},
        )
        self.assertEqual(item.status_code, 200)

        mine = self.client.get(f"/medical-records/prescriptions/{prescription_id}", headers=self.patient1)
        self.assertEqual(mine.status_code, 200)
        self.assertEqual(len(mine.json()["items"]), 1)

        stranger = self.client.get(f"/medical-records/prescriptions/{prescription_id}", headers=self.patient2)
        self.assertEqual(stranger.status_code, 403)

    def test_visit_history_permissions(self):
        self.book_and_visit()
        patient_id = self.patient_id_of("p1@test.com")

        own = self.client.get(f"/medical-records/patients/{patient_id}/visits", headers=self.patient1)
        self.assertEqual(own.status_code, 200)
        self.assertEqual(len(own.json()["visits"]), 1)

        other_patient = self.client.get(f"/medical-records/patients/{patient_id}/visits", headers=self.patient2)
        self.assertEqual(other_patient.status_code, 403)

        treating_doctor = self.client.get(f"/medical-records/patients/{patient_id}/visits", headers=self.doctor1)
        self.assertEqual(treating_doctor.status_code, 200)

        other_doctor = self.client.get(f"/medical-records/patients/{patient_id}/visits", headers=self.doctor2)
        self.assertEqual(other_doctor.status_code, 403)


if __name__ == "__main__":
    unittest.main()
