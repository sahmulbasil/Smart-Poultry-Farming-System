import mysql.connector
import pandas as pd

from datetime import (
    datetime,
    timedelta
)

import os

# =========================
# CONFIG
# =========================

DB_CONFIG = {

    "host": "127.0.0.1",

    "user": "iot_user",

    "password": "12345",

    "database": "iot_db"
}

TABLE_NAME = "actuator_history"

FOLDER_NAME = "log_aktuator"

# =========================
# BUAT FOLDER
# =========================

if not os.path.exists(
    FOLDER_NAME
):

    os.makedirs(
        FOLDER_NAME
    )

    print(
        f"Folder '{FOLDER_NAME}' dibuat"
    )

# =========================
# TANGGAL KEMARIN
# =========================

yesterday = (
    datetime.now()
    - timedelta(days=1)
)

date_str = yesterday.strftime(
    '%Y-%m-%d'
)

print(
    "Backup tanggal:",
    date_str
)

# =========================
# CONNECT MYSQL
# =========================

db = mysql.connector.connect(
    **DB_CONFIG
)

cursor = db.cursor(
    dictionary=True
)

# =========================
# AMBIL DATA
# =========================

query = f"""
SELECT *
FROM {TABLE_NAME}
WHERE DATE(created_at) = %s
"""

cursor.execute(
    query,
    (date_str,)
)

rows = cursor.fetchall()

if not rows:

    print(
        "Tidak ada data"
    )

    cursor.close()

    db.close()

    exit()

# =========================
# SAVE CSV
# =========================

df = pd.DataFrame(rows)

filename = (
    f"{FOLDER_NAME}/"
    f"backup_{date_str}_{datetime.now().strftime('%H%M%S')}.csv"
)

try:

    df.to_csv(
        filename,
        index=False
    )

    print(
        f"Saved: {filename}"
    )

except Exception as e:

    print(
        f"CSV Save Error: {e}"
    )

    cursor.close()

    db.close()

    exit()

# =========================
# VALIDASI
# =========================

if len(rows) < 5:

    print(
        "Data terlalu sedikit"
    )

    cursor.close()

    db.close()

    exit()

# =========================
# DELETE MYSQL
# =========================

delete_query = f"""
DELETE
FROM {TABLE_NAME}
WHERE created_at <
DATE_SUB(
    NOW(),
    INTERVAL 3 DAY
)
"""

cursor.execute(
    delete_query
)

deleted_rows = cursor.rowcount

db.commit()

print(
    f"Deleted {deleted_rows} rows older than 3 days"
)

# =========================
# CLOSE
# =========================

cursor.close()

db.close()

print(
    "SELESAI"
)