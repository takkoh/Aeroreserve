import base64
import io
import os
from datetime import datetime, timedelta
from flask import Flask, jsonify, request, send_file, render_template
from flask_jwt_extended import (
    JWTManager, create_access_token, jwt_required, get_jwt_identity
)
from passlib.hash import bcrypt
from models import db, User, Airline, Flight, Reservation, FlightStatus
import qrcode
import random
import string
from flask_cors import CORS


# -----------------------------------------------------------
# CONFIGURACIÓN GENERAL DE FLASK
# -----------------------------------------------------------

app = Flask(__name__, static_folder="static", template_folder="templates")
app.config['SQLALCHEMY_DATABASE_URI'] = os.getenv('DATABASE_URI', 'sqlite:///aeroreserve.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['JWT_SECRET_KEY'] = os.getenv('JWT_SECRET_KEY', 'super-secret-change-me')

CORS(app)
db.init_app(app)
JWTManager(app)


# -----------------------------------------------------------
# RUTAS FRONTEND (MULTIPÁGINA)
# -----------------------------------------------------------

@app.route("/")
def home_page():
    return render_template("index.html")

@app.route("/dashboard")
def dashboard_page():
    return render_template("dashboard.html")

@app.route("/admin")
def admin_page():
    return render_template("admin.html")


# -----------------------------------------------------------
# UTILIDADES INTERNAS
# -----------------------------------------------------------

def generate_pnr(length=6):
    chars = string.ascii_uppercase + string.digits
    return ''.join(random.choice(chars) for _ in range(length))


# -----------------------------------------------------------
# REGISTRO DE USUARIO
# -----------------------------------------------------------

@app.route('/register', methods=['POST'])
def register():
    data = request.get_json() or {}
    name = data.get('name')
    email = data.get('email')
    password = data.get('password')

    if not (name and email and password):
        return jsonify({'msg': 'name, email y password requeridos'}), 400

    if User.query.filter_by(email=email).first():
        return jsonify({'msg': 'Email ya registrado'}), 400

    user = User(name=name, email=email, password_hash=bcrypt.hash(password))
    db.session.add(user)
    db.session.commit()

    return jsonify({'msg': 'usuario creado'}), 201


# -----------------------------------------------------------
# LOGIN
# -----------------------------------------------------------

@app.route('/login', methods=['POST'])
def login():
    data = request.get_json() or {}
    email = data.get('email')
    password = data.get('password')

    if not (email and password):
        return jsonify({'msg': 'email y password requeridos'}), 400

    user = User.query.filter_by(email=email).first()

    if not user or not bcrypt.verify(password, user.password_hash):
        return jsonify({'msg': 'credenciales inválidas'}), 401

    token = create_access_token(identity=str(user.id), expires_delta=timedelta(hours=8))

    return jsonify({
        'access_token': token,
        'user': {'id': user.id, 'name': user.name, 'email': user.email}
    })


# -----------------------------------------------------------
# LISTAR VUELOS
# -----------------------------------------------------------

@app.route('/flights', methods=['GET'])
def list_flights():
    flights = Flight.query.all()

    salida = []
    for f in flights:
        disponibles = f.capacity - len([
            r for r in f.reservations if r.status in ('booked', 'checked_in')
        ])

        salida.append({
            'id': f.id,
            'flight_number': f.flight_number,
            'airline': f.airline.name,
            'origin': f.origin,
            'destination': f.destination,
            'departure_time': f.departure.isoformat(),
            'arrival': f.arrival.isoformat(),
            'seats': f.capacity,
            'available_seats': disponibles
        })

    return jsonify(salida)


# -----------------------------------------------------------
# CREAR RESERVA
# -----------------------------------------------------------

@app.route('/reservations', methods=['POST'])
@jwt_required()
def create_reservation():
    user_id = int(get_jwt_identity())
    data = request.get_json() or {}

    flight_id = data.get('flight_id')
    seat = data.get('seat')

    if not flight_id:
        return jsonify({'msg': 'flight_id requerido'}), 400

    flight = Flight.query.get(flight_id)

    if not flight:
        return jsonify({'msg': 'vuelo no encontrado'}), 404

    reservadas = len([
        r for r in flight.reservations if r.status in ('booked', 'checked_in')
    ])

    if reservadas >= flight.capacity:
        return jsonify({'msg': 'vuelo lleno'}), 400

    pnr = generate_pnr()
    while Reservation.query.filter_by(pnr=pnr).first():
        pnr = generate_pnr()

    r = Reservation(
        pnr=pnr,
        user_id=user_id,
        flight_id=flight_id,
        seat=seat or None
    )

    db.session.add(r)
    db.session.commit()

    return jsonify({'msg': 'reserva creada', 'pnr': pnr}), 201


# -----------------------------------------------------------
# MIS RESERVAS
# -----------------------------------------------------------

@app.route('/my_reservations', methods=['GET'])
@jwt_required()
def my_reservations():
    user_id = int(get_jwt_identity())

    reservas = Reservation.query.filter_by(user_id=user_id).all()

    salida = []
    for r in reservas:
        salida.append({
            'id': r.id,
            'pnr': r.pnr,
            'flight_number': r.flight.flight_number,
            'seat': r.seat,
            'status': r.status
        })

    return jsonify(salida)


# -----------------------------------------------------------
# CANCELAR RESERVA
# -----------------------------------------------------------

@app.route('/reservations/<int:res_id>', methods=['DELETE'])
@jwt_required()
def cancel_reservation(res_id):
    user_id = int(get_jwt_identity())
    reserva = Reservation.query.get(res_id)

    if not reserva or reserva.user_id != user_id:
        return jsonify({'msg': 'reserva no encontrada'}), 404

    reserva.status = 'cancelled'
    db.session.commit()

    return jsonify({'msg': 'reserva cancelada'})


# -----------------------------------------------------------
# CHECK-IN (GENERA QR + PASAJE DIGITAL)
# -----------------------------------------------------------

@app.route('/checkin', methods=['POST'])
@jwt_required()
def checkin():
    user_id = int(get_jwt_identity())
    data = request.get_json() or {}

    pnr = data.get("pnr")
    seat = data.get("seat")

    reserva = Reservation.query.filter_by(pnr=pnr, user_id=user_id).first()

    if not reserva:
        return jsonify({'msg': 'pnr no encontrado'}), 404

    if seat:
        reserva.seat = seat

    reserva.status = "checked_in"
    db.session.commit()

    payload = {
        'pnr': reserva.pnr,
        'flight_number': reserva.flight.flight_number,
        'name': reserva.user.name,
        'seat': reserva.seat,
        'departure': reserva.flight.departure.isoformat()
    }

    # generar imagen QR
    import json
    qr = qrcode.QRCode(box_size=6, border=1)
    qr.add_data(json.dumps(payload))
    qr.make(fit=True)
    img = qr.make_image()
    buf = io.BytesIO()
    img.save(buf, format="PNG")

    img_base64 = base64.b64encode(buf.getvalue()).decode()

    payload["qr_png_base64"] = img_base64

    return jsonify(payload)


# -----------------------------------------------------------
# PANEL ADMIN (VER OCUPACIÓN)
# -----------------------------------------------------------

@app.route('/admin/flights', methods=['GET'])
def admin_flights():
    vuelos = Flight.query.all()

    salida = []
    for f in vuelos:
        ocupados = len([
            r for r in f.reservations if r.status in ('booked', 'checked_in')
        ])
        salida.append({
            'id': f.id,
            'origin': f.origin,
            'destination': f.destination,
            'departure': f.departure.isoformat(),
            'occupied': ocupados,
            'available': f.capacity - ocupados
        })

    return jsonify(salida)


# -----------------------------------------------------------
# EJECUCIÓN
# -----------------------------------------------------------

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.run(debug=True)
