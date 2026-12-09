# Clinic Appointment & Patient Records System

A backend API for a clinic: patients register and book appointments, doctors
manage their schedules, record visits and write prescriptions.

Built with **Python**, **FastAPI** and **SQLite**.

## 1. How to run

Open a terminal in the project folder, then:

```
pip install -r requirements.txt
```

Windows PowerShell:

```
$env:SECRET_KEY="clinic-secret-key-12345-change-me"
python -m uvicorn main:app --reload
```

Then open the interactive API page in the browser:

```
http://127.0.0.1:8000/docs
```

`SECRET_KEY` is used to sign login tokens. Without it, login returns an error.

## 2. How to run the tests

In a second terminal (keep the server running or not, it does not matter):

```
python -m unittest test_integration -v
```

The tests use a temporary copy of the database, so your data is not changed.
Expected result: `Ran 13 tests ... OK`.

## 3. Test accounts

| Role    | Email            | Password   |
|---------|------------------|------------|
| Doctor  | ahmed@test.com   | Doctor123  |
| Doctor  | sara@test.com    | Doctor123  |
| Patient | register one with `POST /auth/register` | your choice (min 8 characters) |

Ahmed Samir is `doctor_id` 1 (Dental, works Sunday and Tuesday 10:00-14:00).
Sara Mostafa is `doctor_id` 2 (Cardiology, works Monday and Wednesday 12:00-16:00).

The other demo users in the database (mohamed, nour, omar, mariam) have fake
password hashes, so they cannot log in. They only exist as sample data.

## 4. How to use the API (Swagger page)

1. `POST /auth/login`, then copy the `access_token` from the response.
2. Click **Authorize** (top right) and paste the token.
3. Now call any endpoint. The token expires after 30 minutes.

## 5. Endpoints

| Method | Path | Who can use it |
|--------|------|----------------|
| POST | `/auth/register` | anyone (creates a patient) |
| POST | `/auth/login` | anyone |
| GET | `/me`, `/specialties` | logged-in user |
| GET | `/doctors?specialty=...` or `?specialty_id=...` | logged-in user |
| POST | `/appointments` | patient |
| GET | `/appointments` | patient and doctor see only their own |
| PUT | `/appointments/{id}` | the patient or doctor of that appointment |
| POST | `/appointments/{id}/cancel` | the patient or doctor of that appointment |
| GET | `/appointments/available?doctor_id=..&date=YYYY-MM-DD` | logged-in user |
| GET | `/appointments/schedule/{doctor_id}` | logged-in user |
| POST | `/appointments/schedule` | doctor (own schedule) |
| DELETE | `/appointments/schedule/{schedule_id}` | doctor (own schedule) |
| POST | `/medical-records/visits` | doctor of that appointment |
| GET | `/medical-records/patients/{patient_id}/visits` | the patient, or a doctor who treats the patient |
| POST | `/medical-records/prescriptions` | doctor of that visit |
| POST | `/medical-records/prescriptions/{id}/items` | doctor of that prescription |
| GET | `/medical-records/prescriptions/{id}` | the patient or the doctor of that prescription |

## 6. Project structure

```
main.py                         starts the server and connects all routers
database.py                     opens the SQLite connection (one place for everyone)
auth/                           register, login, token and role checks
app/appointments/               appointment logic (appointment.py) and endpoints (routes.py)
app/medical_records/            visits.py, prescriptions.py and endpoints (records_routes.py)
app/doctors/                    search doctors by specialty
database/Clinic_System_Final.db the SQLite database (9 tables)
test_integration.py             13 integration tests
```

## 7. Database (9 tables)

`Users`, `Specialties`, `Doctors`, `Patients`, `Doctor_Schedules`,
`Appointments`, `Visits`, `Prescriptions`, `Prescription_Items`.

- Dates and times are text: `YYYY-MM-DD HH:MM`. Days of the week are in English (`Sunday`).
- A unique index stops the same doctor from having two active appointments at the same time.
- Each appointment has at most one visit, and each visit has at most one prescription.
- One appointment slot lasts 30 minutes (`SLOT_MINUTES` in `app/appointments/appointment.py`).

## 8. Team

- Person 1 / 2: database design, register and login.
- Person 3: appointments and doctor schedules.
- Person 4: visits and prescriptions.
