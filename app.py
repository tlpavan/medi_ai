from flask import Flask, request, jsonify
from flask_cors import CORS
from flask_jwt_extended import JWTManager, create_access_token, jwt_required, get_jwt_identity
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, timedelta
import math

from database import db, generate_sos_code, User, Patient, EmergencyEvent, Hospital
from models import seed_hospitals

app = Flask(__name__)
CORS(app, origins="*")

app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///mediassist.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['JWT_SECRET_KEY'] = 'mediassist-super-secret-key-2024'
app.config['JWT_ACCESS_TOKEN_EXPIRES'] = timedelta(hours=24)

db.init_app(app)
jwt = JWTManager(app)

def haversine(lat1, lon1, lat2, lon2):
    R = 6371
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat/2)**2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon/2)**2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

with app.app_context():
    db.create_all()
    seed_hospitals()

# ── AUTH ────────────────────────────────────────────────
@app.route('/api/register', methods=['POST'])
def register():
    data = request.json
    if User.query.filter_by(email=data['email']).first():
        return jsonify({'error': 'Email already exists'}), 400
    user = User(
        name=data['name'],
        email=data['email'],
        password=generate_password_hash(data['password']),
        role=data.get('role', 'patient')
    )
    db.session.add(user)
    db.session.flush()
    if user.role == 'patient':
        profile = Patient(
            user_id=user.id,
            age=data.get('age'),
            blood_type=data.get('blood_type', 'Unknown'),
            allergies=data.get('allergies', 'None'),
            conditions=data.get('conditions', 'None'),
            medications=data.get('medications', 'None'),
            emergency_contact=data.get('emergency_contact', ''),
            emergency_phone=data.get('emergency_phone', ''),
            insurance=data.get('insurance', 'None')
        )
        db.session.add(profile)
    db.session.commit()
    token = create_access_token(identity={'id': user.id, 'role': user.role})
    return jsonify({'token': token, 'user': {'id': user.id, 'name': user.name, 'role': user.role}}), 201

@app.route('/api/login', methods=['POST'])
def login():
    data = request.json
    user = User.query.filter_by(email=data['email']).first()
    if not user or not check_password_hash(user.password, data['password']):
        return jsonify({'error': 'Invalid credentials'}), 401
    token = create_access_token(identity={'id': user.id, 'role': user.role})
    return jsonify({'token': token, 'user': {'id': user.id, 'name': user.name, 'role': user.role}}), 200

# ── PATIENT ──────────────────────────────────────────────
@app.route('/api/patient/profile', methods=['GET'])
@jwt_required()
def get_patient_profile():
    identity = get_jwt_identity()
    patient = Patient.query.filter_by(user_id=identity['id']).first()
    if not patient:
        return jsonify({'error': 'Profile not found'}), 404
    user = User.query.get(identity['id'])
    return jsonify({
        'name': user.name, 'email': user.email,
        'age': patient.age, 'blood_type': patient.blood_type,
        'allergies': patient.allergies, 'conditions': patient.conditions,
        'medications': patient.medications, 'emergency_contact': patient.emergency_contact,
        'emergency_phone': patient.emergency_phone, 'insurance': patient.insurance
    })

@app.route('/api/patient/profile', methods=['PUT'])
@jwt_required()
def update_patient_profile():
    identity = get_jwt_identity()
    data = request.json
    patient = Patient.query.filter_by(user_id=identity['id']).first()
    if not patient:
        return jsonify({'error': 'Profile not found'}), 404
    for field in ['age', 'blood_type', 'allergies', 'conditions', 'medications', 'emergency_contact', 'emergency_phone', 'insurance']:
        if field in data:
            setattr(patient, field, data[field])
    db.session.commit()
    return jsonify({'message': 'Profile updated'})

# ── SOS ──────────────────────────────────────────────────
@app.route('/api/sos/trigger', methods=['POST'])
@jwt_required()
def trigger_sos():
    identity = get_jwt_identity()
    data = request.json
    patient = Patient.query.filter_by(user_id=identity['id']).first()
    if not patient:
        return jsonify({'error': 'Patient profile not found'}), 404

    # Cancel any existing active emergencies
    EmergencyEvent.query.filter_by(patient_id=patient.id, status='active').update({'status': 'cancelled'})

    code = generate_sos_code()
    event = EmergencyEvent(
        patient_id=patient.id,
        sos_code=code,
        latitude=data.get('latitude'),
        longitude=data.get('longitude'),
        status='active'
    )
    db.session.add(event)
    db.session.commit()

    nearby = []
    if data.get('latitude') and data.get('longitude'):
        hospitals = Hospital.query.all()
        for h in hospitals:
            dist = haversine(data['latitude'], data['longitude'], h.latitude, h.longitude)
            nearby.append({'id': h.id, 'name': h.name, 'address': h.address,
                           'phone': h.phone, 'distance_km': round(dist, 2),
                           'available_beds': h.available_beds, 'specialties': h.specialties,
                           'latitude': h.latitude, 'longitude': h.longitude})
        nearby.sort(key=lambda x: x['distance_km'])
        nearby = nearby[:3]

    return jsonify({'sos_code': code, 'event_id': event.id, 'nearby_hospitals': nearby})

