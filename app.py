import os
import secrets
import uuid
import textwrap
from datetime import date
from flask import Response
from pathlib import Path
from functools import wraps

from flask import Flask, abort, flash, g, redirect, render_template, request, send_from_directory, session, url_for
import click
import mysql.connector
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
    MAX_CONTENT_LENGTH=25 * 1024 * 1024,
)
ROOT = Path(__file__).resolve().parent
UPLOADS = ROOT / "uploads"
UPLOADS.mkdir(exist_ok=True)


def db():
    if "db" not in g:
        g.db = mysql.connector.connect(
            host=os.getenv("DB_HOST", "127.0.0.1"),
            port=int(os.getenv("DB_PORT", "3306")),
            user=os.getenv("DB_USER", "root"),
            password=os.getenv("DB_PASSWORD", ""),
            database="elibrary",
            charset="utf8mb4",
        )
    return g.db


@app.teardown_appcontext
def close_db(error=None):
    connection = g.pop("db", None)
    if connection:
        connection.close()


def query(sql, params=(), one=False):
    cursor = db().cursor(dictionary=True)
    try:
        cursor.execute(sql, params)
        return cursor.fetchone() if one else cursor.fetchall()
    finally:
        cursor.close()


def change(sql, params=()):
    cursor = db().cursor()
    try:
        cursor.execute(sql, params)
        return cursor.lastrowid
    finally:
        cursor.close()


@app.before_request
def security():
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(24)
    if request.method == "POST" and not secrets.compare_digest(
        session["csrf"], request.form.get("csrf", "")
    ):
        abort(400)
    g.user = (
        query(
            "SELECT u.*,r.name AS role FROM users u JOIN roles r ON r.id=u.role_id WHERE u.id=%s",
            (session["uid"],),
            True,
        )
        if "uid" in session
        else None
    )


def require(*roles):
    def decorator(function):
        @wraps(function)
        def wrapped(*args, **kwargs):
            if not g.user:
                return redirect(url_for("login"))
            if roles and g.user["role"] not in roles:
                abort(403)
            return function(*args, **kwargs)
        return wrapped
    return decorator


BOOK_FIELDS = (
    "b.*,c.name AS category,"
    "(SELECT GROUP_CONCAT(a.full_name ORDER BY a.full_name SEPARATOR ', ') "
    "FROM book_authors ba JOIN authors a ON a.id=ba.author_id WHERE ba.book_id=b.id) AS authors "
    "FROM books b JOIN categories c ON c.id=b.category_id"
)

BOOKS = "SELECT " + BOOK_FIELDS


@app.route("/")
def index():
    stats = {
        key: query("SELECT COUNT(*) AS n FROM " + key, one=True)["n"]
        for key in ("books", "authors", "categories")
    }
    books = query(BOOKS + " ORDER BY b.id DESC LIMIT 6")
    return render_template("index.html", books=books, stats=stats)


@app.get("/about", defaults={"page": "about"})
@app.get("/faq", defaults={"page": "faq"})
@app.get("/terms", defaults={"page": "terms"})
@app.get("/privacy", defaults={"page": "privacy"})
def information(page):
    titles = {
        "about": "Біз туралы",
        "faq": "Жиі қойылатын сұрақтар",
        "terms": "Пайдалану шарттары",
        "privacy": "Құпиялылық саясаты",
    }
    return render_template("information.html", page=page, title=titles[page])


@app.context_processor
def footer_details():
    contacts = {
        key: os.getenv(f"ELIBRARY_{key.upper()}", "").strip()
        for key in ("email", "phone", "location", "instagram", "telegram", "whatsapp")
    }
    return {
        "footer_year": date.today().year,
        "footer_contacts": contacts,
        "show_public_footer": not (
            request.path == "/admin" or request.path.startswith(("/admin/", "/read/"))
        ),
    }


@app.route("/catalog")
def catalog():
    search = request.args.get("q", "").strip()
    category = request.args.get("category", type=int)
    language = request.args.get("language", "").strip()
    mode = request.args.get("view", "all")
    views = {
        "all": "Барлығы", "free": "Тегін", "paid": "Ақылы",
        "popular": "Танымал", "new": "Жаңа",
    }
    if mode not in views:
        mode = "all"
    pattern = "%" + search + "%"
    sql = BOOKS + (
        " WHERE (b.title LIKE %s OR EXISTS ("
        "SELECT 1 FROM book_authors ba JOIN authors a ON a.id=ba.author_id "
        "WHERE ba.book_id=b.id AND a.full_name LIKE %s))"
    )
    params = [pattern, pattern]
    if category is not None:
        sql += " AND b.category_id=%s"
        params.append(category)
    if language:
        sql += " AND b.language=%s"
        params.append(language)
    if mode in ("free", "paid"):
        sql += " AND b.is_free=%s"
        params.append(int(mode == "free"))
    order = {
        "popular": "(SELECT COUNT(*) FROM reading_progress rp WHERE rp.book_id=b.id) + "
                   "(SELECT COUNT(DISTINCT p.user_id) FROM purchases p WHERE p.book_id=b.id) DESC,"
                   "b.average_rating DESC,b.id DESC",
        "new": "b.id DESC",
    }.get(mode, "b.title,b.id")
    return render_template(
        "catalog.html",
        books=query(sql + " ORDER BY " + order, params),
        categories=query("SELECT * FROM categories ORDER BY name"),
        languages=query("SELECT DISTINCT language FROM books WHERE language<>'' ORDER BY language"),
        q=search, cat=category, language=language, mode=mode, views=views,
    )


