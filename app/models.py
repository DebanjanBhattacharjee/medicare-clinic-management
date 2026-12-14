from datetime import datetime, date, timedelta
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from .extensions import db, login_manager
class Clinic(UserMixin, db.Model):
    clinic_id = db.Column(db.String(32), primary_key=True)
    clinic_name = db.Column(db.String(140), nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    def get_id(self): return self.clinic_id
    def set_password(self, value): self.password_hash = generate_password_hash(value)
    def check_password(self, value): return check_password_hash(self.password_hash, value)
@login_manager.user_loader
def load_user(clinic_id): return db.session.get(Clinic, clinic_id)
class Medicine(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(140), nullable=False)
    category = db.Column(db.String(80), default="General")
    batch_no = db.Column(db.String(80), default="")
    quantity = db.Column(db.Integer, default=0)
    reorder_level = db.Column(db.Integer, default=10)
    unit_price = db.Column(db.Float, default=0)
    expiry_date = db.Column(db.Date, nullable=True)
    @property
    def low_stock(self): return self.quantity <= self.reorder_level
    @property
    def expiring_soon(self):
        return bool(self.expiry_date and date.today() <= self.expiry_date <= date.today() + timedelta(days=60))
class Sale(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    receipt_no = db.Column(db.String(40), unique=True, nullable=False)
    customer_name = db.Column(db.String(120), default="Walk-in customer")
    total = db.Column(db.Float, nullable=False, default=0)
    status = db.Column(db.String(40), default="Pending")
    payment_reference = db.Column(db.String(120), default="")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
class SaleItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    sale_id = db.Column(db.Integer, db.ForeignKey("sale.id"), nullable=False)
    medicine_id = db.Column(db.Integer, db.ForeignKey("medicine.id"), nullable=True)
    item_name = db.Column(db.String(140), nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    unit_price = db.Column(db.Float, nullable=False)
    sale = db.relationship("Sale", backref=db.backref("items", lazy=True))
class Notification(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(160), nullable=False)
    message = db.Column(db.String(500), nullable=False)
    is_read = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
class Appointment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    patient_name = db.Column(db.String(120), nullable=False)
    phone = db.Column(db.String(30), nullable=False)
    requested_date = db.Column(db.Date, nullable=False)
    reason = db.Column(db.String(300), default="")
    doctor_name = db.Column(db.String(120), nullable=True)
    preferred_time = db.Column(db.String(40), nullable=True)
    fee = db.Column(db.Float, default=0)
    payment_status = db.Column(db.String(40), default="Unpaid")
    payment_reference = db.Column(db.String(120), default="")
    status = db.Column(db.String(30), default="New")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
class Vaccination(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    patient_name = db.Column(db.String(120), nullable=False)
    phone = db.Column(db.String(30), nullable=False)
    vaccine_name = db.Column(db.String(120), nullable=False)
    preferred_date = db.Column(db.Date, nullable=False)
    dose = db.Column(db.String(60), nullable=True)
    fee = db.Column(db.Float, default=0)
    payment_status = db.Column(db.String(40), default="Unpaid")
    payment_reference = db.Column(db.String(120), default="")
    status = db.Column(db.String(30), default="New")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
class Staff(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    role = db.Column(db.String(80), nullable=False)
    monthly_fee = db.Column(db.Float, default=0)
    phone = db.Column(db.String(30), default="")
