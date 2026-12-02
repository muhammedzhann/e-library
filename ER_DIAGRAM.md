# ER диаграммасы

```mermaid
erDiagram
    ROLES ||--o{ USERS : grants
    USERS ||--o{ FAVORITES : saves
    BOOKS ||--o{ FAVORITES : is_saved
    USERS ||--o{ REVIEWS : writes
    BOOKS ||--o{ REVIEWS : receives
    USERS ||--o{ BORROWINGS : borrows
    BOOKS ||--o{ BORROWINGS : is_borrowed
    CATEGORIES ||--o{ BOOKS : groups
    BOOKS ||--o{ BOOK_AUTHORS : has
    AUTHORS ||--o{ BOOK_AUTHORS : writes
    USERS ||--o{ USER_LIBRARY : owns
    BOOKS ||--o{ USER_LIBRARY : included
    USERS ||--o{ READING_PROGRESS : tracks
    BOOKS ||--o{ READING_PROGRESS : tracked
    BOOKS ||--o{ BOOK_CHAPTERS : contains
    USERS ||--o{ CART_ITEMS : adds
    BOOKS ||--o{ CART_ITEMS : included
    USERS ||--o{ ORDERS : places
    ORDERS ||--o{ ORDER_ITEMS : includes
    BOOKS ||--o{ ORDER_ITEMS : included
    ORDERS ||--o{ PAYMENTS : paid_by
    USERS ||--o{ PURCHASES : buys
    BOOKS ||--o{ PURCHASES : purchased
    ORDERS ||--o{ PURCHASES : records
```
