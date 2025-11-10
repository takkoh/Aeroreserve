# seed_db.py
from app import app
from models import db, Airline, Flight
from datetime import datetime, timedelta

with app.app_context():
    db.create_all()
    if not Airline.query.first():
        a1 = Airline(name='Sonora Air', code='SA')
        a2 = Airline(name='Desert Wings', code='DW')
        db.session.add_all([a1, a2])
        db.session.commit()

        now = datetime.utcnow()
        f1 = Flight(
            flight_number='SA101',
            airline_id=a1.id,
            origin='Hermosillo',
            destination='Mexico City',
            departure=now + timedelta(days=2, hours=3),
            arrival=now + timedelta(days=2, hours=5),
            gate='A3',
            capacity=120
        )
        f2 = Flight(
            flight_number='DW210',
            airline_id=a2.id,
            origin='Hermosillo',
            destination='Guadalajara',
            departure=now + timedelta(days=1, hours=6),
            arrival=now + timedelta(days=1, hours=8),
            gate='B1',
            capacity=100
        )
        db.session.add_all([f1, f2])
        db.session.commit()
        print('Seed completado: aerolíneas y vuelos creados.')
    else:
        print('DB ya tenía datos.')
