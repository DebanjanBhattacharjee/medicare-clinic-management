# MediCare — Clinic & Pharmacy Management Prototype

A college-level Flask prototype for a small clinic and pharmacy. It includes
clinic-ID login, dashboard, medicine inventory, low-stock/expiry alerts,
sales, printable/downloadable PDF receipts, dummy QR payment simulation,
admin-created doctor appointment and vaccination records, per-service billing, downloadable PDF bills with payment QR codes, simulated payment review, appointment/vaccination status management, staff fee records and notifications.

## Default login
- Clinic ID: `MEDI001`
- Password: `clinic@123`

The clinic ID is the database primary key and the only login identifier.
Passwords are stored as hashes. Change the default password in Account Settings.

## Run locally (VS Code / Windows PowerShell)
```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python run.py
```
Open http://127.0.0.1:5000

If PowerShell blocks activation:
```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.venv\Scripts\Activate.ps1
```

## Deploy on Render
1. Push the project folder to a GitHub repository.
2. In Render, select **New > Blueprint** and connect the repository.
3. Render reads `render.yaml` and provisions a web service plus PostgreSQL database.
4. Set `APP_BASE_URL` to the deployed HTTPS URL, e.g. `https://medicare-clinic.onrender.com`.
5. Deploy, then sign in with the default credentials and change the password.

Render's normal web-service filesystem is ephemeral, so the deployment blueprint
uses PostgreSQL rather than SQLite for persistent data. Review current Render
pricing and database retention limits before deployment; plan availability changes.

## Dummy QR / payment simulation
This project deliberately has **no real payment gateway**. The QR code opens a
MediCare demo payment page. The user can submit a simulated payment confirmation;
the admin receives an in-app notification and can approve/reject it in Sales.
This does not transfer money or verify a real bank transaction.

Receipts can be opened in the app, printed, or downloaded as PDF.

## Appointment and vaccination workflow
- Patients can submit doctor requests with a selected department, date, time window and optional reason.
- Patients can submit vaccination requests with vaccine name, dose and preferred date.
- Clinic staff can approve, reject or mark either request as completed from the matching admin section.
- Each status change creates an in-app notification. Existing SQLite/PostgreSQL databases receive the new optional fields automatically at startup; existing clinic data is retained.

## Prototype limitations
This is an educational prototype, not a production clinic or medical-record
system. Before real deployment, add stronger access controls, audit logs,
backups, rate limiting, secure cookie settings, privacy controls and proper
payment-provider integration if needed. Avoid entering real patient medical data.


## Clinic-created appointment and vaccination billing workflow
1. Sign in to the clinic dashboard.
2. Open **Appointments** or **Vaccinations**, then choose **New**. These buttons open the clinic-side entry form (not the public request form).
3. Enter patient details, service/date and fee, then save. MediCare opens the generated bill page automatically.
4. Download the PDF bill containing the payment QR, or share the QR / payment page link with the patient.
5. The QR opens a demo-only payment confirmation page. The patient submits a simulated reference; the clinic reviews and approves/rejects it from the bill page. No actual money is collected.
6. Use Edit/Delete on the list pages to maintain records. Appointment and vaccination records, inventory, staff and sales have edit/delete actions.
