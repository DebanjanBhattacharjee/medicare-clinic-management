import io, uuid
from datetime import date, timedelta
from functools import wraps
from flask import Blueprint, render_template, request, redirect, url_for, flash, current_app, send_file, abort
from flask_login import login_user, logout_user, login_required, current_user
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader
from .extensions import db
from .models import Clinic, Medicine, Sale, SaleItem, Notification, Appointment, Vaccination, Staff

main = Blueprint("main", __name__)
def notify(title, message): db.session.add(Notification(title=title, message=message))
def base_url(): return current_app.config.get("APP_BASE_URL", "").rstrip("/") or request.url_root.rstrip("/")
def qr_buffer(data):
    import qrcode
    img = qrcode.make(data); out = io.BytesIO(); img.save(out, format="PNG"); out.seek(0); return out

@main.get("/health")
def health(): return {"status": "ok"}

@main.route("/", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated: return redirect(url_for("main.dashboard"))
    if request.method == "POST":
        clinic_id = request.form.get("clinic_id", "").strip().upper()
        clinic = db.session.get(Clinic, clinic_id)
        if clinic and clinic.check_password(request.form.get("password", "")):
            login_user(clinic); return redirect(url_for("main.dashboard"))
        flash("Invalid Clinic ID or password.", "danger")
    return render_template("login.html")

@main.post("/logout")
@login_required
def logout():
    logout_user(); return redirect(url_for("main.login"))

@main.route("/settings", methods=["GET", "POST"])
@login_required
def settings():
    if request.method == "POST":
        if not current_user.check_password(request.form.get("current_password", "")):
            flash("Current password is incorrect.", "danger")
        elif len(request.form.get("new_password", "")) < 8:
            flash("New password must be at least 8 characters.", "warning")
        else:
            current_user.set_password(request.form["new_password"]); db.session.commit()
            flash("Password updated.", "success"); return redirect(url_for("main.settings"))
    return render_template("settings.html")

@main.get("/dashboard")
@login_required
def dashboard():
    today = date.today()
    meds = Medicine.query.order_by(Medicine.name).all()
    low = [m for m in meds if m.low_stock]
    out_of_stock = [m for m in meds if m.quantity <= 0]
    expiring = [m for m in meds if m.expiring_soon]
    sales = Sale.query.order_by(Sale.created_at.desc()).limit(6).all()
    appointments = Appointment.query.order_by(Appointment.requested_date.asc()).all()
    vaccinations = Vaccination.query.order_by(Vaccination.preferred_date.asc()).all()
    upcoming_appointments = [a for a in appointments if a.requested_date >= today and a.status not in {"Rejected", "Completed"}]
    upcoming_vaccinations = [v for v in vaccinations if v.preferred_date >= today and v.status not in {"Rejected", "Completed"}]
    pending_appointments = sum(a.status == "New" for a in appointments)
    pending_vaccinations = sum(v.status == "New" for v in vaccinations)
    revenue_sales = db.session.query(db.func.coalesce(db.func.sum(Sale.total), 0)).filter_by(status="Paid").scalar() or 0
    revenue_appointments = db.session.query(db.func.coalesce(db.func.sum(Appointment.fee), 0)).filter_by(payment_status="Paid").scalar() or 0
    revenue_vaccinations = db.session.query(db.func.coalesce(db.func.sum(Vaccination.fee), 0)).filter_by(payment_status="Paid").scalar() or 0
    pending_payments = (Sale.query.filter(Sale.status.in_(["Pending", "Confirmation submitted"])).count()
        + Appointment.query.filter(Appointment.payment_status.in_(["Unpaid", "Confirmation submitted"])).count()
        + Vaccination.query.filter(Vaccination.payment_status.in_(["Unpaid", "Confirmation submitted"])).count())
    notifications = Notification.query.order_by(Notification.created_at.desc()).limit(5).all()
    members = Staff.query.order_by(Staff.name).all()
    return render_template("dashboard.html", medicines=meds, low=low, out_of_stock=out_of_stock,
        expiring=expiring, sales=sales, appointments=appointments, vaccinations=vaccinations,
        upcoming_appointments=upcoming_appointments[:5], upcoming_vaccinations=upcoming_vaccinations[:5],
        upcoming_appointments_count=len(upcoming_appointments), upcoming_vaccinations_count=len(upcoming_vaccinations),
        pending_appointments=pending_appointments, pending_vaccinations=pending_vaccinations,
        revenue=revenue_sales + revenue_appointments + revenue_vaccinations, pending=pending_payments,
        notifications=notifications, members=members, total_units=sum(m.quantity for m in meds), today=today)

@main.route("/inventory", methods=["GET", "POST"])
@login_required
def inventory():
    if request.method == "POST":
        try:
            expiry = date.fromisoformat(request.form["expiry_date"]) if request.form.get("expiry_date") else None
            db.session.add(Medicine(name=request.form["name"].strip(), category=request.form.get("category","General"),
                batch_no=request.form.get("batch_no",""), quantity=int(request.form.get("quantity",0)),
                reorder_level=int(request.form.get("reorder_level",10)), unit_price=float(request.form.get("unit_price",0)),
                expiry_date=expiry))
            db.session.commit(); flash("Medicine added.", "success")
        except (ValueError, KeyError):
            db.session.rollback(); flash("Check the medicine details.", "danger")
        return redirect(url_for("main.inventory"))
    return render_template("inventory.html", medicines=Medicine.query.order_by(Medicine.name).all())


@main.route("/inventory/<int:item_id>/edit", methods=["GET", "POST"])
@login_required
def edit_medicine(item_id):
    item = db.get_or_404(Medicine, item_id)
    if request.method == "POST":
        try:
            item.name=request.form["name"].strip(); item.category=request.form.get("category","General")
            item.batch_no=request.form.get("batch_no",""); item.quantity=int(request.form["quantity"])
            item.reorder_level=int(request.form.get("reorder_level",10)); item.unit_price=float(request.form["unit_price"])
            item.expiry_date=date.fromisoformat(request.form["expiry_date"]) if request.form.get("expiry_date") else None
            if item.quantity < 0 or item.unit_price < 0: raise ValueError()
            db.session.commit(); flash("Medicine updated.", "success"); return redirect(url_for("main.inventory"))
        except (ValueError, KeyError): db.session.rollback(); flash("Check the medicine details.", "danger")
    return render_template("edit_medicine.html", item=item)

@main.post("/inventory/<int:item_id>/delete")
@login_required
def delete_medicine(item_id):
    db.session.delete(db.get_or_404(Medicine, item_id)); db.session.commit()
    flash("Medicine removed.", "success"); return redirect(url_for("main.inventory"))

@main.route("/sales/new", methods=["GET", "POST"])
@login_required
def new_sale():
    meds = Medicine.query.filter(Medicine.quantity > 0).order_by(Medicine.name).all()
    if request.method == "POST":
        try:
            names, quantities = request.form.getlist("item_name[]"), request.form.getlist("quantity[]")
            if not names: raise ValueError("Add at least one item.")
            sale = Sale(receipt_no="MC-" + uuid.uuid4().hex[:8].upper(),
                        customer_name=request.form.get("customer_name","").strip() or "Walk-in customer")
            db.session.add(sale); db.session.flush(); total = 0
            for name, raw_qty in zip(names, quantities):
                med = Medicine.query.filter_by(name=name).first(); qty = int(raw_qty)
                if not med or qty < 1 or med.quantity < qty: raise ValueError("Invalid item or insufficient stock.")
                med.quantity -= qty; total += qty * med.unit_price
                db.session.add(SaleItem(sale_id=sale.id, medicine_id=med.id, item_name=med.name,
                                        quantity=qty, unit_price=med.unit_price))
            sale.total = total; db.session.commit()
            return redirect(url_for("main.receipt", sale_id=sale.id))
        except (ValueError, TypeError) as exc:
            db.session.rollback(); flash(str(exc), "danger")
            return redirect(url_for("main.new_sale"))
    return render_template("new_sale.html", medicines=meds)

@main.get("/sales")
@login_required
def sales(): return render_template("sales.html", sales=Sale.query.order_by(Sale.created_at.desc()).all())


@main.route("/sales/<int:sale_id>/edit", methods=["GET", "POST"])
@login_required
def edit_sale(sale_id):
    sale=db.get_or_404(Sale,sale_id)
    if request.method == "POST":
        sale.customer_name=request.form.get("customer_name", "").strip() or "Walk-in customer"
        db.session.commit(); flash("Sale record updated.", "success"); return redirect(url_for("main.sales"))
    return render_template("edit_sale.html", sale=sale)

@main.post("/sales/<int:sale_id>/delete")
@login_required
def delete_sale(sale_id):
    sale=db.get_or_404(Sale,sale_id)
    for line in sale.items:
        if line.medicine_id:
            medicine=db.session.get(Medicine,line.medicine_id)
            if medicine: medicine.quantity += line.quantity
        db.session.delete(line)
    db.session.delete(sale); db.session.commit()
    flash("Sale deleted and stock quantities restored.", "success"); return redirect(url_for("main.sales"))

@main.get("/receipt/<int:sale_id>")
@login_required
def receipt(sale_id):
    sale = db.get_or_404(Sale, sale_id)
    pay_url = base_url() + url_for("main.demo_payment", receipt_no=sale.receipt_no)
    return render_template("receipt.html", sale=sale, pay_url=pay_url)

@main.get("/receipt/<int:sale_id>/qr.png")
@login_required
def receipt_qr(sale_id):
    sale = db.get_or_404(Sale, sale_id)
    url = base_url() + url_for("main.demo_payment", receipt_no=sale.receipt_no)
    return send_file(qr_buffer(url), mimetype="image/png", download_name=f"{sale.receipt_no}-QR.png")

@main.get("/receipt/<int:sale_id>/download")
@login_required
def download_receipt(sale_id):
    sale = db.get_or_404(Sale, sale_id)
    out = io.BytesIO(); pdf = canvas.Canvas(out, pagesize=A4)
    pdf.setTitle(f"MediCare receipt {sale.receipt_no}")
    pdf.setFont("Helvetica-Bold", 20); pdf.drawString(48, 790, "MediCare")
    pdf.setFont("Helvetica", 10); pdf.drawString(48, 772, "CLINIC & PHARMACY")
    pdf.drawString(48, 738, f"Receipt: {sale.receipt_no}")
    pdf.drawString(48, 722, f"Customer: {sale.customer_name}")
    pdf.drawString(48, 706, f"Date: {sale.created_at.strftime('%d %b %Y %I:%M %p')}")
    y = 660; pdf.setFont("Helvetica-Bold", 10)
    pdf.drawString(48,y,"Item"); pdf.drawString(310,y,"Qty"); pdf.drawString(365,y,"Unit price"); pdf.drawString(470,y,"Amount")
    y -= 18; pdf.setFont("Helvetica", 10)
    for item in sale.items:
        pdf.drawString(48,y,item.item_name[:38]); pdf.drawString(310,y,str(item.quantity))
        pdf.drawString(365,y,f"Rs. {item.unit_price:.2f}")
        pdf.drawString(470,y,f"Rs. {item.quantity*item.unit_price:.2f}"); y -= 18
        if y < 100: pdf.showPage(); y = 780
    y -= 12; pdf.setFont("Helvetica-Bold", 13); pdf.drawString(365,y,f"Total: Rs. {sale.total:.2f}")
    pdf.setFont("Helvetica", 9); pdf.drawString(48,65,f"Payment status: {sale.status}")
    pdf.drawString(48,48,"Prototype receipt — QR payment is simulated; no money is collected.")
    pdf.save(); out.seek(0)
    return send_file(out, mimetype="application/pdf", as_attachment=True, download_name=f"{sale.receipt_no}.pdf")

@main.route("/demo-pay/<receipt_no>", methods=["GET", "POST"])
def demo_payment(receipt_no):
    sale = Sale.query.filter_by(receipt_no=receipt_no).first_or_404()
    if request.method == "POST":
        sale.payment_reference = request.form.get("reference","DEMO-"+uuid.uuid4().hex[:6].upper())
        sale.status = "Confirmation submitted"
        notify("Demo payment confirmation", f"{sale.receipt_no}: customer submitted a simulated payment confirmation.")
        db.session.commit()
        flash("Demo confirmation submitted. The clinic admin can review it.", "success")
        return render_template("demo_payment.html", sale=sale, submitted=True)
    return render_template("demo_payment.html", sale=sale, submitted=False)

@main.post("/sales/<int:sale_id>/review")
@login_required
def review_payment(sale_id):
    sale = db.get_or_404(Sale, sale_id)
    if request.form.get("action") == "approve":
        sale.status = "Paid"; notify("Demo payment approved", f"{sale.receipt_no} was marked paid by the clinic admin.")
    else:
        sale.status = "Rejected"; notify("Demo payment rejected", f"{sale.receipt_no} was rejected by the clinic admin.")
    db.session.commit(); flash("Receipt status updated.", "success")
    return redirect(url_for("main.sales"))

@main.get("/appointments")
@login_required
def appointments(): return render_template("appointments.html", appointments=Appointment.query.order_by(Appointment.created_at.desc()).all())

@main.post("/appointments/<int:appointment_id>/status")
@login_required
def update_appointment_status(appointment_id):
    item = db.get_or_404(Appointment, appointment_id)
    status = request.form.get("status")
    if status not in {"Approved", "Rejected", "Completed"}:
        abort(400)
    item.status = status
    notify("Appointment updated", f"{item.patient_name}'s appointment was marked {status.lower()}.")
    db.session.commit()
    flash("Appointment status updated.", "success")
    return redirect(url_for("main.appointments"))

@main.route("/appointments/new", methods=["GET", "POST"])
@main.route("/appointments/<int:appointment_id>/edit", methods=["GET", "POST"])
@login_required
def appointment_form(appointment_id=None):
    item = db.get_or_404(Appointment, appointment_id) if appointment_id else None
    if request.method == "POST":
        try:
            data = dict(patient_name=request.form["patient_name"].strip(), phone=request.form["phone"].strip(),
                requested_date=date.fromisoformat(request.form["requested_date"]),
                doctor_name=request.form.get("doctor_name", "General Physician"),
                preferred_time=request.form.get("preferred_time", "Any available time"),
                reason=request.form.get("reason", "").strip(), fee=float(request.form.get("fee", 0)))
            if data["fee"] < 0 or not data["patient_name"] or not data["phone"]: raise ValueError()
            if item:
                if round(float(item.fee or 0), 2) != round(data["fee"], 2):
                    item.payment_status = "Unpaid"; item.payment_reference = ""
                for key, value in data.items(): setattr(item, key, value)
            else:
                item = Appointment(**data); db.session.add(item); db.session.flush()
                notify("Doctor appointment created", f"Appointment for {item.patient_name} was created. Bill #{item.id} is ready.")
            db.session.commit()
            return redirect(url_for("main.service_bill", kind="doctor", record_id=item.id))
        except (ValueError, KeyError):
            db.session.rollback(); flash("Please check the form details and fee amount.", "danger")
    return render_template("appointment_form.html", item=item)

@main.post("/appointments/<int:appointment_id>/delete")
@login_required
def delete_appointment(appointment_id):
    item = db.get_or_404(Appointment, appointment_id); db.session.delete(item); db.session.commit()
    flash("Appointment deleted.", "success"); return redirect(url_for("main.appointments"))

@main.route("/vaccinations/new", methods=["GET", "POST"])
@main.route("/vaccinations/<int:vaccination_id>/edit", methods=["GET", "POST"])
@login_required
def vaccination_form(vaccination_id=None):
    item = db.get_or_404(Vaccination, vaccination_id) if vaccination_id else None
    if request.method == "POST":
        try:
            data = dict(patient_name=request.form["patient_name"].strip(), phone=request.form["phone"].strip(),
                vaccine_name=request.form["vaccine_name"].strip(), dose=request.form.get("dose", "First dose"),
                preferred_date=date.fromisoformat(request.form["preferred_date"]), fee=float(request.form.get("fee", 0)))
            if data["fee"] < 0 or not data["patient_name"] or not data["phone"] or not data["vaccine_name"]: raise ValueError()
            if item:
                if round(float(item.fee or 0), 2) != round(data["fee"], 2):
                    item.payment_status = "Unpaid"; item.payment_reference = ""
                for key, value in data.items(): setattr(item, key, value)
            else:
                item = Vaccination(**data); db.session.add(item); db.session.flush()
                notify("Vaccination application created", f"{item.patient_name} — {item.vaccine_name}. Bill #{item.id} is ready.")
            db.session.commit()
            return redirect(url_for("main.service_bill", kind="vaccine", record_id=item.id))
        except (ValueError, KeyError):
            db.session.rollback(); flash("Please check the form details and fee amount.", "danger")
    return render_template("vaccination_form.html", item=item)

@main.post("/vaccinations/<int:vaccination_id>/delete")
@login_required
def delete_vaccination(vaccination_id):
    item = db.get_or_404(Vaccination, vaccination_id); db.session.delete(item); db.session.commit()
    flash("Vaccination request deleted.", "success"); return redirect(url_for("main.vaccinations"))

def service_record(kind, record_id):
    if kind == "doctor": return db.get_or_404(Appointment, record_id)
    if kind == "vaccine": return db.get_or_404(Vaccination, record_id)
    abort(404)

def service_pay_url(kind, item):
    return base_url() + url_for("main.service_payment", kind=kind, record_id=item.id)

@main.get("/service/<kind>/<int:record_id>/bill")
@login_required
def service_bill(kind, record_id):
    item = service_record(kind, record_id)
    return render_template("service_bill.html", item=item, kind=kind, pay_url=service_pay_url(kind, item))

@main.get("/service/<kind>/<int:record_id>/qr.png")
@login_required
def service_qr(kind, record_id):
    item = service_record(kind, record_id)
    return send_file(qr_buffer(service_pay_url(kind, item)), mimetype="image/png", download_name=f"MediCare-{kind}-{item.id}-QR.png")

@main.get("/service/<kind>/<int:record_id>/download")
@login_required
def service_bill_download(kind, record_id):
    item = service_record(kind, record_id); out = io.BytesIO(); pdf = canvas.Canvas(out, pagesize=A4)
    title = "Doctor appointment" if kind == "doctor" else "Vaccination"
    pdf.setTitle(f"MediCare {title} bill #{item.id}")
    pdf.setFont("Helvetica-Bold", 21); pdf.drawString(48, 790, "MediCare")
    pdf.setFont("Helvetica", 10); pdf.drawString(48, 773, "CLINIC & PHARMACY")
    pdf.setFont("Helvetica-Bold", 15); pdf.drawString(48, 735, f"{title} bill #{item.id}")
    pdf.setFont("Helvetica", 11)
    details = [("Patient", item.patient_name), ("Phone", item.phone),
        ("Service", (item.doctor_name or "General Physician") if kind == "doctor" else f"{item.vaccine_name} ({item.dose or 'Dose not specified'})"),
        ("Date", (item.requested_date if kind == "doctor" else item.preferred_date).strftime("%d %b %Y")),
        ("Time", item.preferred_time or "To be confirmed") if kind == "doctor" else ("Application", "Vaccination"),
        ("Status", item.status), ("Payment", item.payment_status)]
    y=700
    for label, value in details:
        pdf.setFont("Helvetica-Bold", 10); pdf.drawString(52,y,label)
        pdf.setFont("Helvetica", 10); pdf.drawString(170,y,str(value)[:75]); y-=25
    pdf.setFont("Helvetica-Bold", 14); pdf.drawString(52,y-8,f"Total payable: Rs. {item.fee:.2f}")
    qr=qr_buffer(service_pay_url(kind,item)); pdf.drawImage(ImageReader(qr), 390, 455, width=145, height=145)
    pdf.setFont("Helvetica", 9); pdf.drawString(390,440,"Scan to open demo payment")
    pdf.drawString(48,75,"Prototype bill. QR payment is simulated; no real money is collected.")
    pdf.save(); out.seek(0)
    return send_file(out, mimetype="application/pdf", as_attachment=True, download_name=f"MediCare-{kind}-bill-{item.id}.pdf")

@main.route("/service-pay/<kind>/<int:record_id>", methods=["GET", "POST"])
def service_payment(kind, record_id):
    item = service_record(kind, record_id)
    if request.method == "POST" and item.payment_status != "Paid":
        item.payment_reference = request.form.get("reference", "DEMO-" + uuid.uuid4().hex[:8].upper())
        item.payment_status = "Confirmation submitted"
        notify("Service payment confirmation", f"{item.patient_name} submitted a demo payment confirmation for {kind} #{item.id}.")
        db.session.commit()
        return render_template("service_payment.html", item=item, kind=kind, submitted=True)
    return render_template("service_payment.html", item=item, kind=kind, submitted=False)

@main.post("/service/<kind>/<int:record_id>/payment-review")
@login_required
def service_payment_review(kind, record_id):
    item = service_record(kind, record_id); action=request.form.get("action")
    if action not in {"approve", "reject"}: abort(400)
    item.payment_status = "Paid" if action == "approve" else "Rejected"
    notify("Service payment reviewed", f"{kind.title()} bill #{item.id} payment was {item.payment_status.lower()}.")
    db.session.commit(); flash("Payment status updated.", "success")
    return redirect(url_for("main.service_bill", kind=kind, record_id=item.id))

@main.route("/book-appointment", methods=["GET", "POST"])
def book_appointment():
    if request.method == "POST":
        try:
            a = Appointment(patient_name=request.form["patient_name"].strip(), phone=request.form["phone"].strip(),
                requested_date=date.fromisoformat(request.form["requested_date"]), reason=request.form.get("reason",""),
                doctor_name=request.form.get("doctor_name", "General Physician"),
                preferred_time=request.form.get("preferred_time", "Any available time"))
            db.session.add(a); notify("New appointment request", f"Appointment request from {a.patient_name}.")
            db.session.commit(); flash("Appointment request submitted.", "success")
            return redirect(url_for("main.book_appointment"))
        except (ValueError, KeyError): flash("Please enter valid details.", "danger")
    return render_template("public_form.html", form_type="appointment")

@main.get("/vaccinations")
@login_required
def vaccinations(): return render_template("vaccinations.html", requests=Vaccination.query.order_by(Vaccination.created_at.desc()).all())

@main.post("/vaccinations/<int:vaccination_id>/status")
@login_required
def update_vaccination_status(vaccination_id):
    item = db.get_or_404(Vaccination, vaccination_id)
    status = request.form.get("status")
    if status not in {"Approved", "Rejected", "Completed"}:
        abort(400)
    item.status = status
    notify("Vaccination request updated", f"{item.patient_name}'s {item.vaccine_name} request was marked {status.lower()}.")
    db.session.commit()
    flash("Vaccination request status updated.", "success")
    return redirect(url_for("main.vaccinations"))

@main.route("/book-vaccination", methods=["GET", "POST"])
def book_vaccination():
    if request.method == "POST":
        try:
            v = Vaccination(patient_name=request.form["patient_name"].strip(), phone=request.form["phone"].strip(),
                vaccine_name=request.form["vaccine_name"].strip(), preferred_date=date.fromisoformat(request.form["preferred_date"]),
                dose=request.form.get("dose", "First dose"))
            db.session.add(v); notify("New vaccination request", f"{v.patient_name} requested {v.vaccine_name}.")
            db.session.commit(); flash("Vaccination request submitted.", "success")
            return redirect(url_for("main.book_vaccination"))
        except (ValueError, KeyError): flash("Please enter valid details.", "danger")
    return render_template("public_form.html", form_type="vaccination")

@main.route("/staff", methods=["GET", "POST"])
@login_required
def staff():
    if request.method == "POST":
        try:
            db.session.add(Staff(name=request.form["name"].strip(), role=request.form["role"].strip(),
                monthly_fee=float(request.form.get("monthly_fee",0)), phone=request.form.get("phone","")))
            db.session.commit(); flash("Staff member added.", "success")
        except ValueError: flash("Enter a valid fee.", "danger")
        return redirect(url_for("main.staff"))
    return render_template("staff.html", members=Staff.query.order_by(Staff.name).all())


@main.route("/staff/<int:staff_id>/edit", methods=["GET", "POST"])
@login_required
def edit_staff(staff_id):
    item=db.get_or_404(Staff, staff_id)
    if request.method == "POST":
        try:
            item.name=request.form["name"].strip(); item.role=request.form["role"].strip()
            item.monthly_fee=float(request.form.get("monthly_fee",0)); item.phone=request.form.get("phone","")
            if item.monthly_fee < 0: raise ValueError()
            db.session.commit(); flash("Staff record updated.", "success"); return redirect(url_for("main.staff"))
        except (ValueError, KeyError): db.session.rollback(); flash("Check the staff details.", "danger")
    return render_template("edit_staff.html", item=item)

@main.post("/staff/<int:staff_id>/delete")
@login_required
def delete_staff(staff_id):
    db.session.delete(db.get_or_404(Staff,staff_id)); db.session.commit()
    flash("Staff record deleted.", "success"); return redirect(url_for("main.staff"))

@main.get("/notifications")
@login_required
def notifications():
    items = Notification.query.order_by(Notification.created_at.desc()).all()
    for n in items: n.is_read = True
    db.session.commit()
    return render_template("notifications.html", notifications=items)
