import os
import time
import urllib.request
from pathlib import Path

import mysql.connector

ROOT = Path(__file__).resolve().parent
UPLOADS = ROOT / "uploads"
UPLOADS.mkdir(exist_ok=True)

CONNECTION = mysql.connector.connect(
    host=os.getenv("DB_HOST", "127.0.0.1"),
    port=int(os.getenv("DB_PORT", "3306")),
    user=os.getenv("DB_USER", "root"),
    password=os.getenv("DB_PASSWORD", ""),
    database="elibrary",
    charset="utf8mb4",
)

BOOKS = [
    (1342, "Прайд пен предесте", "Jane Austen", "Роман", 1813, "English", "Түпнұсқа ағылшын романының қазақша атауы.", "https://www.gutenberg.org/ebooks/1342"),
    (84, "Франкенштейн", "Mary Shelley", "Фантастика", 1818, "English", "Ғылыми фантастика мен көркемдік қорқыныстың классикалық романы.", "https://www.gutenberg.org/ebooks/84"),
    (98, "Екі қаланың хикаясы", "Charles Dickens", "Тарих", 1859, "English", "Француз төңкерісі кезеңіндегі екі қаланың драмалық тарихы.", "https://www.gutenberg.org/ebooks/98"),
    (1661, "Шерлок Холмстың оқиғалары", "Arthur Conan Doyle", "Детектив", 1892, "English", "Шерлок Холмс пен Джон Уотсонның детективтік әңгімелері.", "https://www.gutenberg.org/ebooks/1661"),
    (74, "Том Сойердің басынан кешкендері", "Mark Twain", "Балалар әдебиеті", 1876, "English", "АҚШ балалық шағының классикалық шытырман оқиғасы.", "https://www.gutenberg.org/ebooks/74"),
    (76, "Гекльберри Финнің басынан кешкендері", "Mark Twain", "Шытырман оқиғалар", 1884, "English", "Миссисипиде жүзу арқылы батырлық іздеген баланың хикаясы.", "https://www.gutenberg.org/ebooks/76"),
    (1232, "Мемлекет", "Plato", "Философия", -380, "English", "Идеал мемлекет, әділет және билік туралы диалог.", "https://www.gutenberg.org/ebooks/1232"),
    (4300, "Улисс", "James Joyce", "Роман", 1922, "English", "Дублиндегі бір күннің кешенді модернистік хикаясы.", "https://www.gutenberg.org/ebooks/4300"),
    (345, "Дракула", "Bram Stoker", "Фантастика", 1897, "English", "Готикалық вампир романы.", "https://www.gutenberg.org/ebooks/345"),
    (3207, "Левиафан", "Thomas Hobbes", "Философия", 1651, "English", "Мемлекет билігі, қоғамдық келісім және саясат теориясы.", "https://www.gutenberg.org/ebooks/3207"),
    (1497, "Республика", "Marcus Aurelius", "Философия", 180, "English", "Стоик ойшылдың өзіне жазған ойлары.", "https://www.gutenberg.org/ebooks/1497"),
    (996, "Don Quixote", "Miguel de Cervantes", "Шытырман оқиғалар", 1605, "English", "Иденті рыцарьдың күлкілі және қайғылы саяхаты.", "https://www.gutenberg.org/ebooks/996"),
    (5200, "Метаморфозалар", "Ovid", "Әлем әдебиеті", 8, "English", "Ежелгі грек және рим мифтерінің поэтикалық жинағы.", "https://www.gutenberg.org/ebooks/5200"),
    (768, "Утопия", "Thomas More", "Философия", 1516, "English", "Идеал қоғамның құрамы мен құрылымы.", "https://www.gutenberg.org/ebooks/768"),
    (6130, "Илиада", "Homer", "Әлем әдебиеті", -750, "English", "Троя соғысының эпикалық поэмасы.", "https://www.gutenberg.org/ebooks/6130"),
    (1727, "Одиссея", "Homer", "Әлем әдебиеті", -700, "English", "Одиссейдің еліне қайту сапары.", "https://www.gutenberg.org/ebooks/1727"),
    (36, "Әлем соғысы", "H. G. Wells", "Ғылым", 1898, "English", "Жерді басып алуға келген бөтен күштер туралы фантастика.", "https://www.gutenberg.org/ebooks/36"),
    (35, "Уақыт машинасы", "H. G. Wells", "Ғылым", 1895, "English", "Болашаққа сапар шеккен уақыт машинасы туралы роман.", "https://www.gutenberg.org/ebooks/35"),
    (2542, "Күрек және бақа", "Aesop", "Балалар әдебиеті", -600, "English", "Аңыздарда ақыл, адалдық және парасат туралы сабақтар.", "https://www.gutenberg.org/ebooks/2542"),
    (55, "Виенна оркестрінен байламдар", "Jane Austen", "Әлем әдебиеті", 1817, "English", "Жеке қадір-қасиет пен отбасы өмірі туралы роман.", "https://www.gutenberg.org/ebooks/55"),
]

GITHUB_REPOS = {
    84: "Frankenstein_84",
    1342: "Pride-and-Prejudice_1342",
    98: "A-Tale-of-Two-Cities_98",
    1661: "The-Adventures-of-Sherlock-Holmes_1661",
    74: "The-Adventures-of-Tom-Sawyer_74",
    76: "Adventures-of-Huckleberry-Finn_76",
    345: "Dracula_345",
    35: "The-Time-Machine_35",
    36: "The-War-of-the-Worlds_36",
    4300: "Ulysses_4300",
    6130: "The-Iliad_6130",
}

