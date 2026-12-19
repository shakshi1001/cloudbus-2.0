import os, sqlite3, uuid, io, base64
from datetime import datetime, date
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, g
from werkzeug.security import generate_password_hash, check_password_hash
import qrcode

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "replace-this-secret-before-deployment")
DB_PATH = os.environ.get("DATABASE_PATH", os.path.join(app.root_path, "cloudbus_v2.db"))

def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys=ON")
    return g.db

@app.teardown_appcontext
def close_db(_):
    conn = g.pop("db", None)
    if conn: conn.close()

def init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys=ON")
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS users(
      id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, email TEXT NOT NULL UNIQUE,
      password_hash TEXT NOT NULL, phone TEXT DEFAULT '', created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS routes(
      id INTEGER PRIMARY KEY AUTOINCREMENT, origin TEXT NOT NULL, destination TEXT NOT NULL,
      bus_type TEXT NOT NULL, fare REAL NOT NULL, total_seats INTEGER NOT NULL DEFAULT 40,
      duration TEXT DEFAULT '3h 30m', departure TEXT DEFAULT '08:00 AM', active INTEGER NOT NULL DEFAULT 1
    );
    CREATE TABLE IF NOT EXISTS bookings(
      id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT NOT NULL UNIQUE, user_id INTEGER NOT NULL,
      route_id INTEGER NOT NULL, travel_date TEXT NOT NULL, passenger_name TEXT NOT NULL,
      passenger_age INTEGER NOT NULL, seats TEXT NOT NULL, total_seats INTEGER NOT NULL,
      base_amount REAL NOT NULL, discount REAL NOT NULL DEFAULT 0, total_amount REAL NOT NULL,
      coupon TEXT DEFAULT '', payment_status TEXT NOT NULL DEFAULT 'PENDING',
      booking_status TEXT NOT NULL DEFAULT 'CONFIRMED', created_at TEXT NOT NULL,
      FOREIGN KEY(user_id) REFERENCES users(id), FOREIGN KEY(route_id) REFERENCES routes(id)
    );
    CREATE TABLE IF NOT EXISTS coupons(
      id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT NOT NULL UNIQUE,
      discount_percent INTEGER NOT NULL, max_discount REAL NOT NULL, active INTEGER NOT NULL DEFAULT 1
    );
    """)
    if conn.execute("SELECT COUNT(*) FROM routes").fetchone()[0] == 0:
        conn.executemany("""INSERT INTO routes(origin,destination,bus_type,fare,total_seats,duration,departure)
        VALUES(?,?,?,?,?,?,?)""", [
            ("Jamshedpur","Ranchi","AC Seater",280,40,"3h 30m","07:30 AM"),
            ("Jamshedpur","Chaibasa","Non-AC Seater",90,32,"1h 20m","09:00 AM"),
            ("Jamshedpur","Dhanbad","AC Seater",420,40,"5h 15m","06:45 AM"),
            ("Ranchi","Jamshedpur","AC Seater",280,40,"3h 30m","02:00 PM"),
            ("Jamshedpur","Kolkata","Sleeper",650,36,"6h 45m","10:00 PM"),
            ("Chaibasa","Jamshedpur","Non-AC Seater",90,32,"1h 20m","05:00 PM")
        ])
    if conn.execute("SELECT COUNT(*) FROM coupons").fetchone()[0] == 0:
        conn.executemany("INSERT INTO coupons(code,discount_percent,max_discount) VALUES(?,?,?)",
                         [("CLOUD10",10,100),("FIRST20",20,150),("RIDE50",5,50)])
    if not conn.execute("SELECT id FROM users WHERE email='admin@cloudbus.demo'").fetchone():
        conn.execute("INSERT INTO users(name,email,password_hash,phone,created_at) VALUES(?,?,?,?,?)",
          ("CloudBus Admin","admin@cloudbus.demo",generate_password_hash("Admin@123"),"9000000000",datetime.now().isoformat(timespec="seconds")))
    conn.commit(); conn.close()

def login_required(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        if not session.get("user_id"):
            flash("Please log in to continue.", "warning"); return redirect(url_for("login"))
        return fn(*a, **kw)
    return wrapper

def admin_required(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        if not session.get("is_admin"):
            flash("Admin access required.", "danger"); return redirect(url_for("home"))
        return fn(*a, **kw)
    return wrapper

@app.context_processor
def common():
    return {"logged_name":session.get("name"),"is_admin":session.get("is_admin",False)}

def seats_sold(route_id, travel_date):
    rows = get_db().execute("""SELECT seats FROM bookings WHERE route_id=? AND travel_date=?
       AND booking_status='CONFIRMED'""",(route_id,travel_date)).fetchall()
    used=set()
    for row in rows:
        used.update(x for x in row["seats"].split(",") if x)
    return used

@app.route("/")
def home():
    routes=get_db().execute("SELECT * FROM routes WHERE active=1 ORDER BY id").fetchall()
    return render_template("home.html",routes=routes,today=date.today().isoformat())

@app.route("/register",methods=["GET","POST"])
def register():
    if request.method=="POST":
        name=request.form.get("name","").strip(); email=request.form.get("email","").strip().lower()
        password=request.form.get("password",""); phone=request.form.get("phone","").strip()
        if not name or not email or len(password)<6:
            flash("Enter your name, email and a password of at least 6 characters.","danger")
        else:
            try:
                get_db().execute("INSERT INTO users(name,email,password_hash,phone,created_at) VALUES(?,?,?,?,?)",
                  (name,email,generate_password_hash(password),phone,datetime.now().isoformat(timespec="seconds")))
                get_db().commit(); flash("Account created. Please log in.","success"); return redirect(url_for("login"))
            except sqlite3.IntegrityError: flash("Email already registered.","danger")
    return render_template("auth.html",mode="register")

@app.route("/login",methods=["GET","POST"])
def login():
    if request.method=="POST":
        email=request.form.get("email","").strip().lower(); password=request.form.get("password","")
        user=get_db().execute("SELECT * FROM users WHERE email=?",(email,)).fetchone()
        if user and check_password_hash(user["password_hash"],password):
            session.clear(); session.update(user_id=user["id"],name=user["name"],email=user["email"],is_admin=(user["email"]=="admin@cloudbus.demo"))
            flash("Welcome to CloudBus.","success"); return redirect(url_for("admin") if session["is_admin"] else url_for("home"))
        flash("Incorrect email or password.","danger")
    return render_template("auth.html",mode="login")

@app.route("/logout")
def logout():
    session.clear(); flash("Logged out successfully.","info"); return redirect(url_for("home"))

@app.route("/profile",methods=["GET","POST"])
@login_required
def profile():
    user=get_db().execute("SELECT * FROM users WHERE id=?",(session["user_id"],)).fetchone()
    if request.method=="POST":
        name=request.form.get("name","").strip(); phone=request.form.get("phone","").strip()
        if not name: flash("Name cannot be empty.","danger")
        else:
            get_db().execute("UPDATE users SET name=?,phone=? WHERE id=?",(name,phone,session["user_id"]))
            get_db().commit(); session["name"]=name; flash("Profile updated.","success"); return redirect(url_for("profile"))
    return render_template("profile.html",user=user)

@app.route("/book/<int:route_id>",methods=["GET","POST"])
@login_required
def book(route_id):
    route=get_db().execute("SELECT * FROM routes WHERE id=? AND active=1",(route_id,)).fetchone()
    if not route: flash("Route unavailable.","danger"); return redirect(url_for("home"))
    travel_date=request.values.get("travel_date",date.today().isoformat())
    sold=seats_sold(route_id,travel_date)
    if request.method=="POST":
        passenger=request.form.get("passenger_name","").strip()
        try: age=int(request.form.get("passenger_age","0")); day=date.fromisoformat(travel_date)
        except ValueError: age=0; day=date.min
        selected=[s.strip() for s in request.form.get("selected_seats","").split(",") if s.strip()]
        if day<date.today() or not passenger or not 1<=age<=100 or not selected:
            flash("Enter valid passenger details and select at least one seat.","danger")
        elif len(selected)>5 or len(set(selected))!=len(selected):
            flash("Select between 1 and 5 unique seats.","danger")
        elif any(s not in [f"{r}{c}" for r in range(1,11) for c in ["A","B","C","D"]] for s in selected) or any((int(s[:-1])-1)*4 + ["A","B","C","D"].index(s[-1]) + 1 > route["total_seats"] for s in selected):
            flash("Invalid seat selection for this bus.","danger")
        elif len(sold.intersection(selected))>0:
            flash("One or more selected seats were just booked. Please select again.","danger")
        else:
            base=round(route["fare"]*len(selected),2); discount=0; coupon=request.form.get("coupon","").strip().upper()
            if coupon:
                cp=get_db().execute("SELECT * FROM coupons WHERE code=? AND active=1",(coupon,)).fetchone()
                if cp: discount=min(base*cp["discount_percent"]/100,cp["max_discount"])
                else: flash("Coupon not valid; booking continued without discount.","warning"); coupon=""
            total=round(base-discount,2); code="CB2-"+uuid.uuid4().hex[:8].upper()
            cur=get_db().execute("""INSERT INTO bookings(code,user_id,route_id,travel_date,passenger_name,passenger_age,seats,total_seats,base_amount,discount,total_amount,coupon,payment_status,created_at)
             VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",(code,session["user_id"],route_id,travel_date,passenger,age,",".join(selected),len(selected),base,discount,total,coupon,"PENDING",datetime.now().isoformat(timespec="seconds")))
            get_db().commit(); return redirect(url_for("payment",booking_id=cur.lastrowid))
    sold=seats_sold(route_id,travel_date)
    return render_template("book.html",route=route,travel_date=travel_date,sold=sorted(sold),today=date.today().isoformat())

@app.route("/coupon-check",methods=["POST"])
@login_required
def coupon_check():
    code=request.form.get("code","").strip().upper()
    cp=get_db().execute("SELECT * FROM coupons WHERE code=? AND active=1",(code,)).fetchone()
    if cp: return {"valid":True,"percent":cp["discount_percent"],"max_discount":cp["max_discount"]}
    return {"valid":False}

@app.route("/payment/<int:booking_id>",methods=["GET","POST"])
@login_required
def payment(booking_id):
    booking=get_db().execute("""SELECT b.*,r.origin,r.destination,r.bus_type,r.departure FROM bookings b
      JOIN routes r ON r.id=b.route_id WHERE b.id=? AND b.user_id=?""",(booking_id,session["user_id"])).fetchone()
    if not booking: flash("Booking not found.","danger"); return redirect(url_for("my_bookings"))
    if request.method=="POST" and booking["payment_status"]=="PENDING":
        # Academic demo only: no real money is collected.
        get_db().execute("UPDATE bookings SET payment_status='DEMO_PAID' WHERE id=?",(booking_id,))
        get_db().commit(); flash("Demo payment successful. No real money was charged.","success")
        return redirect(url_for("ticket",booking_id=booking_id))
    return render_template("payment.html",booking=booking)

@app.route("/ticket/<int:booking_id>")
@login_required
def ticket(booking_id):
    b=get_db().execute("""SELECT b.*,r.origin,r.destination,r.bus_type,r.departure,r.duration FROM bookings b
      JOIN routes r ON r.id=b.route_id WHERE b.id=? AND b.user_id=?""",(booking_id,session["user_id"])).fetchone()
    if not b: flash("Ticket not found.","danger"); return redirect(url_for("my_bookings"))
    payload=f"CloudBus Ticket: {b['code']} | {b['passenger_name']} | {b['origin']} to {b['destination']} | {b['travel_date']} | Seats {b['seats']} | Status {b['payment_status']}"
    qr=qrcode.QRCode(box_size=6,border=2); qr.add_data(payload); qr.make(fit=True)
    img=qr.make_image(fill_color="#d8ff8b",back_color="#101b1a")
    buf=io.BytesIO(); img.save(buf,format="PNG")
    qr_data="data:image/png;base64,"+base64.b64encode(buf.getvalue()).decode()
    return render_template("ticket.html",b=b,qr_data=qr_data)

@app.route("/my-bookings")
@login_required
def my_bookings():
    rows=get_db().execute("""SELECT b.*,r.origin,r.destination,r.bus_type FROM bookings b JOIN routes r ON r.id=b.route_id
      WHERE b.user_id=? ORDER BY b.id DESC""",(session["user_id"],)).fetchall()
    return render_template("bookings.html",rows=rows)

@app.route("/cancel/<int:booking_id>",methods=["POST"])
@login_required
def cancel(booking_id):
    b=get_db().execute("SELECT * FROM bookings WHERE id=? AND user_id=?",(booking_id,session["user_id"])).fetchone()
    if b and b["booking_status"]=="CONFIRMED" and b["travel_date"]>=date.today().isoformat():
        get_db().execute("UPDATE bookings SET booking_status='CANCELLED' WHERE id=?",(booking_id,)); get_db().commit()
        flash("Booking cancelled; seats are available again.","success")
    else: flash("This booking cannot be cancelled.","warning")
    return redirect(url_for("my_bookings"))

@app.route("/track/<int:booking_id>")
@login_required
def track(booking_id):
    b=get_db().execute("""SELECT b.*,r.origin,r.destination FROM bookings b JOIN routes r ON r.id=b.route_id
      WHERE b.id=? AND b.user_id=?""",(booking_id,session["user_id"])).fetchone()
    if not b: flash("Booking not found.","danger"); return redirect(url_for("my_bookings"))
    return render_template("track.html",b=b)

@app.route("/admin")
@login_required
@admin_required
def admin():
    conn=get_db()
    stats={"users":conn.execute("SELECT COUNT(*) FROM users").fetchone()[0],
      "bookings":conn.execute("SELECT COUNT(*) FROM bookings").fetchone()[0],
      "confirmed":conn.execute("SELECT COUNT(*) FROM bookings WHERE booking_status='CONFIRMED'").fetchone()[0],
      "revenue":conn.execute("SELECT COALESCE(SUM(total_amount),0) FROM bookings WHERE payment_status='DEMO_PAID' AND booking_status='CONFIRMED'").fetchone()[0]}
    bookings=conn.execute("""SELECT b.*,u.name,r.origin,r.destination FROM bookings b JOIN users u ON u.id=b.user_id
      JOIN routes r ON r.id=b.route_id ORDER BY b.id DESC LIMIT 30""").fetchall()
    routes=conn.execute("SELECT * FROM routes ORDER BY id").fetchall()
    chart=conn.execute("""SELECT travel_date AS label,COUNT(*) AS value FROM bookings
       WHERE booking_status='CONFIRMED' GROUP BY travel_date ORDER BY travel_date LIMIT 7""").fetchall()
    return render_template("admin.html",stats=stats,bookings=bookings,routes=routes,chart=[dict(x) for x in chart])

@app.route("/admin/routes",methods=["POST"])
@login_required
@admin_required
def add_route():
    origin=request.form.get("origin","").strip(); dest=request.form.get("destination","").strip()
    bus=request.form.get("bus_type","AC Seater")
    try: fare=float(request.form.get("fare","0")); seats=int(request.form.get("seats","40"))
    except ValueError: fare=0; seats=0
    if not origin or not dest or origin.lower()==dest.lower() or fare<=0 or not 1<=seats<=40:
        flash("Enter valid route details (1–40 seats).","danger")
    else:
        get_db().execute("INSERT INTO routes(origin,destination,bus_type,fare,total_seats) VALUES(?,?,?,?,?)",(origin,dest,bus,fare,seats))
        get_db().commit(); flash("Route added.","success")
    return redirect(url_for("admin"))

@app.route("/admin/route/<int:route_id>/toggle",methods=["POST"])
@login_required
@admin_required
def toggle_route(route_id):
    get_db().execute("UPDATE routes SET active=1-active WHERE id=?",(route_id,)); get_db().commit()
    flash("Route availability updated.","success"); return redirect(url_for("admin"))

@app.errorhandler(404)
def missing(_): return render_template("404.html"),404

if __name__=="__main__":
    init_db()
    app.run(host="0.0.0.0",port=int(os.environ.get("PORT",5000)),debug=os.environ.get("FLASK_DEBUG","1")=="1")