@app.route("/store")
def store():
    filters = {key: request.args[key] for key in ("q", "category", "language") if key in request.args}
    return redirect(url_for("catalog", view="paid", **filters))


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if not name or len(name) > 150 or "@" not in email or len(email) > 150 or len(password) < 8:
            flash("Деректерді дұрыс енгізіңіз. Құпиясөз кемінде 8 таңба.")
            return render_template("auth.html", register=True)
        try:
            change(
                "INSERT INTO users(full_name,email,password_hash) VALUES (%s,%s,%s)",
                (name, email, generate_password_hash(password, method="pbkdf2:sha256")),
            )
            db().commit()
        except mysql.connector.IntegrityError:
            db().rollback()
            flash("Бұл email тіркелген.")
            return render_template("auth.html", register=True)
        flash("Тіркелу сәтті аяқталды.")
        return redirect(url_for("login"))
    return render_template("auth.html", register=True)


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        user = query(
            "SELECT * FROM users WHERE email=%s",
            (request.form.get("email", "").strip().lower(),),
            True,
        )
        if user and check_password_hash(
            user["password_hash"], request.form.get("password", "")
        ):
            session.clear()
            session["uid"] = user["id"]
            return redirect(url_for("index"))
        flash("Email немесе құпиясөз қате.")
    return render_template("auth.html", register=False)


@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))


@app.route("/book/<int:id>")
def book(id):
    item = query(BOOKS + " WHERE b.id=%s", (id,), True)
    if not item:
        abort(404)
    reviews = query(
        "SELECT r.*,u.full_name FROM reviews r JOIN users u ON u.id=r.user_id "
        "WHERE r.book_id=%s ORDER BY r.id DESC",
        (id,),
    )
    review_stats = query(
        "SELECT COALESCE(AVG(rating),0) AS average,COUNT(*) AS total "
        "FROM reviews WHERE book_id=%s",
        (id,),
        True,
    )
    own_review = next(
        (review for review in reviews if g.user and review["user_id"] == g.user["id"]),
        None,
    )
    fav = active = progress = None
    purchased = False
    if g.user:
        fav = query(
            "SELECT 1 FROM favorites WHERE user_id=%s AND book_id=%s",
            (g.user["id"], id),
            True,
        )
        active = query(
            "SELECT id FROM borrowings WHERE user_id=%s AND book_id=%s AND returned_at IS NULL LIMIT 1",
            (g.user["id"], id),
            True,
        )
        progress = query(
            "SELECT * FROM reading_progress WHERE user_id=%s AND book_id=%s",
            (g.user["id"], id),
            True,
        )
        purchased = bool(
            query(
                "SELECT 1 FROM purchases WHERE user_id=%s AND book_id=%s LIMIT 1",
                (g.user["id"], id),
                True,
            )
        )
    return render_template(
        "book.html",
        b=item,
        reviews=reviews,
        review_stats=review_stats,
        own_review=own_review,
        editing_review=bool(own_review and request.args.get("edit_review") == "1"),
        fav=fav,
        active=active,
        progress=progress,
        purchased=purchased,
    )


@app.post("/book/<int:id>/<action>")
@require()
def book_action(id, action):
    if not query("SELECT id FROM books WHERE id=%s", (id,), True):
        abort(404)
    uid = g.user["id"]
    if action == "favorite":
        change("INSERT IGNORE INTO favorites VALUES (%s,%s)", (uid, id))
    elif action == "unfavorite":
        change("DELETE FROM favorites WHERE user_id=%s AND book_id=%s", (uid, id))
    elif action == "borrow":
        change(
            "INSERT IGNORE INTO borrowings(user_id,book_id) VALUES (%s,%s)",
            (uid, id),
        )
        change(
            "INSERT INTO user_library(user_id,book_id,status) VALUES (%s,%s,'reading') "
            "ON DUPLICATE KEY UPDATE status='reading',started_at=COALESCE(started_at,NOW())",
            (uid, id),
        )
    elif action == "return":
        change(
            "UPDATE borrowings SET returned_at=NOW() WHERE user_id=%s AND book_id=%s AND returned_at IS NULL",
            (uid, id),
        )
    elif action in ("library-planned", "library-reading", "library-completed"):
        set_library_status(uid, id, action.removeprefix("library-"))
    elif action == "library-status":
        status = request.form.get("status")
        if status not in ("planned", "reading", "completed"):
            abort(400)
        set_library_status(uid, id, status)
    elif action == "library-remove":
        change("DELETE FROM user_library WHERE user_id=%s AND book_id=%s", (uid, id))
    else:
        abort(404)
    db().commit()
    section = request.form.get("section")
    if section in PROFILE_SECTIONS:
        return redirect(url_for("profile", section=section))
    return redirect(url_for("book", id=id))


