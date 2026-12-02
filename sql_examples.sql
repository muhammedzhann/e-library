USE elibrary;

-- Жанр және кітабы
SELECT c.name AS category, b.title
FROM categories c
JOIN books b ON b.category_id=c.id
ORDER BY c.name, b.title;

-- Кітап авторлары
SELECT b.title, GROUP_CONCAT(a.full_name SEPARATOR ', ') AS authors
FROM books b
JOIN book_authors ba ON ba.book_id=b.id
JOIN authors a ON a.id=ba.author_id
GROUP BY b.id, b.title
ORDER BY b.title;

-- Оқырмандар оқу кітаптарының тізімі
SELECT u.full_name, b.title, ul.status, rp.percent
FROM users u
JOIN user_library ul ON ul.user_id=u.id
JOIN books b ON b.id=ul.book_id
LEFT JOIN reading_progress rp ON rp.user_id=u.id AND rp.book_id=b.id
ORDER BY u.full_name, rp.updated_at DESC;

-- Ең көп сатылған кітаптар
SELECT b.title, COUNT(*) purchases_count, SUM(p.price) revenue
FROM purchases p
JOIN books b ON b.id=p.book_id
GROUP BY b.id, b.title
ORDER BY purchases_count DESC;

-- Жалпы табыс
SELECT COALESCE(SUM(total),0) AS total_revenue
FROM orders
WHERE status='paid';
