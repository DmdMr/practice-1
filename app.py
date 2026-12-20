import os
import sqlite3
import uuid
from functools import wraps
from pathlib import Path
from urllib.parse import quote
from flask import (
    Flask,
    abort,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "shelter.db"
SCHEMA_PATH = BASE_DIR / "schema.sql"
UPLOAD_DIR = BASE_DIR / "static" / "uploads"
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}

RUSSIA_CITIES = [
    "Москва", "Санкт-Петербург", "Новосибирск", "Екатеринбург", "Казань",
    "Нижний Новгород", "Челябинск", "Самара", "Уфа", "Ростов-на-Дону",
    "Красноярск", "Воронеж", "Пермь", "Волгоград", "Краснодар",
    "Сочи", "Тюмень", "Владивосток",
]

SPECIES_CHOICES = [
    ("cat", "Кот / кошка"),
    ("dog", "Собака"),
    ("horse", "Лошадь / пони"),
    ("rabbit", "Кролик / грызун"),
    ("bird", "Птица"),
    ("other", "Другое (зоопарк / ферма)"),
]

REQUEST_STATUS_LABELS = {
    "new": "Новая",
    "review": "На рассмотрении",
    "closed": "Закрыта",
}

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-secret-change-me")
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024


def allowed_file(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def save_upload(file_storage) -> str:
    if not file_storage or not file_storage.filename:
        return ""
    if not allowed_file(file_storage.filename):
        raise ValueError("INVALID_EXT")
    ext = file_storage.filename.rsplit(".", 1)[1].lower()
    stem = secure_filename(file_storage.filename.rsplit(".", 1)[0]) or "photo"
    filename = f"{uuid.uuid4().hex}_{stem}.{ext}"
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    file_storage.save(UPLOAD_DIR / filename)
    return filename


def delete_upload(filename: str):
    if not filename:
        return
    path = UPLOAD_DIR / filename
    if path.exists():
        path.unlink()


def format_address(row) -> str:
    parts = [row["street"], row["house"]]
    if row["apartment"]:
        parts.append(f"кв./оф. {row['apartment']}")
    return ", ".join(p for p in parts if p)


def osm_search_url(row) -> str:
    query = f"{row['city']}, {row['street']}, {row['house']}"
    return f"https://www.openstreetmap.org/search?query={quote(query)}"


app.jinja_env.globals["format_address"] = format_address
app.jinja_env.globals["osm_search_url"] = osm_search_url
app.jinja_env.globals["REQUEST_STATUS_LABELS"] = REQUEST_STATUS_LABELS


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        g.db = conn
    return g.db


@app.teardown_appcontext
def close_db(error=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    with open(SCHEMA_PATH, "r", encoding="utf-8") as f:
        conn.executescript(f.read())

    # Мягкая миграция, если база уже существовала без колонки status
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(animals)")}
    if "status" not in cols:
        conn.execute("ALTER TABLE animals ADD COLUMN status TEXT NOT NULL DEFAULT 'available'")

    existing = conn.execute("SELECT id FROM users WHERE username = ?", ("admin",)).fetchone()
    if not existing:
        conn.execute(
            "INSERT INTO users (username, password_hash) VALUES (?, ?)",
            ("admin", generate_password_hash("admin123")),
        )

    count = conn.execute("SELECT COUNT(*) AS cnt FROM animals").fetchone()["cnt"]
    if count == 0:
        conn.executemany(
            """
            INSERT INTO animals (branch_id, species, species_label, name, age_months, gender, description, photo, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'available')
            """,
            [
                (1, "cat", "Кот / кошка", "Барсик", 18, "Мальчик", "Спокойный полосатый кот, привит, любит тёплые подоконники.", ""),
                (1, "dog", "Собака", "Рекс", 36, "Мальчик", "Добрый метис, знает базовые команды, обожает прогулки.", ""),
                (2, "cat", "Кот / кошка", "Луна", 9, "Девочка", "Игривая кошечка, отлично ладит с людьми.", ""),
                (3, "horse", "Лошадь / пони", "Зефир", 72, "Мерин", "Спокойный конь из конного двора, привык к детям.", ""),
                (4, "dog", "Собака", "Нора", 24, "Девочка", "Ласковая собака, отлично подойдёт в семью.", ""),
            ],
        )
    conn.commit()
    conn.close()


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("admin_logged_in"):
            flash("Войдите в аккаунт администратора.", "error")
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)

    return wrapped


def all_cities_list(db) -> list[str]:
    db_cities = [r["city"] for r in db.execute("SELECT DISTINCT city FROM branches")]
    return sorted(set(RUSSIA_CITIES + db_cities))


@app.route("/api/branches")
def api_branches():
    city = request.args.get("city", "").strip()
    db = get_db()
    if city:
        rows = db.execute(
            "SELECT id, name, city, street, house, apartment FROM branches WHERE city = ? ORDER BY name",
            (city,),
        ).fetchall()
    else:
        rows = db.execute(
            "SELECT id, name, city, street, house, apartment FROM branches ORDER BY city, name"
        ).fetchall()
    return jsonify([
        {"id": r["id"], "name": r["name"], "city": r["city"], "address": format_address(r)}
        for r in rows
    ])


@app.route("/")
def index():
    db = get_db()
    city = request.args.get("city", "").strip()
    branch_id = request.args.get("branch_id", "").strip()
    species = request.args.get("species", "").strip()

    cities = all_cities_list(db)
    branches = db.execute(
        "SELECT * FROM branches WHERE city = ? ORDER BY name" if city else "SELECT * FROM branches ORDER BY city, name",
        (city,) if city else (),
    ).fetchall()

    valid_ids = {str(b["id"]) for b in branches}
    if branch_id and branch_id not in valid_ids:
        branch_id = ""

    query = """
        SELECT a.*, b.name AS branch_name, b.city, b.street, b.house, b.apartment
        FROM animals a
        JOIN branches b ON a.branch_id = b.id
        WHERE a.status = 'available'
    """
    params = []
    if city:
        query += " AND b.city = ?"
        params.append(city)
    if branch_id.isdigit():
        query += " AND b.id = ?"
        params.append(int(branch_id))
    if species:
        query += " AND a.species = ?"
        params.append(species)
    query += " ORDER BY a.created_at DESC, a.id DESC"
    animals = db.execute(query, params).fetchall()

    species_options = db.execute(
        "SELECT DISTINCT species, species_label FROM animals WHERE status = 'available' ORDER BY species_label"
    ).fetchall()

    return render_template(
        "index.html",
        animals=animals, cities=cities, branches=branches, species_options=species_options,
        selected_city=city, selected_branch_id=branch_id, selected_species=species,
    )


@app.route("/animal/<int:animal_id>", methods=["GET", "POST"])
def animal_detail(animal_id: int):
    db = get_db()
    animal = db.execute(
        """
        SELECT a.*, b.id AS branch_id, b.name AS branch_name, b.city, b.street, b.house, b.apartment,
               b.phone, b.work_hours, b.photo AS branch_photo
        FROM animals a
        JOIN branches b ON a.branch_id = b.id
        WHERE a.id = ?
        """,
        (animal_id,),
    ).fetchone()
    if animal is None:
        abort(404)

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        phone = request.form.get("phone", "").strip()
        email = request.form.get("email", "").strip()
        preferred_contact = request.form.get("preferred_contact", "Телефон").strip()
        comment = request.form.get("comment", "").strip()

        if not full_name or not phone:
            flash("Укажите имя и номер телефона для заявки.", "error")
            return redirect(url_for("animal_detail", animal_id=animal_id))

        db.execute(
            """
            INSERT INTO adoption_requests (animal_id, full_name, phone, email, preferred_contact, comment)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (animal_id, full_name, phone, email, preferred_contact, comment),
        )
        db.commit()
        flash("Заявка отправлена! Администратор приюта свяжется с вами.", "success")
        return redirect(url_for("animal_detail", animal_id=animal_id))

    return render_template("animal.html", animal=animal)


@app.route("/branches")
def branches_list():
    db = get_db()
    city = request.args.get("city", "").strip()
    cities = all_cities_list(db)
    sql = """
        SELECT b.*, COUNT(CASE WHEN a.status = 'available' THEN a.id END) AS animal_count
        FROM branches b
        LEFT JOIN animals a ON a.branch_id = b.id
    """
    params = []
    if city:
        sql += " WHERE b.city = ?"
        params.append(city)
    sql += " GROUP BY b.id ORDER BY b.city, b.name"
    branches = db.execute(sql, params).fetchall()
    return render_template("branches.html", branches=branches, cities=cities, selected_city=city)


@app.route("/branch/<int:branch_id>")
def branch_detail(branch_id: int):
    db = get_db()
    branch = db.execute("SELECT * FROM branches WHERE id = ?", (branch_id,)).fetchone()
    if branch is None:
        abort(404)
    animals = db.execute(
        "SELECT * FROM animals WHERE branch_id = ? AND status = 'available' ORDER BY id DESC",
        (branch_id,),
    ).fetchall()
    map_query = quote(f"{branch['city']}, {branch['street']} {branch['house']}")
    return render_template("branch_detail.html", branch=branch, animals=animals, map_query=map_query)


@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("admin_logged_in"):
        return redirect(url_for("admin"))
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = get_db().execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session["admin_logged_in"] = True
            session["admin_username"] = user["username"]
            flash("Вы вошли как администратор.", "success")
            return redirect(request.args.get("next") or url_for("admin"))
        flash("Неверный логин или пароль.", "error")
    return render_template("login.html")


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("Вы вышли из панели администратора.", "success")
    return redirect(url_for("index"))


@app.route("/admin", methods=["GET", "POST"])
@login_required
def admin():
    db = get_db()
    cities = all_cities_list(db)

    if request.method == "POST":
        action = request.form.get("action", "add_animal")
        if action == "add_branch":
            name = request.form.get("branch_name", "").strip()
            final_city = request.form.get("custom_city", "").strip() or request.form.get("city", "").strip()
            street = request.form.get("street", "").strip()
            house = request.form.get("house", "").strip()
            apartment = request.form.get("apartment", "").strip()
            phone = request.form.get("phone", "").strip()
            work_hours = request.form.get("work_hours", "").strip()
            description = request.form.get("branch_description", "").strip()
            if not all([name, final_city, street, house, phone, work_hours]):
                flash("Заполните обязательные поля приюта.", "error")
                return redirect(url_for("admin"))
            try:
                photo_name = save_upload(request.files.get("branch_photo"))
            except ValueError:
                flash("Допустимые форматы: PNG, JPG, JPEG, WEBP.", "error")
                return redirect(url_for("admin"))
            db.execute(
                """
                INSERT INTO branches (name, city, street, house, apartment, phone, work_hours, photo, description)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (name, final_city, street, house, apartment, phone, work_hours, photo_name, description),
            )
            db.commit()
            flash(f"Приют «{name}» добавлен.", "success")
            return redirect(url_for("admin"))

        name = request.form.get("name", "").strip()
        species = request.form.get("species", "other").strip()
        custom_species = request.form.get("custom_species", "").strip()
        branch_id = request.form.get("branch_id", "").strip()
        age_months = request.form.get("age_months", "0").strip()
        gender = request.form.get("gender", "Не указан").strip() or "Не указан"
        description = request.form.get("description", "").strip()
        species_map = dict(SPECIES_CHOICES)
        if custom_species:
            species_key, species_label = secure_filename(custom_species.lower()) or "other", custom_species
        else:
            species_key = species if species in species_map else "other"
            species_label = species_map.get(species_key, "Другое")
        if not name or not branch_id.isdigit() or not description:
            flash("Заполните кличку, приют и описание.", "error")
            return redirect(url_for("admin"))
        try:
            photo_name = save_upload(request.files.get("photo"))
        except ValueError:
            flash("Допустимые форматы: PNG, JPG, JPEG, WEBP.", "error")
            return redirect(url_for("admin"))
        db.execute(
            """
            INSERT INTO animals (branch_id, species, species_label, name, age_months, gender, description, photo, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'available')
            """,
            (int(branch_id), species_key, species_label, name, int(age_months) if age_months.isdigit() else 0, gender, description, photo_name),
        )
        db.commit()
        flash(f"Карточка «{name}» добавлена.", "success")
        return redirect(url_for("admin"))

    branches = db.execute(
        """
        SELECT b.*, COUNT(CASE WHEN a.status = 'available' THEN a.id END) AS animal_count
        FROM branches b LEFT JOIN animals a ON a.branch_id = b.id
        GROUP BY b.id ORDER BY b.city, b.name
        """
    ).fetchall()
    active_animals = db.execute(
        """
        SELECT a.*, b.name AS branch_name, b.city
        FROM animals a JOIN branches b ON a.branch_id = b.id
        WHERE a.status = 'available' ORDER BY a.id DESC
        """
    ).fetchall()
    archived_animals = db.execute(
        """
        SELECT a.*, b.name AS branch_name, b.city
        FROM animals a JOIN branches b ON a.branch_id = b.id
        WHERE a.status = 'adopted' ORDER BY a.id DESC
        """
    ).fetchall()
    requests_rows = db.execute(
        """
        SELECT r.*, a.name AS animal_name, b.name AS branch_name
        FROM adoption_requests r
        JOIN animals a ON r.animal_id = a.id
        JOIN branches b ON a.branch_id = b.id
        ORDER BY r.created_at DESC, r.id DESC
        """
    ).fetchall()

    return render_template(
        "admin.html",
        branches=branches, active_animals=active_animals, archived_animals=archived_animals,
        requests_rows=requests_rows, cities=cities, species_choices=SPECIES_CHOICES,
    )


@app.route("/admin/animal/<int:animal_id>/edit", methods=["GET", "POST"])
@login_required
def edit_animal(animal_id: int):
    db = get_db()
    animal = db.execute("SELECT * FROM animals WHERE id = ?", (animal_id,)).fetchone()
    if animal is None:
        abort(404)
    branches = db.execute("SELECT * FROM branches ORDER BY city, name").fetchall()

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        species = request.form.get("species", "other").strip()
        custom_species = request.form.get("custom_species", "").strip()
        branch_id = request.form.get("branch_id", "").strip()
        age_months = request.form.get("age_months", "0").strip()
        gender = request.form.get("gender", "Не указан").strip() or "Не указан"
        description = request.form.get("description", "").strip()
        status = request.form.get("status", "available")
        if status not in ("available", "adopted"):
            status = "available"
        species_map = dict(SPECIES_CHOICES)
        if custom_species:
            species_key, species_label = secure_filename(custom_species.lower()) or "other", custom_species
        else:
            species_key = species if species in species_map else "other"
            species_label = species_map.get(species_key, "Другое")
        if not name or not branch_id.isdigit() or not description:
            flash("Заполните обязательные поля.", "error")
            return redirect(url_for("edit_animal", animal_id=animal_id))

        photo_name = animal["photo"]
        try:
            new_photo = save_upload(request.files.get("photo"))
            if new_photo:
                delete_upload(animal["photo"])
                photo_name = new_photo
        except ValueError:
            flash("Допустимые форматы: PNG, JPG, JPEG, WEBP.", "error")
            return redirect(url_for("edit_animal", animal_id=animal_id))

        db.execute(
            """
            UPDATE animals SET branch_id=?, species=?, species_label=?, name=?, age_months=?,
            gender=?, description=?, photo=?, status=? WHERE id=?
            """,
            (int(branch_id), species_key, species_label, name, int(age_months) if age_months.isdigit() else 0, gender, description, photo_name, status, animal_id),
        )
        db.commit()
        flash("Карточка животного обновлена.", "success")
        return redirect(url_for("admin"))

    return render_template("edit_animal.html", animal=animal, branches=branches, species_choices=SPECIES_CHOICES)


@app.route("/admin/branch/<int:branch_id>/edit", methods=["GET", "POST"])
@login_required
def edit_branch(branch_id: int):
    db = get_db()
    branch = db.execute("SELECT * FROM branches WHERE id = ?", (branch_id,)).fetchone()
    if branch is None:
        abort(404)
    cities = all_cities_list(db)

    if request.method == "POST":
        name = request.form.get("branch_name", "").strip()
        final_city = request.form.get("custom_city", "").strip() or request.form.get("city", "").strip()
        street = request.form.get("street", "").strip()
        house = request.form.get("house", "").strip()
        apartment = request.form.get("apartment", "").strip()
        phone = request.form.get("phone", "").strip()
        work_hours = request.form.get("work_hours", "").strip()
        description = request.form.get("branch_description", "").strip()
        if not all([name, final_city, street, house, phone, work_hours]):
            flash("Заполните обязательные поля приюта.", "error")
            return redirect(url_for("edit_branch", branch_id=branch_id))

        photo_name = branch["photo"]
        try:
            new_photo = save_upload(request.files.get("branch_photo"))
            if new_photo:
                delete_upload(branch["photo"])
                photo_name = new_photo
        except ValueError:
            flash("Допустимые форматы: PNG, JPG, JPEG, WEBP.", "error")
            return redirect(url_for("edit_branch", branch_id=branch_id))

        db.execute(
            """
            UPDATE branches SET name=?, city=?, street=?, house=?, apartment=?,
            phone=?, work_hours=?, photo=?, description=? WHERE id=?
            """,
            (name, final_city, street, house, apartment, phone, work_hours, photo_name, description, branch_id),
        )
        db.commit()
        flash("Данные приюта обновлены.", "success")
        return redirect(url_for("admin"))

    return render_template("edit_branch.html", branch=branch, cities=cities)


@app.route("/admin/archive-animal/<int:animal_id>", methods=["POST"])
@login_required
def archive_animal(animal_id: int):
    target_status = "available" if request.form.get("status") == "available" else "adopted"
    db = get_db()
    db.execute("UPDATE animals SET status = ? WHERE id = ?", (target_status, animal_id))
    db.commit()
    flash("Карточка перемещена в архив." if target_status == "adopted" else "Карточка возвращена в каталог.", "success")
    return redirect(url_for("admin"))


@app.route("/admin/delete-animal/<int:animal_id>", methods=["POST"])
@login_required
def delete_animal(animal_id: int):
    db = get_db()
    animal = db.execute("SELECT * FROM animals WHERE id = ?", (animal_id,)).fetchone()
    if animal is None:
        abort(404)
    delete_upload(animal["photo"])
    db.execute("DELETE FROM animals WHERE id = ?", (animal_id,))
    db.commit()
    flash(f"Карточка «{animal['name']}» удалена навсегда.", "success")
    return redirect(url_for("admin"))


@app.route("/admin/delete-branch/<int:branch_id>", methods=["POST"])
@login_required
def delete_branch(branch_id: int):
    db = get_db()
    branch = db.execute("SELECT * FROM branches WHERE id = ?", (branch_id,)).fetchone()
    if branch is None:
        abort(404)
    cnt = db.execute("SELECT COUNT(*) AS c FROM animals WHERE branch_id = ?", (branch_id,)).fetchone()["c"]
    if cnt > 0:
        flash(f"Нельзя удалить приют «{branch['name']}», пока к нему привязаны карточки ({cnt}).", "error")
        return redirect(url_for("admin"))
    delete_upload(branch["photo"])
    db.execute("DELETE FROM branches WHERE id = ?", (branch_id,))
    db.commit()
    flash(f"Приют «{branch['name']}» удалён.", "success")
    return redirect(url_for("admin"))


@app.route("/admin/request/<int:req_id>/status", methods=["POST"])
@login_required
def update_request_status(req_id: int):
    status = request.form.get("status", "new")
    if status not in REQUEST_STATUS_LABELS:
        abort(400)
    db = get_db()
    db.execute("UPDATE adoption_requests SET status = ? WHERE id = ?", (status, req_id))
    db.commit()
    flash("Статус заявки обновлён.", "success")
    return redirect(url_for("admin"))


@app.errorhandler(413)
def file_too_large(e):
    flash("Файл слишком большой (максимум 5 МБ).", "error")
    return redirect(url_for("admin"))


if __name__ == "__main__":
    init_db()
    app.run(debug=True)