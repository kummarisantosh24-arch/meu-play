import app

try:
    with app.get_db() as db:
        videos = db.execute(
            "SELECT * FROM videos"
        ).fetchall()

        print("SAVED VIDEOS:")

        for video in videos:
            print(dict(video))

        print("TOTAL VIDEOS:", len(videos))

except Exception as e:
    print("VIDEO DATABASE ERROR:", e)