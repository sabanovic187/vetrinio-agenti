"""Komande za server:
  docker compose exec studio python -m studio.admin create-admin <korisnik>   -> ispiše link pozivnice za admina
  docker compose exec studio python -m studio.admin invite <korisnik>         -> nova pozivnica (zaboravljena lozinka)
"""
import re
import sys

from . import auth, db


def main() -> None:
    if len(sys.argv) < 3 or sys.argv[1] not in ("create-admin", "invite"):
        print(__doc__)
        sys.exit(1)
    cmd, name = sys.argv[1], re.sub(r"[^a-z0-9_.-]", "", sys.argv[2].lower())
    u = db.one("SELECT id FROM users WHERE username = ?", (name,))
    if cmd == "create-admin":
        uid = u["id"] if u else db.ex("INSERT INTO users(username, is_admin) VALUES (?, 1)", (name,))
        db.ex("UPDATE users SET is_admin = 1 WHERE id = ?", (uid,))
    else:
        if not u:
            sys.exit("Nema korisnika " + name)
        uid = u["id"]
    print("Link za postavljanje lozinke (vrijedi 3 dana):")
    print(auth.new_invite(uid))


if __name__ == "__main__":
    main()
