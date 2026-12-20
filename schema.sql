CREATE TABLE IF NOT EXISTS branches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    city TEXT NOT NULL,
    street TEXT NOT NULL,
    house TEXT NOT NULL,
    apartment TEXT NOT NULL DEFAULT '',
    phone TEXT NOT NULL,
    work_hours TEXT NOT NULL,
    photo TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS animals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    branch_id INTEGER NOT NULL,
    species TEXT NOT NULL,
    species_label TEXT NOT NULL,
    name TEXT NOT NULL,
    age_months INTEGER NOT NULL DEFAULT 0,
    gender TEXT NOT NULL DEFAULT 'Не указан',
    description TEXT NOT NULL,
    photo TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'available' CHECK (status IN ('available', 'adopted')),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (branch_id) REFERENCES branches (id) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS adoption_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    animal_id INTEGER NOT NULL,
    full_name TEXT NOT NULL,
    phone TEXT NOT NULL,
    email TEXT NOT NULL DEFAULT '',
    preferred_contact TEXT NOT NULL DEFAULT 'Телефон',
    comment TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'new' CHECK (status IN ('new', 'review', 'closed')),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (animal_id) REFERENCES animals (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL
);

INSERT OR IGNORE INTO branches (
    id, name, city, street, house, apartment, phone, work_hours, photo, description
) VALUES
    (1, 'Приют «Тёплый хвост»', 'Москва', 'ул. Лесная', 'д. 12', 'кв. 1', '+7 (495) 111-22-33', 'Пн–Вс 10:00–20:00', '', 'Основной городской приют для кошек и собак.'),
    (2, 'Центр «Второй шанс»', 'Москва', 'пр. Мира', 'д. 84', '', '+7 (495) 444-55-66', 'Вт–Вс 11:00–19:00', '', 'Филиал рядом с парком, удобно приезжать на знакомство.'),
    (3, 'Конный двор «Грива»', 'Казань', 'ул. Заречная', 'д. 5', '', '+7 (843) 555-01-20', 'Ср–Вс 09:00–18:00', '', 'Подопечные лошади, пони и фермерские животные.'),
    (4, 'Приют «Северный дом»', 'Санкт-Петербург', 'Невский пр.', 'д. 102', 'оф. 4', '+7 (812) 777-88-99', 'Пн–Сб 10:00–19:00', '', 'Уютный филиал с зоной реабилитации.');