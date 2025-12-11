import sqlite3
import logging

class Database:
    def __init__(self, db_file="santa.db"):
        self.connection = sqlite3.connect(db_file)
        self.cursor = self.connection.cursor()
        self.create_tables()
        self.migrate_tables()

    def create_tables(self):
        with self.connection:
            self.cursor.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    user_id INTEGER PRIMARY KEY,
                    username TEXT,
                    full_name TEXT,
                    wishlist TEXT,
                    photo_id TEXT,
                    target_id INTEGER
                )
            """)

    def migrate_tables(self):
        # Check if photo_id column exists, if not - add it
        self.cursor.execute("PRAGMA table_info(users)")
        columns = [info[1] for info in self.cursor.fetchall()]
        if "photo_id" not in columns:
            try:
                with self.connection:
                    self.cursor.execute("ALTER TABLE users ADD COLUMN photo_id TEXT")
                logging.info("Migrated DB: added photo_id column")
            except Exception as e:
                logging.error(f"Migration error: {e}")

    def add_user(self, user_id, username, full_name, wishlist, photo_id=None):
        with self.connection:
            # Upsert logic: if user exists, update their wishlist/info
            self.cursor.execute("""
                INSERT INTO users (user_id, username, full_name, wishlist, photo_id)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    username=excluded.username,
                    full_name=excluded.full_name,
                    wishlist=excluded.wishlist,
                    photo_id=excluded.photo_id
            """, (user_id, username, full_name, wishlist, photo_id))

    def get_all_users(self):
        self.cursor.execute("SELECT user_id, username, full_name, wishlist, photo_id FROM users")
        return self.cursor.fetchall()

    def set_target(self, user_id, target_id):
        with self.connection:
            self.cursor.execute("UPDATE users SET target_id = ? WHERE user_id = ?", (target_id, user_id))

    def get_user(self, user_id):
        self.cursor.execute("SELECT user_id, username, full_name, wishlist, photo_id, target_id FROM users WHERE user_id = ?", (user_id,))
        return self.cursor.fetchone()

    def close(self):
        self.connection.close()