def set_library_status(uid, book_id, status):
    change(
        "INSERT INTO user_library(user_id,book_id,status,started_at,completed_at) "
        "VALUES (%s,%s,%s,IF(%s='reading',NOW(),NULL),IF(%s='completed',NOW(),NULL)) "
        "ON DUPLICATE KEY UPDATE status=VALUES(status),"
        "started_at=COALESCE(started_at,VALUES(started_at)),completed_at=VALUES(completed_at)",
        (uid, book_id, status, status, status),
    )



def lock_review_book(book_id):
    if not query("SELECT id FROM books WHERE id=%s FOR UPDATE", (book_id,), True):
        abort(404)


def commit_review_change(book_id):
    change(
        "UPDATE books b SET average_rating=("
        "SELECT COALESCE(AVG(r.rating),0) FROM reviews r WHERE r.book_id=b.id"
        ") WHERE b.id=%s",
        (book_id,),
    )
    db().commit()


@app.post("/book/<int:id>/review")
@require()
def save_review(id):
    rating = request.form.get("rating", "")
    comment = request.form.get("comment", "").strip()
    if rating not in ("1", "2", "3", "4", "5") or not 1 <= len(comment) <= 2000:
        abort(400)
    lock_review_book(id)
    change(
        "INSERT INTO reviews(user_id,book_id,rating,comment,created_at) "
        "VALUES (%s,%s,%s,%s,CURRENT_TIMESTAMP) "
        "ON DUPLICATE KEY UPDATE rating=VALUES(rating),comment=VALUES(comment)",
        (g.user["id"], id, int(rating), comment),
    )
    commit_review_change(id)
    flash("Пікіріңіз сақталды.")
    return redirect(url_for("book", id=id, _anchor="reviews"))


@app.post("/book/<int:id>/review/delete")
@require()
def delete_own_review(id):
    lock_review_book(id)
    change("DELETE FROM reviews WHERE book_id=%s AND user_id=%s", (id, g.user["id"]))
    commit_review_change(id)
    return redirect(url_for("book", id=id, _anchor="reviews"))


@app.post("/admin/book/<int:book_id>/review/<int:review_id>/delete")
@require("admin")
def admin_delete_review(book_id, review_id):
    lock_review_book(book_id)
    change("DELETE FROM reviews WHERE id=%s AND book_id=%s", (review_id, book_id))
    commit_review_change(book_id)
    return redirect(url_for("admin", section="reviews"))


@app.route("/read/<int:id>", methods=["GET", "POST"])
@require()
def read_book(id):
    item = query(BOOKS + " WHERE b.id=%s", (id,), True)
    if not item:
        abort(404)
    if not item["is_free"] and not query(
        "SELECT 1 FROM purchases WHERE user_id=%s AND book_id=%s LIMIT 1",
        (g.user["id"], id),
        True,
    ):
        flash("Бұл кітап тек сатып алған оқырмандарға қолжетімді.")
        return redirect(url_for("book", id=id))
    progress = query(
        "SELECT * FROM reading_progress WHERE user_id=%s AND book_id=%s",
        (g.user["id"], id),
        True,
    ) or {"page": 1, "percent": 0, "theme": "light", "font_size": 18, "chapter_id": None}
    chapters = query(
        "SELECT * FROM book_chapters WHERE book_id=%s ORDER BY position",
        (id,),
    )
    if request.method == "POST":
        page = min(2147483647, max(1, request.form.get("page", progress["page"], type=int)))
        percent = min(100, max(0, request.form.get("percent", progress["percent"], type=int)))
        theme = request.form.get("theme", progress["theme"])
        if theme not in ("light", "dark", "sepia"):
            abort(400)
        font_size = min(28, max(14, request.form.get("font_size", progress["font_size"], type=int)))
        chapter_id = request.form.get("chapter_id", progress["chapter_id"], type=int)
        if chapter_id not in {chapter["id"] for chapter in chapters}:
            chapter_id = None
        change(
            "INSERT INTO reading_progress(user_id,book_id,chapter_id,page,percent,theme,font_size) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s) "
            "ON DUPLICATE KEY UPDATE chapter_id=VALUES(chapter_id),page=VALUES(page),"
            "percent=VALUES(percent),theme=VALUES(theme),font_size=VALUES(font_size)",
            (g.user["id"], id, chapter_id or None, page, percent, theme, font_size),
        )
        change(
            "INSERT INTO user_library(user_id,book_id,status,started_at) VALUES (%s,%s,'reading',NOW()) "
            "ON DUPLICATE KEY UPDATE status='reading',started_at=COALESCE(started_at,NOW())",
            (g.user["id"], id),
        )
        db().commit()
        progress = query(
            "SELECT * FROM reading_progress WHERE user_id=%s AND book_id=%s",
            (g.user["id"], id),
            True,
        )
    chapter = None
    if progress.get("chapter_id"):
        chapter = query("SELECT * FROM book_chapters WHERE id=%s AND book_id=%s", (progress["chapter_id"], id), True)
    if not chapter and chapters:
        chapter = chapters[0]
    text = ""
    if chapter:
        text = chapter["content"] or ""
    elif item.get("text_path"):
        text_file = UPLOADS / item["text_path"]
        if text_file.exists():
            text = text_file.read_text(encoding="utf-8", errors="replace")
    return render_template(
        "read.html",
        b=item,
        chapters=chapters,
        chapter=chapter,
        text=text,
        progress=progress,
    )


