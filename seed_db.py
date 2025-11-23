# seed_db.py
from app import app
from models import db, Airline, Flight, User
from datetime import datetime, timedelta
from passlib.hash import bcrypt

with app.app_context():
    db.create_all()

    # Crear usuario admin por defecto
    admin_email = "admin@admin.com"
    admin = User.query.filter_by(email=admin_email).first()

    if not admin:
        admin = User(
            name="Administrador",
            email=admin_email,
            password_hash=bcrypt.hash("admin")
        )
        db.session.add(admin)
        db.session.commit()
        print(">>> Usuario admin creado: admin@admin.com / admin")
    else:
        print(">>> Usuario admin ya existía")

    # Insertar aerolíneas y vuelos solo si no hay datos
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

        print('>>> Seed completado: aerolíneas y vuelos creados.')

    else:
        print('>>> La base ya contenía datos, no se insertó nada.')
