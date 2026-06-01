import sqlite3
from pathlib import Path
from uuid import uuid4

from flask import Flask, render_template, request, redirect, url_for, jsonify, session
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.secret_key = "change-this-secret-key"

DB_PATH = Path(__file__).resolve().parent / "cars.db"
UPLOAD_DIR = Path(__file__).resolve().parent / "static" / "uploads"
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp", "gif"}


# --- BAZA BILAN ISHLASH ---
def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with get_db_connection() as conn:
        # Bazada tavsif (description) ustuni borligini tekshiramiz
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS cars (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                model TEXT NOT NULL,
                narxi TEXT NOT NULL,
                image TEXT NOT NULL,
                tavsif TEXT DEFAULT '' 
            )
            """
        )
        conn.commit()


def fetch_all_cars():
    with get_db_connection() as conn:
        # Barcha ustunlarni (id, model, narxi, image, tavsif) olamiz
        rows = conn.execute("SELECT * FROM cars ORDER BY id").fetchall()
        return [dict(row) for row in rows]


def is_admin_logged_in():
    return session.get("is_admin") is True


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


# --- YO'NALISHLAR (ROUTES) ---

@app.route('/')
def home():
    return render_template('index.html')


@app.route('/admin')
def admin_redirect():
    if is_admin_logged_in():
        return redirect(url_for("admin_page"))
    return redirect(url_for("admin_login"))


@app.route('/admin/login', methods=['GET', 'POST'])
def admin_login():
    if request.method == 'POST':
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").strip()
        if username == "admin" and password == "12345":
            session["is_admin"] = True
            return redirect(url_for("admin_page"))
        return render_template("admin_login.html", error="Login yoki parol noto'g'ri.")
    return render_template("admin_login.html")


@app.route('/admin/panel')
def admin_page():
    if not is_admin_logged_in():
        return redirect(url_for("admin_login"))
    return render_template('admin.html', cars=fetch_all_cars())


@app.route('/admin/add', methods=['POST'])
def add_car():
    if not is_admin_logged_in():
        return redirect(url_for("admin_login"))

    model = request.form.get("model")
    narxi = request.form.get("narxi")
    tavsif = request.form.get("tavsif", "")  # Batafsil ma'lumotni olamiz

    uploaded_image = request.files.get("image_file")
    if not uploaded_image or uploaded_image.filename == "":
        return redirect(url_for("admin_page"))

    if allowed_file(uploaded_image.filename):
        original_name = secure_filename(uploaded_image.filename)
        extension = original_name.rsplit(".", 1)[1].lower()
        saved_name = f"{uuid4().hex}.{extension}"
        save_path = UPLOAD_DIR / saved_name
        uploaded_image.save(save_path)
        image_url = f"/static/uploads/{saved_name}"

        with get_db_connection() as conn:
            conn.execute(
                "INSERT INTO cars (model, narxi, image, tavsif) VALUES (?, ?, ?, ?)",
                (model, narxi, image_url, tavsif),
            )
            conn.commit()

    return redirect(url_for('admin_page'))


@app.route('/admin/delete/<int:car_id>', methods=['POST'])
def delete_car(car_id):
    if not is_admin_logged_in():
        return redirect(url_for("admin_login"))
    with get_db_connection() as conn:
        car = conn.execute("SELECT image FROM cars WHERE id = ?", (car_id,)).fetchone()
        if car:
            if car['image'].startswith('/static/uploads/'):
                image_path = Path(__file__).resolve().parent / car['image'].lstrip('/')
                if image_path.exists():
                    image_path.unlink()
            conn.execute("DELETE FROM cars WHERE id = ?", (car_id,))
            conn.commit()
    return redirect(url_for('admin_page'))


@app.route('/admin/edit/<int:car_id>', methods=['GET'])
def edit_car_page(car_id):
    if not is_admin_logged_in():
        return redirect(url_for("admin_login"))
    with get_db_connection() as conn:
        car = conn.execute("SELECT * FROM cars WHERE id = ?", (car_id,)).fetchone()
    if car is None:
        return "Mashina topilmadi", 404
    return render_template('edit_car.html', car=car)


@app.route('/admin/edit/<int:car_id>', methods=['POST'])
def edit_car_save(car_id):
    if not is_admin_logged_in():
        return redirect(url_for("admin_login"))

    model = request.form["model"]
    narxi = request.form["narxi"]
    tavsif = request.form.get("tavsif", "")  # Tahrirlangan tavsifni olamiz

    with get_db_connection() as conn:
        uploaded_image = request.files.get("image_file")

        # Agar yangi rasm yuklangan bo'lsa
        if uploaded_image and uploaded_image.filename != "" and allowed_file(uploaded_image.filename):
            original_name = secure_filename(uploaded_image.filename)
            extension = original_name.rsplit(".", 1)[1].lower()
            saved_name = f"{uuid4().hex}.{extension}"
            save_path = UPLOAD_DIR / saved_name
            uploaded_image.save(save_path)
            image_url = f"/static/uploads/{saved_name}"

            # Eski rasmni o'chirish
            old_car = conn.execute("SELECT image FROM cars WHERE id = ?", (car_id,)).fetchone()
            if old_car and old_car['image'].startswith('/static/uploads/'):
                old_path = Path(__file__).resolve().parent / old_car['image'].lstrip('/')
                if old_path.exists():
                    old_path.unlink()

            conn.execute("UPDATE cars SET model = ?, narxi = ?, image = ?, tavsif = ? WHERE id = ?",
                         (model, narxi, image_url, tavsif, car_id))
        else:
            # Rasm o'zgarmasa, faqat matnlarni yangilaymiz
            conn.execute("UPDATE cars SET model = ?, narxi = ?, tavsif = ? WHERE id = ?",
                         (model, narxi, tavsif, car_id))

        conn.commit()
    return redirect(url_for('admin_page'))


@app.route('/admin/logout')
def admin_logout():
    session.pop("is_admin", None)
    return redirect(url_for("home"))


@app.route('/api/cars')
def get_cars():
    return jsonify(fetch_all_cars())


# --- SERVERNI ISHGA TUSHIRISH ---
if __name__ == '__main__':
    init_db()
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    app.run(debug=True)