# CloudBus 2.0 — Premium Dark Edition

A full-stack academic bus booking prototype using Python Flask, SQLite, HTML, CSS, Bootstrap and JavaScript.

## Included
- Premium dark responsive design.
- User registration/login and editable customer profile.
- Route search and filtering.
- Interactive 40-seat bus layout, selected/booked seat states.
- Server-side seat availability validation and 1–5 seat limit.
- Demo coupons: `CLOUD10`, `FIRST20`, `RIDE50`.
- Demo payment checkout (does not charge money).
- Unique booking reference and generated QR-code ticket.
- Print-friendly ticket.
- Booking history and cancellation.
- Simulated bus tracking animation (not real GPS).
- Admin dashboard, route management and Chart.js booking chart.
- Demo admin: `admin@cloudbus.demo` / `Admin@123`.

## Run on Windows / VS Code
1. Extract the ZIP.
2. Open the `cloudbus_2_0` folder in VS Code.
3. Open Terminal and run:
   ```powershell
   py -m venv .venv
   .venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   python app.py
   ```
4. Visit `http://127.0.0.1:5000`.

If PowerShell blocks activation, use:
```powershell
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe app.py
```

## Demo flow
1. Register a customer account.
2. Select a route, date and seats.
3. Enter passenger details and optionally apply a coupon.
4. Continue to the demo payment page and click the payment button.
5. View your QR ticket, print it, and open the tracking demo.
6. Visit My bookings, profile and cancellation.
7. Log out and sign in as admin to view analytics and manage routes.

## Notes / limitations
- Payment is simulated; no real card, UPI or bank details are collected.
- Tracking is an animated demo only; no GPS hardware, live API or actual ETA.
- QR code contains a text summary of the ticket; there is no conductor-side verification endpoint.
- SQLite is suitable for local learning, not simultaneous multi-server production workloads.
- This academic prototype does not yet implement CSRF protection, email/SMS, production payment integration, or real cloud autoscaling.

## Before public deployment
- Set a long random `SECRET_KEY` environment variable.
- Set `FLASK_DEBUG=0`.
- Add CSRF protection, rate limiting, HTTPS, secure admin roles and audit logging.
- Move to managed PostgreSQL and use transaction/locking strategy for concurrent seat booking.
- Integrate a payment provider in sandbox mode, then complete compliance/security checks before live payments.
- Use a real GPS/telematics provider before advertising live tracking.
- Configure cloud hosting, persistent storage, backups and monitoring.
