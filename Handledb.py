import psycopg2
from psycopg2.extras import execute_batch


# change colum to array type, sql command.
# ALTER TABLE your_table_name
# ALTER COLUMN your_column_name TYPE text[]
# USING string_to_array(your_column_name, ',');

DB_PARAMS = {
    'dbname': 'kampanjmiddag',
    'user': 'sammy',
    'password': 'Sammydammy123',
    'host': 'db'
}

def create_db_connection():
    conn = psycopg2.connect(**DB_PARAMS)
    cursor = conn.cursor()
    return conn, cursor

def close_db_connection(conn, cursor):
    conn.commit()
    cursor.close()
    conn.close()

def setup_recipe(cursor):
    cursor.execute(f'''
    CREATE TABLE IF NOT EXISTS recipes (
        id SERIAL PRIMARY KEY,
        name TEXT NOT NULL UNIQUE,
        main_ingredient TEXT[] NOT NULL,
        ingredients TEXT NOT NULL,
        link TEXT NOT NULL,
        image_link TEXT,
        description TEXT
    )
    ''')

def setup_store(cursor):
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS products (
            id SERIAL PRIMARY KEY,
            name TEXT NOT NULL,
            price REAL NOT NULL,
            old_price REAL,
            category TEXT NOT NULL,
            store TEXT NOT NULL,
            link TEXT NOT NULL
        )
    ''')

def ensure_extensions(cursor):
    cursor.execute("CREATE EXTENSION IF NOT EXISTS unaccent;")
    cursor.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm;")

if __name__ == "__main__":

    conn, cursor = create_db_connection()

    ensure_extensions(cursor)

    setup_recipe(cursor)

    setup_store(cursor)

    close_db_connection(conn, cursor)
