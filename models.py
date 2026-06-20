from database import db, generate_sos_code, Hospital
from datetime import datetime

def seed_hospitals():
    hospitals = [
        {"name": "City General Hospital", "address": "123 Main St", "latitude": 17.3850, "longitude": 78.4867, "phone": "+91-40-12345678", "available_beds": 45, "specialties": "Cardiology,Neurology,Trauma"},
        {"name": "Apollo Medical Center", "address": "456 Health Ave", "latitude": 17.4126, "longitude": 78.2682, "phone": "+91-40-87654321", "available_beds": 30, "specialties": "Oncology,Orthopedics,Pediatrics"},
        {"name": "Sunrise Emergency Hospital", "address": "789 Care Blvd", "latitude": 17.4399, "longitude": 78.3489, "phone": "+91-40-11223344", "available_beds": 20, "specialties": "Emergency,Trauma,ICU"},
        {"name": "Medilife Hospital", "address": "321 Wellness Rd", "latitude": 17.3616, "longitude": 78.4747, "phone": "+91-40-55667788", "available_beds": 60, "specialties": "Surgery,Cardiology,Nephrology"},
    ]
    for h in hospitals:
        existing = Hospital.query.filter_by(name=h['name']).first()
        if not existing:
            hospital = Hospital(**h)
            db.session.add(hospital)
    db.session.commit()