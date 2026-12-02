USE elibrary;

ALTER TABLE books
  ADD COLUMN IF NOT EXISTS cover_path VARCHAR(255) NULL,
  ADD COLUMN IF NOT EXISTS text_path VARCHAR(255) NULL,
  ADD COLUMN IF NOT EXISTS language VARCHAR(50) NOT NULL DEFAULT 'Қазақ',
  ADD COLUMN IF NOT EXISTS license_name VARCHAR(150) NULL,
  ADD COLUMN IF NOT EXISTS source_url VARCHAR(500) NULL,
  ADD COLUMN IF NOT EXISTS price_kzt DECIMAL(10,2) NOT NULL DEFAULT 0,
  ADD COLUMN IF NOT EXISTS is_free TINYINT(1) NOT NULL DEFAULT 1,
  ADD COLUMN IF NOT EXISTS average_rating DECIMAL(3,2) NOT NULL DEFAULT 0;

CREATE TABLE IF NOT EXISTS user_library (
  id INT PRIMARY KEY AUTO_INCREMENT,
  user_id INT NOT NULL,
  book_id INT NOT NULL,
  status ENUM('planned','reading','completed') NOT NULL DEFAULT 'planned',
  started_at DATETIME NULL,
  completed_at DATETIME NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_user_library(user_id,book_id),
  FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
  FOREIGN KEY(book_id) REFERENCES books(id) ON DELETE CASCADE,
  INDEX idx_library_status(user_id,status)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS reading_progress (
  id INT PRIMARY KEY AUTO_INCREMENT,
  user_id INT NOT NULL,
  book_id INT NOT NULL,
  chapter_id INT NULL,
  page INT NOT NULL DEFAULT 1,
  percent TINYINT UNSIGNED NOT NULL DEFAULT 0,
  theme VARCHAR(20) NOT NULL DEFAULT 'light',
  font_size TINYINT UNSIGNED NOT NULL DEFAULT 18,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  UNIQUE KEY uq_reading_user_book(user_id,book_id),
  FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
  FOREIGN KEY(book_id) REFERENCES books(id) ON DELETE CASCADE,
  INDEX idx_progress_updated(updated_at)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS book_chapters (
  id INT PRIMARY KEY AUTO_INCREMENT,
  book_id INT NOT NULL,
  title VARCHAR(255) NOT NULL,
  position INT UNSIGNED NOT NULL DEFAULT 1,
  content TEXT NULL,
  FOREIGN KEY(book_id) REFERENCES books(id) ON DELETE CASCADE,
  UNIQUE KEY uq_book_chapter(book_id,position),
  INDEX idx_chapter_book(book_id,position)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS cart_items (
  id INT PRIMARY KEY AUTO_INCREMENT,
  user_id INT NOT NULL,
  book_id INT NOT NULL,
  quantity INT UNSIGNED NOT NULL DEFAULT 1,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_cart_user_book(user_id,book_id),
  FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
  FOREIGN KEY(book_id) REFERENCES books(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS orders (
  id INT PRIMARY KEY AUTO_INCREMENT,
  order_number VARCHAR(40) UNIQUE NOT NULL,
  user_id INT NOT NULL,
  total DECIMAL(10,2) NOT NULL DEFAULT 0,
  status ENUM('pending','paid','cancelled') NOT NULL DEFAULT 'pending',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
  INDEX idx_orders_user(created_at)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS order_items (
  id INT PRIMARY KEY AUTO_INCREMENT,
  order_id INT NOT NULL,
  book_id INT NOT NULL,
  unit_price DECIMAL(10,2) NOT NULL,
  quantity INT UNSIGNED NOT NULL DEFAULT 1,
  FOREIGN KEY(order_id) REFERENCES orders(id) ON DELETE CASCADE,
  FOREIGN KEY(book_id) REFERENCES books(id),
  UNIQUE KEY uq_order_book(order_id,book_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS payments (
  id INT PRIMARY KEY AUTO_INCREMENT,
  order_id INT NOT NULL,
  provider VARCHAR(50) NOT NULL DEFAULT 'Test Payment',
  amount DECIMAL(10,2) NOT NULL,
  status ENUM('pending','succeeded','failed') NOT NULL DEFAULT 'pending',
  transaction_ref VARCHAR(100) NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY(order_id) REFERENCES orders(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS purchases (
  id INT PRIMARY KEY AUTO_INCREMENT,
  user_id INT NOT NULL,
  book_id INT NOT NULL,
  order_id INT NOT NULL,
  price DECIMAL(10,2) NOT NULL,
  purchased_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_purchase(user_id,book_id,order_id),
  FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
  FOREIGN KEY(book_id) REFERENCES books(id),
  FOREIGN KEY(order_id) REFERENCES orders(id) ON DELETE CASCADE,
  INDEX idx_purchase_user(purchased_at)
) ENGINE=InnoDB;
