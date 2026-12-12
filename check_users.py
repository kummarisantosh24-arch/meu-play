import app

try:
    with app.get_db() as db:
        users = db.execute(
            "SELECT id, email FROM users"
        ).fetchall()

        print("REGISTERED USERS:")

        for user in users:
            print(user["id"], user["email"])

        print("TOTAL USERS:", len(users))

except Exception as e:
    print("ERROR:", e)