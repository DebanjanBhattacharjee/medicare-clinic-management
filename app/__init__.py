from flask import Flask
from config import Config
from .extensions import db, login_manager, csrf
from .models import Clinic
def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
    db.init_app(app); login_manager.init_app(app); csrf.init_app(app)
    from .routes import main
    app.register_blueprint(main)
    @app.context_processor
    def inject_globals():
        from datetime import date
        return {"today": date.today().isoformat()}
    with app.app_context():
        db.create_all()
        # Add fields introduced in later versions without deleting existing clinic data.
        from sqlalchemy import inspect
        inspector = inspect(db.engine)
        migrations = {
            "appointment": {
                "doctor_name": "VARCHAR(120)",
                "preferred_time": "VARCHAR(40)",
                "fee": "FLOAT DEFAULT 0",
                "payment_status": "VARCHAR(40) DEFAULT 'Unpaid'",
                "payment_reference": "VARCHAR(120) DEFAULT ''",
            },
            "vaccination": {"dose": "VARCHAR(60)", "fee": "FLOAT DEFAULT 0", "payment_status": "VARCHAR(40) DEFAULT 'Unpaid'", "payment_reference": "VARCHAR(120) DEFAULT ''"},
        }
        for table, columns in migrations.items():
            existing = {column["name"] for column in inspector.get_columns(table)}
            for column, sql_type in columns.items():
                if column not in existing:
                    with db.engine.begin() as connection:
                        connection.exec_driver_sql(f"ALTER TABLE {table} ADD COLUMN {column} {sql_type}")
        if db.session.get(Clinic, "MEDI001") is None:
            clinic = Clinic(clinic_id="MEDI001", clinic_name="MediCare Clinic")
            clinic.set_password("clinic@123")
            db.session.add(clinic); db.session.commit()
    return app