@app.route('/api/sos/resolve/<int:event_id>', methods=['PUT'])
@jwt_required()
def resolve_sos(event_id):
    event = EmergencyEvent.query.get_or_404(event_id)
    event.status = 'resolved'
    event.resolved_at = datetime.utcnow()
    db.session.commit()
    return jsonify({'message': 'Emergency resolved'})

# ── DOCTOR ───────────────────────────────────────────────
@app.route('/api/doctor/access', methods=['POST'])
@jwt_required()
def doctor_access():
    identity = get_jwt_identity()
    if identity['role'] != 'doctor':
        return jsonify({'error': 'Doctors only'}), 403
    data = request.json
    sos_code = data.get('sos_code')
    event = EmergencyEvent.query.filter_by(sos_code=sos_code, status='active').first()
    if not event:
        return jsonify({'error': 'Invalid or expired SOS code'}), 404
    patient = event.patient
    user = User.query.get(patient.user_id)
    return jsonify({
        'event_id': event.id,
        'patient': {
            'name': user.name, 'age': patient.age, 'blood_type': patient.blood_type,
            'allergies': patient.allergies, 'conditions': patient.conditions,
            'medications': patient.medications, 'emergency_contact': patient.emergency_contact,
            'emergency_phone': patient.emergency_phone, 'insurance': patient.insurance
        },
        'location': {'latitude': event.latitude, 'longitude': event.longitude},
        'activated_at': event.created_at.isoformat()
    })

@app.route('/api/doctor/active-emergencies', methods=['GET'])
@jwt_required()
def active_emergencies():
    identity = get_jwt_identity()
    if identity['role'] != 'doctor':
        return jsonify({'error': 'Doctors only'}), 403
    events = EmergencyEvent.query.filter_by(status='active').all()
    result = []
    for e in events:
        patient = e.patient
        user = User.query.get(patient.user_id)
        result.append({
            'event_id': e.id, 'sos_code': e.sos_code,
            'patient_name': user.name, 'blood_type': patient.blood_type,
            'latitude': e.latitude, 'longitude': e.longitude,
            'activated_at': e.created_at.isoformat()
        })
    return jsonify(result)

# ── HOSPITALS ────────────────────────────────────────────
@app.route('/api/hospitals', methods=['GET'])
@jwt_required()
def get_hospitals():
    lat = request.args.get('lat', type=float)
    lon = request.args.get('lon', type=float)
    hospitals = Hospital.query.all()
    result = []
    for h in hospitals:
        d = haversine(lat, lon, h.latitude, h.longitude) if lat and lon else None
        result.append({'id': h.id, 'name': h.name, 'address': h.address,
                       'phone': h.phone, 'available_beds': h.available_beds,
                       'specialties': h.specialties, 'latitude': h.latitude,
                       'longitude': h.longitude, 'distance_km': round(d, 2) if d else None})
    if lat and lon:
        result.sort(key=lambda x: x['distance_km'] or 9999)
    return jsonify(result)

# ── AI CHAT ──────────────────────────────────────────────
@app.route('/api/chat', methods=['POST'])
@jwt_required()
def ai_chat():
    data = request.json
    msg = data.get('message', '').lower()
    # Simple rule-based responses (replace with Claude API for production)
    responses = {
        'chest pain': '🚨 Chest pain can be serious. If severe, press SOS immediately. Sit down, stay calm, and avoid exertion.',
        'fever': '🌡️ For fever above 103°F/39.4°C, seek medical attention. Stay hydrated and rest.',
        'bleeding': '🩸 Apply direct pressure with a clean cloth. If bleeding is severe or won\'t stop, press SOS now.',
        'breathing': '😮‍💨 Difficulty breathing is an emergency. Press SOS immediately and try to stay calm.',
        'allergy': '⚠️ For allergic reactions with swelling or trouble breathing, use your EpiPen if available and press SOS.',
        'headache': '💊 For severe sudden headache ("worst of your life"), seek emergency care immediately.',
        'fall': '🦴 After a fall, don\'t move if you suspect a spine injury. Press SOS for assistance.',
    }
    for key, response in responses.items():
        if key in msg:
            return jsonify({'response': response})
    return jsonify({'response': '🤖 I\'m MediAssist AI. For emergencies, press the SOS button immediately. I can help with symptom guidance. What are you experiencing?'})

if __name__ == '__main__':
    app.run(debug=True, port=5000)