@app.post("/read/<int:id>/complete")
@require()
def complete_reading(id):
    change(
        "INSERT INTO user_library(user_id,book_id,status,completed_at) VALUES (%s,%s,'completed',NOW()) "
        "ON DUPLICATE KEY UPDATE status='completed',completed_at=NOW(),started_at=COALESCE(started_at,NOW())",
        (g.user["id"], id),
    )
    change(
        "INSERT INTO reading_progress(user_id,book_id,page,percent) VALUES (%s,%s,1,100) "
        "ON DUPLICATE KEY UPDATE percent=100",
        (g.user["id"], id),
    )
    db().commit()
    flash("Кітап оқып бітірілді.")
    return redirect(url_for("profile", section="completed"))


PROFILE_SECTIONS = {
    "library": ("Менің кітаптарым", "book"),
    "reading": ("Оқып жатырмын", "read"),
    "planned": ("Кейін оқимын", "bookmark"),
    "completed": ("Оқып бітірдім", "check"),
    "favorites": ("Сүйікті кітаптар", "heart"),
    "purchases": ("Сатып алған кітаптарым", "bag"),
    "orders": ("Тапсырыстар тарихы", "orders"),
    "settings": ("Баптаулар", "settings"),
}


@app.route("/profile")
@require()
def profile():
    uid = g.user["id"]
    section = request.args.get("section", "library")
    if section not in PROFILE_SECTIONS:
        abort(404)
    counts = query(
        "SELECT COUNT(*) AS total,COALESCE(SUM(status='reading'),0) AS reading,"
        "COALESCE(SUM(status='completed'),0) AS completed FROM user_library WHERE user_id=%s",
        (uid,), True,
    )
    context = {"section": section, "sections": PROFILE_SECTIONS, "counts": counts}
    if section in ("library", "reading", "planned", "completed"):
        sql = (
            "SELECT ul.status,rp.percent,rp.page,bc.title AS last_chapter," + BOOK_FIELDS
            + " JOIN user_library ul ON ul.book_id=b.id "
            "LEFT JOIN reading_progress rp ON rp.book_id=b.id AND rp.user_id=ul.user_id "
            "LEFT JOIN book_chapters bc ON bc.id=rp.chapter_id AND bc.book_id=b.id "
            "WHERE ul.user_id=%s"
        )
        params = [uid]
        if section != "library":
            sql += " AND ul.status=%s"
            params.append(section)
        order = {
            "reading": "COALESCE(rp.updated_at,ul.started_at,ul.created_at)",
            "completed": "ul.completed_at",
        }.get(section, "ul.created_at")
        context["books"] = query(sql + " ORDER BY " + order + " DESC,b.id DESC", params)
    elif section == "favorites":
        context["books"] = query(BOOKS + " JOIN favorites f ON f.book_id=b.id WHERE f.user_id=%s ORDER BY b.title", (uid,))
    elif section == "purchases":
        context["books"] = query(
            BOOKS + " JOIN (SELECT book_id,MAX(purchased_at) AS purchased_at FROM purchases "
            "WHERE user_id=%s GROUP BY book_id) p ON p.book_id=b.id "
            "ORDER BY p.purchased_at DESC,b.id DESC",
            (uid,),
        )
    elif section == "orders":
        context["orders"] = query(
            "SELECT o.*,(SELECT GROUP_CONCAT(b.title ORDER BY b.title SEPARATOR ', ') "
            "FROM order_items oi JOIN books b ON b.id=oi.book_id WHERE oi.order_id=o.id) AS books "
            "FROM orders o WHERE o.user_id=%s ORDER BY o.created_at DESC,o.id DESC",
            (uid,),
        )
    if "books" in context:
        context["favorites"] = {r["book_id"] for r in query("SELECT book_id FROM favorites WHERE user_id=%s", (uid,))}
        context["owned"] = {r["book_id"] for r in query("SELECT DISTINCT book_id FROM purchases WHERE user_id=%s", (uid,))}
    return render_template("profile.html", **context)


@app.post("/profile/settings")
@require()
def profile_settings():
    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip().lower()
    if not name or len(name) > 150 or len(email) > 150 or email.count("@") != 1 or not all(email.split("@")) or any(c.isspace() for c in email):
        flash("Аты-жөніңіз бен электрондық поштаңызды дұрыс енгізіңіз.")
    else:
        try:
            change("UPDATE users SET full_name=%s,email=%s WHERE id=%s", (name, email, g.user["id"]))
            db().commit()
            flash("Профиль сақталды.")
        except mysql.connector.IntegrityError as exc:
            db().rollback()
            if exc.errno != 1062:
                raise
            flash("Бұл электрондық пошта тіркелген.")
    return redirect(url_for("profile", section="settings"))


CART_AVAILABLE = (
    " b.is_free=0 AND NOT EXISTS ("
    "SELECT 1 FROM purchases p WHERE p.user_id=ci.user_id AND p.book_id=ci.book_id)"
)


@app.context_processor
def cart_badge():
    count = 0
    if g.get("user") and not request.path.startswith("/admin"):
        count = query(
            "SELECT COUNT(*) AS total FROM cart_items ci JOIN books b ON b.id=ci.book_id "
            "WHERE ci.user_id=%s AND" + CART_AVAILABLE,
            (g.user["id"],), True,
        )["total"]
    return {"cart_count": count}


