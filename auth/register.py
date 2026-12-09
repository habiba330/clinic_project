
import sqlite3

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, EmailStr, Field
from pwdlib import PasswordHash

from database import get_db_connection


router = APIRouter(prefix="/auth", tags=["Authentication"])

password_hasher = PasswordHash.recommended()


# Registration data model
class PatientRegister(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(min_length=8)
    phone: str = Field(min_length=7, max_length=20)
    date_of_birth: str | None = None
    gender: str | None = None


# Password hashing
def hash_password(password: str) -> str:
    return password_hasher.hash(password)


# Patient registration endpoint
@router.post("/register")
def register_patient(patient: PatientRegister):

    connection = get_db_connection()

    try:
        cursor = connection.cursor()

        # Create user account
        cursor.execute("""
            INSERT INTO Users
            (name, email, password_hash, role)
            VALUES (?, ?, ?, ?)
        """, (
            patient.name,
            str(patient.email).lower(),
            hash_password(patient.password),
            "Patient"
        ))

        user_id = cursor.lastrowid

        # Create patient profile
        cursor.execute("""
            INSERT INTO Patients
            (name, phone, date_of_birth, gender, user_id)
            VALUES (?, ?, ?, ?, ?)
        """, (
            patient.name,
            patient.phone,
            patient.date_of_birth,
            patient.gender,
            user_id
        ))

        patient_id = cursor.lastrowid

        # Save both operations
        connection.commit()

        return {
            "message": "Registration successful",
            "user_id": user_id,
            "patient_id": patient_id,
            "role": "Patient"
        }

    except sqlite3.IntegrityError:
        connection.rollback()

        raise HTTPException(
            status_code=409,
            detail="Email already registered or invalid account data"
        )

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()