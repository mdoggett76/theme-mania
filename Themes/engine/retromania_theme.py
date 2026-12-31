"""Make Retro Mania use its theme that matches a Theme Mania theme.

  python -I engine/retromania_theme.py <library folder> <theme id>      e.g.  "D:\\Retro Mania\\Retro Mania Library" tm-aqua

Retro Mania keeps the id of the theme in use in its library database (library.db, table Setting, key "theme.id")
and reads it when it starts. Its Theme Mania themes have the ids tm-<slug> (tm-reactor, tm-aqua, ...).
The id "suite" there means that Retro Mania follows the suite theme (engine/catalogue.py sets that one): it is left.
Prints the id that was set before, so the setup script can note it for undoing.
"""
import os
import sqlite3
import sys

KEY = "theme.id"


def main(library, theme_id):
    db = os.path.join(library, "library.db")
    if not os.path.exists(db):
        sys.exit(f"Retro Mania's library database was not found: {db}")
    con = sqlite3.connect(db, timeout=15)
    try:
        row = con.execute("SELECT Value FROM Setting WHERE Key = ?", (KEY,)).fetchone()
        if not (row and row[0] == "suite"):
            with con:
                con.execute("INSERT INTO Setting (Key, Value) VALUES (?, ?) ON CONFLICT (Key) DO UPDATE SET Value = excluded.Value",
                            (KEY, theme_id))
    finally:
        con.close()
    print(f"previous={row[0] if row and row[0] else 'neon-arcade'}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