def lock_customer():
    uid = g.user["id"]
    if not query("SELECT id FROM users WHERE id=%s FOR UPDATE", (uid,), True):
        abort(404)
    return uid


def purchased_book(uid, book_id):
    return query(
        "SELECT id FROM purchases WHERE user_id=%s AND book_id=%s LIMIT 1 FOR UPDATE",
        (uid, book_id), True,
    )


@app.post("/cart/add/<int:id>")
@require()
def cart_add(id):
    uid = lock_customer()
    item = query("SELECT is_free FROM books WHERE id=%s", (id,), True)
    if not item:
        abort(404)
    if purchased_book(uid, id):
        flash("Бұл кітапты бұрын сатып алғансыз.")
    elif item["is_free"]:
        flash("Бұл кітапты тегін оқуға болады.")
    else:
        change(
            "INSERT INTO cart_items(user_id,book_id) VALUES (%s,%s) "
            "ON DUPLICATE KEY UPDATE quantity=1",
            (uid, id),
        )
        flash("Кітап себетте.")
    db().commit()
    return redirect(url_for("book", id=id))


@app.post("/cart/remove/<int:id>")
@require()
def cart_remove(id):
    uid = lock_customer()
    change("DELETE FROM cart_items WHERE user_id=%s AND book_id=%s", (uid, id))
    db().commit()
    return redirect(url_for("cart"))


def place_test_order(uid, items):
    total = sum(item["price_kzt"] for item in items)
    number = "EL-" + uuid.uuid4().hex[:12].upper()
    oid = change(
        "INSERT INTO orders(order_number,user_id,total,status) VALUES (%s,%s,%s,'paid')",
        (number, uid, total),
    )
    change(
        "INSERT INTO payments(order_id,provider,amount,status,transaction_ref) "
        "VALUES (%s,'Test Payment',%s,'succeeded',%s)",
        (oid, total, "TEST-" + uuid.uuid4().hex[:10].upper()),
    )
    for item in items:
        book_id, price = item["id"], item["price_kzt"]
        change(
            "INSERT INTO order_items(order_id,book_id,unit_price,quantity) VALUES (%s,%s,%s,1)",
            (oid, book_id, price),
        )
        change(
            "INSERT INTO purchases(user_id,book_id,order_id,price) VALUES (%s,%s,%s,%s)",
            (uid, book_id, oid, price),
        )
        change("DELETE FROM cart_items WHERE user_id=%s AND book_id=%s", (uid, book_id))
    db().commit()
    return redirect(url_for("checkout_success", id=oid))


@app.post("/buy/<int:id>")
@require()
def buy_now(id):
    uid = lock_customer()
    item = query("SELECT id,price_kzt,is_free FROM books WHERE id=%s FOR UPDATE", (id,), True)
    if not item:
        abort(404)
    if purchased_book(uid, id) or item["is_free"]:
        flash("Бұл кітапты қазір оқуға болады.")
        return redirect(url_for("book", id=id))
    return place_test_order(uid, [item])


@app.route("/cart")
@require()
def cart():
    items = query(
        BOOKS + " JOIN cart_items ci ON ci.book_id=b.id WHERE ci.user_id=%s AND"
        + CART_AVAILABLE + " ORDER BY ci.created_at DESC,b.id DESC",
        (g.user["id"],),
    )
    return render_template("cart.html", items=items, total=sum(item["price_kzt"] for item in items))


@app.post("/checkout")
@require()
def checkout():
    uid = lock_customer()
    cart_items = query(
        "SELECT b.id,b.price_kzt FROM cart_items ci JOIN books b ON b.id=ci.book_id "
        "WHERE ci.user_id=%s AND b.is_free=0 ORDER BY b.id FOR UPDATE",
        (uid,),
    )
    owned = {r["book_id"] for r in query("SELECT book_id FROM purchases WHERE user_id=%s FOR UPDATE", (uid,))}
    items = [item for item in cart_items if item["id"] not in owned]
    if not items:
        flash("Себетте сатып алуға болатын кітап жоқ.")
        return redirect(url_for("cart"))
    return place_test_order(uid, items)


@app.get("/checkout/success/<int:id>")
@require()
def checkout_success(id):
    order = query("SELECT * FROM orders WHERE id=%s AND user_id=%s AND status='paid'", (id, g.user["id"]), True)
    if not order:
        abort(404)
    items = query(
        "SELECT b.id,b.title FROM order_items oi JOIN books b ON b.id=oi.book_id "
        "WHERE oi.order_id=%s ORDER BY b.title",
        (id,),
    )
    return render_template("checkout_success.html", order=order, items=items)