cursor = CONNECTION.cursor()


def download(url, destination):
    if destination.exists():
        return
    request = urllib.request.Request(url, headers={"User-Agent": "e-Library educational project"})
    with urllib.request.urlopen(request, timeout=30) as response:
        destination.write_bytes(response.read())


def make_cover(title, author, gutenberg_id, category):
    cover_name = "cover-%s.svg" % gutenberg_id
    cover_file = UPLOADS / cover_name
    safe_title = title.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    safe_author = author.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    safe_category = category.replace("&", "&amp;")
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="600" height="900">'
        '<rect width="600" height="900" fill="#173e32"/>'
        '<rect x="28" y="28" width="544" height="844" rx="20" fill="#f4efdc" stroke="#b8c7a5" stroke-width="8"/>'
        '<rect x="28" y="28" width="38" height="844" fill="#aabd93"/>'
        '<text x="300" y="120" text-anchor="middle" fill="#173e32" font-size="20" font-family="serif">E-LIBRARY</text>'
        '<text x="300" y="170" text-anchor="middle" fill="#66765d" font-size="16" font-family="sans-serif">'
        + safe_category +
        '</text>'
        '<text x="300" y="430" text-anchor="middle" fill="#173e32" font-size="46" font-family="Georgia,serif">'
        + safe_title +
        '</text>'
        '<text x="300" y="760" text-anchor="middle" fill="#6a4934" font-size="25" font-family="serif">'
        + safe_author +
        '</text>'
        '<text x="300" y="825" text-anchor="middle" fill="#66765d" font-size="15" font-family="sans-serif">Ашық кітап · Project Gutenberg</text>'
        '</svg>'
    )
    cover_file.write_text(svg, encoding="utf-8")
    return cover_name


try:
    cursor.execute(
        "INSERT IGNORE INTO categories(name) VALUES "
        "('Қазақ әдебиеті'),('Әлем әдебиеті'),('Фантастика'),('Детектив'),"
        "('Роман'),('Тарих'),('Философия'),('Психология'),('Ғылым'),"
        "('Балалар әдебиеті'),('Шытырман оқиғалар')"
    )

    for gutenberg_id, title, author, category, year, language, description, source in BOOKS:
        cursor.execute("SELECT id FROM categories WHERE name=%s", (category,))
        category_row = cursor.fetchone()
        if not category_row:
            cursor.execute("INSERT INTO categories(name) VALUES (%s)", (category,))
            category_id = cursor.lastrowid
        else:
            category_id = category_row[0]

        cursor.execute("SELECT id FROM books WHERE title=%s", (title,))
        existing = cursor.fetchone()
        if existing:
            book_id = existing[0]
        else:
            cursor.execute(
                "INSERT INTO books(title,category_id,published_year,description,"
                "language,license_name,source_url,price_kzt,is_free) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,0,1)",
                (
                    title,
                    category_id,
                    year if year > 0 else None,
                    description,
                    language,
                    "Project Gutenberg — Public Domain",
                    source,
                ),
            )
            book_id = cursor.lastrowid

        cursor.execute("INSERT IGNORE INTO authors(full_name) VALUES (%s)", (author,))
        cursor.execute("SELECT id FROM authors WHERE full_name=%s", (author,))
        author_id = cursor.fetchone()[0]
        cursor.execute("INSERT IGNORE INTO book_authors(book_id,author_id) VALUES (%s,%s)", (book_id, author_id))

        text_name = "gutenberg-%s.txt" % gutenberg_id
        text_file = UPLOADS / text_name
        try:
            downloaded = False
            github_repo = GITHUB_REPOS.get(gutenberg_id)
            if github_repo:
                try:
                    download(
                        "https://raw.githubusercontent.com/GITenberg/%s/master/%s-0.txt"
                        % (github_repo, gutenberg_id),
                        text_file,
                    )
                    downloaded = text_file.stat().st_size > 1000
                except Exception:
                    downloaded = False
            if not downloaded:
                download(
                    "https://www.gutenberg.org/cache/epub/%s/pg%s.txt" % (gutenberg_id, gutenberg_id),
                    text_file,
                )
            if text_file.stat().st_size > 1000:
                cursor.execute("UPDATE books SET text_path=%s,license_name=%s,source_url=%s WHERE id=%s",
                               (text_name, "Project Gutenberg — Public Domain", source, book_id))
        except Exception as exc:
            print("Text unavailable:", title, exc)

        cover_name = "gutenberg-%s.jpg" % gutenberg_id
        cover_file = UPLOADS / cover_name
        try:
            download("https://www.gutenberg.org/cache/epub/%s/pg%s.cover.medium.jpg" % (gutenberg_id, gutenberg_id), cover_file)
            if cover_file.stat().st_size > 100:
                cursor.execute("UPDATE books SET cover_path=%s WHERE id=%s", (cover_name, book_id))
        except Exception as exc:
            cover_name = make_cover(title, author, gutenberg_id, category)
            cursor.execute("UPDATE books SET cover_path=%s WHERE id=%s", (cover_name, book_id))
        time.sleep(0.2)

    CONNECTION.commit()
    print("20 заңды ашық кітапқа арналған деректер дайындалды.")
finally:
    cursor.close()
    CONNECTION.close()
