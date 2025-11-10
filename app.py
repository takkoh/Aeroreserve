# app.py
import base64
import io
import os
from datetime import datetime, timedelta
from flask import Flask, jsonify, request, send_file
from flask_cors import CORS
from flask_jwt_extended import (
    JWTManager, create_access_token, jwt_required, get_jwt_identity
)
from passlib.hash import bcrypt
from models import db, User, Airline, Flight, Reservation, FlightStatus
import qrcode
import random
import string

def create_app():
    app = Flask(__name__)
    app.config['SQLALCHEMY_DATABASE_URI'] = os.getenv('DATABASE_URI', 'sqlite:///aeroreserve.db')
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
    app.config['JWT_SECRET_KEY'] = os.getenv('JWT_SECRET_KEY', 'super-secret-change-me')
    db.init_app(app)
    JWTManager(app)
    return app

app = create_app()
CORS(app)


def generate_pnr(length=6):
    chars = string.ascii_uppercase + string.digits
    return ''.join(random.choice(chars) for _ in range(length))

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

@app.route('/login', methods=['POST'])
def login():
    data = request.get_json() or {}
    email = data.get('email'); password = data.get('password')
    if not (email and password):
        return jsonify({'msg': 'email y password requeridos'}), 400
    user = User.query.filter_by(email=email).first()
    if not user or not bcrypt.verify(password, user.password_hash):
        return jsonify({'msg': 'credenciales inválidas'}), 401
    access_token = create_access_token(identity=str(user.id), expires_delta=timedelta(hours=8))
    return jsonify({'access_token': access_token, 'user': {'id': user.id, 'name': user.name, 'email': user.email}})

@app.route('/flights', methods=['GET'])
def list_flights():
    # filtros: origin, destination, date (YYYY-MM-DD)
    origin = request.args.get('origin')
    destination = request.args.get('destination')
    date_str = request.args.get('date')
    q = Flight.query
    if origin:
        q = q.filter(Flight.origin.ilike(f'%{origin}%'))
    if destination:
        q = q.filter(Flight.destination.ilike(f'%{destination}%'))
    if date_str:
        try:
            date = datetime.fromisoformat(date_str)
            start = datetime(date.year, date.month, date.day)
            end = start + timedelta(days=1)
            q = q.filter(Flight.departure >= start, Flight.departure < end)
        except Exception:
            return jsonify({'msg': 'Formato de fecha inválido. Use YYYY-MM-DD'}), 400
    flights = q.all()
    out = []
    for f in flights:
        available = f.capacity - len([r for r in f.reservations if r.status == 'booked' or r.status == 'checked_in'])
        out.append({
            'id': f.id,
            'flight_number': f.flight_number,
            'airline': f.airline.name,
            'origin': f.origin,
            'destination': f.destination,
            'departure': f.departure.isoformat(),
            'arrival': f.arrival.isoformat(),
            'gate': f.gate,
            'status': f.status.value,
            'available_seats': available
        })
    return jsonify(out)

@app.route('/reservations', methods=['POST'])
@jwt_required()
def create_reservation():
    user_id = get_jwt_identity()
    data = request.get_json() or {}
    flight_id = data.get('flight_id')
    seat = data.get('seat')  # optional, seat selection basic
    if not flight_id:
        return jsonify({'msg': 'flight_id requerido'}), 400
    flight = Flight.query.get(flight_id)
    if not flight:
        return jsonify({'msg': 'vuelo no encontrado'}), 404
    # check availability
    booked = len([r for r in flight.reservations if r.status in ('booked','checked_in')])
    if booked >= flight.capacity:
        return jsonify({'msg': 'vuelo lleno'}), 400
    # generate unique PNR
    pnr = generate_pnr()
    while Reservation.query.filter_by(pnr=pnr).first():
        pnr = generate_pnr()
    res = Reservation(pnr=pnr, user_id=user_id, flight_id=flight_id, seat=seat or None)
    db.session.add(res)
    db.session.commit()
    return jsonify({'msg': 'reserva creada', 'pnr': pnr, 'reservation_id': res.id}), 201

@app.route('/reservations/<int:res_id>', methods=['DELETE'])
@jwt_required()
def cancel_reservation(res_id):
    user_id = get_jwt_identity()
    res = Reservation.query.get(res_id)
    if not res or res.user_id != user_id:
        return jsonify({'msg': 'reserva no encontrada o no tienes permiso'}), 404
    if res.status == 'cancelled':
        return jsonify({'msg': 'ya cancelada'}), 400
    res.status = 'cancelled'
    db.session.commit()
    return jsonify({'msg': 'reserva cancelada'})

@app.route('/checkin', methods=['POST'])
@jwt_required()
def checkin():
    user_id = get_jwt_identity()
    data = request.get_json() or {}
    pnr = data.get('pnr')
    seat = data.get('seat')  # allow selecting seat during check-in
    if not pnr:
        return jsonify({'msg': 'pnr requerido'}), 400
    res = Reservation.query.filter_by(pnr=pnr, user_id=user_id).first()
    if not res:
        return jsonify({'msg': 'reserva no encontrada'}), 404
    if res.status == 'cancelled':
        return jsonify({'msg': 'no es posible hacer check-in, reserva cancelada'}), 400
    # assign seat if provided
    if seat:
        res.seat = seat
    res.status = 'checked_in'
    db.session.commit()

    # generate QR with basic info (pnr, flight, name, seat)
    payload = {
        'pnr': res.pnr,
        'flight_number': res.flight.flight_number,
        'name': res.user.name,
        'seat': res.seat,
        'departure': res.flight.departure.isoformat()
    }
    import json
    qr = qrcode.QRCode(box_size=6, border=1)
    qr.add_data(json.dumps(payload))
    qr.make(fit=True)
    img = qr.make_image()
    buffered = io.BytesIO()
    img.save(buffered, format="PNG")
    img_bytes = buffered.getvalue()
    b64 = base64.b64encode(img_bytes).decode('utf-8')
    return jsonify({'msg': 'check-in completo', 'pnr': res.pnr, 'qr_png_base64': b64})

# admin endpoints minimal (no auth separation for simplicity)
@app.route('/admin/flights', methods=['POST'])
def admin_create_flight():
    data = request.get_json() or {}
    # expect flight_number, airline_name (or airline_id), origin, destination, departure ISO, arrival ISO, capacity
    airline_name = data.get('airline_name')
    airline = Airline.query.filter_by(name=airline_name).first()
    if not airline:
        airline = Airline(name=airline_name or 'Unknown')
        db.session.add(airline)
        db.session.commit()
    flight = Flight(
        flight_number = data.get('flight_number') or f'FL{random.randint(100,999)}',
        airline_id = airline.id,
        origin = data.get('origin'),
        destination = data.get('destination'),
        departure = datetime.fromisoformat(data.get('departure')),
        arrival = datetime.fromisoformat(data.get('arrival')),
        gate = data.get('gate'),
        capacity = int(data.get('capacity', 150))
    )
    db.session.add(flight)
    db.session.commit()
    return jsonify({'msg': 'vuelo creado', 'flight_id': flight.id}), 201

if __name__ == '__main__':
    # crear tablas si no existen
    with app.app_context():
        db.create_all()
    app.run(debug=True)