@app.route("/pdf/<int:id>")
@require()
def pdf(id):
    item = query("SELECT pdf_path,text_path,is_free FROM books WHERE id=%s", (id,), True)
    if not item:
        abort(404)
    if not item["is_free"] and not query(
        "SELECT 1 FROM purchases WHERE user_id=%s AND book_id=%s LIMIT 1",
        (g.user["id"], id),
        True,
    ):
        abort(403)
    if not item["pdf_path"] and item["text_path"]:
        text_file = UPLOADS / item["text_path"]
        if text_file.exists():
            text = text_file.read_text(encoding="utf-8", errors="replace")
            text = "\n".join(textwrap.wrap(text[:400000].replace("\r", ""), width=90))
            lines = text.split("\n")
            escaped = []
            for line in lines[:5000]:
                escaped.append(line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)").encode("ascii", "replace").decode("ascii"))
            stream_parts = ["BT", "/F1 11 Tf", "50 790 Td", "14 TL"]
            pages = []
            for start in range(0, len(escaped), 48):
                chunk = escaped[start:start + 48]
                stream = "\n".join(["BT", "/F1 11 Tf", "50 790 Td", "14 TL"] +
                                   ["(" + line[:90] + ") Tj" + (" T*" if index < len(chunk)-1 else "") for index, line in enumerate(chunk)] +
                                   ["ET"])
                pages.append(stream)
            if not pages:
                pages = ["BT /F1 11 Tf 50 790 Td (Мәтін жоқ) Tj ET"]
            objects = []
            objects.append("<< /Type /Catalog /Pages 2 0 R >>")
            kids = " ".join(str(i * 2 + 3) + " 0 R" for i in range(len(pages)))
            objects.append("<< /Type /Pages /Kids [" + kids + "] /Count " + str(len(pages)) + " >>")
            font_id = len(pages) * 2 + 3
            for index, page_stream in enumerate(pages):
                page_id = 3 + index * 2
                content_id = page_id + 1
                objects.append("<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 " + str(font_id) + " 0 R >> >> /Contents " + str(content_id) + " 0 R >>")
                objects.append("<< /Length " + str(len(page_stream.encode("latin-1", "replace"))) + " >>\nstream\n" + page_stream + "\nendstream")
            objects.append("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
            pdf = "%PDF-1.4\n"
            offsets = [0]
            for number, obj in enumerate(objects, 1):
                offsets.append(len(pdf.encode("latin-1", "replace")))
                pdf += str(number) + " 0 obj\n" + obj + "\nendobj\n"
            xref = len(pdf.encode("latin-1", "replace"))
            pdf += "xref\n0 " + str(len(objects) + 1) + "\n"
            pdf += "0000000000 65535 f \n"
            for offset in offsets[1:]:
                pdf += "%010d 00000 n \n" % offset
            pdf += "trailer\n<< /Size " + str(len(objects) + 1) + " /Root 1 0 R >>\nstartxref\n" + str(xref) + "\n%%EOF"
            download_name = str(id) + ".pdf"
            return Response(
                pdf,
                mimetype="application/pdf",
                headers={"Content-Disposition": ("attachment; filename=" + download_name) if request.args.get("download") == "1" else "inline"},
            )
    if not item["pdf_path"]:
        abort(404)
    return send_from_directory(
        UPLOADS,
        item["pdf_path"],
        as_attachment=request.args.get("download") == "1",
    )


@app.route("/uploads/<path:filename>")
def uploaded_file(filename):
    return send_from_directory(UPLOADS, filename)


ADMIN_SECTIONS = {
    "dashboard": ("Басқару панелі", "dashboard"),
    "books": ("Кітаптар", "book"),
    "authors": ("Авторлар", "author"),
    "categories": ("Санаттар", "categories"),
    "users": ("Пайдаланушылар", "users"),
    "reviews": ("Оқырман пікірлері", "reviews"),
    "orders": ("Тапсырыстар", "orders"),
    "sales": ("Сатылымдар", "sales"),
    "statistics": ("Статистика", "statistics"),
}
app.jinja_env.globals["admin_sections"] = ADMIN_SECTIONS


@app.route("/admin")
@require("admin", "librarian")
def admin():
    sections = ADMIN_SECTIONS.copy()
    if g.user["role"] != "admin":
        del sections["users"], sections["reviews"]
    section = request.args.get("section", "dashboard")
    if section not in sections:
        abort(403 if section in ("users", "reviews") else 404)

    context = {"section": section}
    if section == "dashboard":
        context["stats"] = query(
            "SELECT (SELECT COUNT(*) FROM books) AS books,"
            "(SELECT COUNT(*) FROM users) AS users,"
            "(SELECT COUNT(*) FROM authors) AS authors,"
            "(SELECT COUNT(*) FROM orders) AS orders,"
            "(SELECT COUNT(*) FROM reviews) AS reviews,"
            "(SELECT COALESCE(SUM(total),0) FROM orders WHERE status='paid') AS revenue",
            one=True,
        )
    if section in ("dashboard", "statistics"):
        context["rankings"] = [
            ("Ең көп оқылған", query(
                "SELECT b.id,b.title,COUNT(*) AS total FROM reading_progress rp "
                "JOIN books b ON b.id=rp.book_id GROUP BY b.id,b.title ORDER BY total DESC,b.id LIMIT 10"
            )),
            ("Ең көп сатылған", query(
                "SELECT b.id,b.title,COUNT(*) AS total FROM purchases p "
                "JOIN books b ON b.id=p.book_id GROUP BY b.id,b.title ORDER BY total DESC,b.id LIMIT 10"
            )),
        ]

    if section == "books":
        q = request.args.get("q", "").strip()
        category_id = request.args.get("category", type=int)
        params = ["%" + q + "%"] * 2
        filters = (
            " WHERE (b.title LIKE %s OR EXISTS (SELECT 1 FROM book_authors ba "
            "JOIN authors a ON a.id=ba.author_id WHERE ba.book_id=b.id AND a.full_name LIKE %s))"
        )
        if category_id is not None:
            filters += " AND b.category_id=%s"
            params.append(category_id)
        context.update(q=q, category_id=category_id, categories=query("SELECT * FROM categories ORDER BY name"))
        source = " FROM books b JOIN categories c ON c.id=b.category_id" + filters
        context.update(admin_page(BOOKS + filters + " ORDER BY b.id DESC", source, params,
                                  section=section, q=q or None, category=category_id))
    elif section in ("authors", "categories", "users", "reviews", "orders", "sales"):
        queries = {
            "authors": ("a.*, (SELECT COUNT(*) FROM book_authors WHERE author_id=a.id) AS books",
                        " FROM authors a", "a.full_name,a.id"),
            "categories": ("c.*, (SELECT COUNT(*) FROM books WHERE category_id=c.id) AS books",
                           " FROM categories c", "c.name,c.id"),
            "users": ("u.id,u.full_name,u.email,r.name AS role,u.role_id",
                      " FROM users u JOIN roles r ON r.id=u.role_id", "u.id DESC"),
            "reviews": ("r.*,u.full_name,b.title",
                        " FROM reviews r JOIN users u ON u.id=r.user_id JOIN books b ON b.id=r.book_id", "r.id DESC"),
            "orders": ("o.*,u.full_name", " FROM orders o JOIN users u ON u.id=o.user_id", "o.id DESC"),
            "sales": ("o.*,u.full_name", " FROM orders o JOIN users u ON u.id=o.user_id WHERE o.status='paid'", "o.id DESC"),
        }
        fields, source, order = queries[section]
        context.update(admin_page("SELECT " + fields + source + " ORDER BY " + order, source, section=section))

    return render_template("admin.html", **context)


def admin_page(sql, source, params=(), **filters):
    size = 10
    total = query("SELECT COUNT(*) AS n" + source, params, True)["n"]
    pages = max(1, (total + size - 1) // size)
    page = max(1, min(pages, request.args.get("page", 1, type=int)))
    return {
        "rows": query(sql + " LIMIT %s OFFSET %s", (*params, size, (page - 1) * size)),
        "page": page, "pages": pages, "total": total, "page_filters": filters,
    }


@app.route("/admin/book/new", defaults={"id": None}, methods=["GET", "POST"])
@app.route("/admin/book/<int:id>", methods=["GET", "POST"])
@require("admin", "librarian")
def edit(id):
    item = query(BOOKS + " WHERE b.id=%s", (id,), True) if id else None
    if id and not item:
        abort(404)
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        names = [x.strip() for x in request.form.get("authors", "").split(",") if x.strip()]
        category = request.form.get("category", "")
        year = request.form.get("year", "").strip()
        description = request.form.get("description", "").strip()
        price = request.form.get("price", "0").strip()
        language = request.form.get("language", "Қазақ").strip()
        if not title or not names or not category.isdigit():
            abort(400)
        try:
            price_value = max(0, float(price or 0))
        except ValueError:
            abort(400)
        if year and (not year.isdigit() or not 1 <= int(year) <= 2100):
            abort(400)
        pdf_path = item["pdf_path"] if item else None
        text_path = item["text_path"] if item else None
        cover_path = item["cover_path"] if item else None
        pdf_file = request.files.get("pdf")
        if pdf_file and pdf_file.filename:
            if not pdf_file.filename.lower().endswith(".pdf") or pdf_file.stream.read(5) != b"%PDF-":
                flash("PDF файлын таңдаңыз.")
                return render_template("edit.html", b=item, categories=query("SELECT * FROM categories"))
            pdf_file.stream.seek(0)
            pdf_path = uuid.uuid4().hex + ".pdf"
            pdf_file.save(UPLOADS / pdf_path)
        for field_name, destination_field in (
            ("cover", "cover"),
            ("text", "text"),
        ):
            uploaded = request.files.get(field_name)
            if uploaded and uploaded.filename:
                name = uuid.uuid4().hex + Path(uploaded.filename).suffix.lower()
                uploaded.save(UPLOADS / name)
                if field_name == "cover":
                    cover_path = name
                else:
                    text_path = name
        try:
            if id:
                change(
                    "UPDATE books SET title=%s,category_id=%s,published_year=%s,"
                    "description=%s,pdf_path=%s,text_path=%s,cover_path=%s,language=%s,"
                    "price_kzt=%s,is_free=%s WHERE id=%s",
                    (
                        title, int(category), int(year) if year else None, description,
                        pdf_path, text_path, cover_path, language,
                        price_value, int(request.form.get("is_free", "0") == "1"), id,
                    ),
                )
                change("DELETE FROM book_authors WHERE book_id=%s", (id,))
            else:
                id = change(
                    "INSERT INTO books(title,category_id,published_year,description,pdf_path,"
                    "text_path,cover_path,language,price_kzt,is_free) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                    (
                        title, int(category), int(year) if year else None, description,
                        pdf_path, text_path, cover_path, language,
                        price_value, int(request.form.get("is_free", "0") == "1"),
                    ),
                )
            for name in dict.fromkeys(names):
                change("INSERT IGNORE INTO authors(full_name) VALUES (%s)", (name,))
                author = query("SELECT id FROM authors WHERE full_name=%s", (name,), True)
                change("INSERT IGNORE INTO book_authors VALUES (%s,%s)", (id, author["id"]))
            db().commit()
        except Exception:
            db().rollback()
            raise
        flash("Кітап сақталды.")
        return redirect(url_for("admin", section="books"))
    return render_template(
        "edit.html",
        b=item,
        categories=query("SELECT * FROM categories ORDER BY name"),
    )


@app.get("/admin/book/<int:id>/delete")
@require("admin", "librarian")
def confirm_book_delete(id):
    item = query("SELECT id,title FROM books WHERE id=%s", (id,), True)
    if not item:
        abort(404)
    return render_template("admin_confirm.html", section="books", name=item["title"],
                           submit_url=url_for("delete", id=id))


@app.post("/admin/book/<int:id>/delete")
@require("admin", "librarian")
def delete(id):
    if not query("SELECT id FROM books WHERE id=%s", (id,), True):
        abort(404)
    try:
        change("DELETE FROM books WHERE id=%s", (id,))
        db().commit()
        flash("Кітап өшірілді.")
    except mysql.connector.IntegrityError as exc:
        db().rollback()
        if exc.errno != 1451:
            raise
        flash("Бұл кітап тапсырыстарда немесе сатып алуларда бар. Оны өшіру мүмкін емес.")
    return redirect(url_for("admin", section="books"))


@app.post("/admin/category")
@require("admin", "librarian")
def category():
    return save_admin_name("categories")


@app.post("/admin/author")
@require("admin", "librarian")
def author():
    return save_admin_name("authors")


ADMIN_NAMES = {"authors": ("full_name", 150), "categories": ("name", 100)}


@app.route("/admin/<any(authors,categories):section>/<int:id>", methods=["GET", "POST"])
@require("admin", "librarian")
def edit_admin_name(section, id):
    field, limit = ADMIN_NAMES[section]
    item = query(f"SELECT {field} AS name FROM {section} WHERE id=%s", (id,), True)
    if not item:
        abort(404)
    if request.method == "POST":
        return save_admin_name(section, id)
    return render_template("admin_name.html", section=section, item=item, limit=limit)


def save_admin_name(section, id=None):
    field, limit = ADMIN_NAMES[section]
    name = request.form.get("name", "").strip()
    if not name or len(name) > limit:
        abort(400)
    try:
        if id is None:
            change(f"INSERT INTO {section}({field}) VALUES (%s)", (name,))
        else:
            change(f"UPDATE {section} SET {field}=%s WHERE id=%s", (name, id))
        db().commit()
        flash("Өзгеріс сақталды.")
    except mysql.connector.IntegrityError as exc:
        db().rollback()
        if exc.errno != 1062:
            raise
        flash("Бұл атау бұрыннан бар.")
        if id is not None:
            return redirect(url_for("edit_admin_name", section=section, id=id))
    return redirect(url_for("admin", section=section))


@app.route("/admin/<any(authors,categories):section>/<int:id>/delete", methods=["GET", "POST"])
@require("admin", "librarian")
def delete_admin_name(section, id):
    field, _ = ADMIN_NAMES[section]
    item = query(f"SELECT {field} AS name FROM {section} WHERE id=%s", (id,), True)
    if not item:
        abort(404)
    if request.method == "GET":
        return render_template("admin_confirm.html", section=section, name=item["name"],
                               submit_url=url_for("delete_admin_name", section=section, id=id))
    try:
        change(f"DELETE FROM {section} WHERE id=%s", (id,))
        db().commit()
        flash("Жазба өшірілді.")
    except mysql.connector.IntegrityError as exc:
        db().rollback()
        if exc.errno != 1451:
            raise
        flash("Бұл жазба кітаптарда қолданылып тұр. Оны өшіру мүмкін емес.")
    return redirect(url_for("admin", section=section))


@app.post("/admin/user/<int:id>/role")
@require("admin")
def role(id):
    role_name = request.form.get("role", "")
    if id == g.user["id"] or role_name not in ("1", "2", "3"):
        abort(400)
    change("UPDATE users SET role_id=%s WHERE id=%s", (int(role_name), id))
    db().commit()
    return redirect(url_for("admin", section="users"))


@app.cli.command("create-admin")
def create_admin():
    email = click.prompt("Email").strip().lower()
    name = click.prompt("Name")
    password = click.prompt("Password (min 8)", hide_input=True, confirmation_prompt=True)
    if len(password) < 8:
        raise click.ClickException("Password too short")
    if query("SELECT id FROM users WHERE email=%s", (email,), True):
        raise click.ClickException("Email already exists")
    change(
        "INSERT INTO users(full_name,email,password_hash,role_id) VALUES (%s,%s,%s,3)",
        (name, email, generate_password_hash(password, method="pbkdf2:sha256")),
    )
    db().commit()
    click.echo("Admin created")


@app.errorhandler(403)
@app.errorhandler(404)
@app.errorhandler(400)
@app.errorhandler(413)
def error(e):
    return render_template("error.html", code=e.code), e.code


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000)
