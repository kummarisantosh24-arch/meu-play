import json
import os
import re
import tempfile
import unittest
from contextlib import ExitStack
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

import app
import database


class CreatorStudioTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        root = Path(self.temporary_directory.name)
        database_path = root / "videos.db"
        self.patches = ExitStack()
        self.addCleanup(self.patches.close)
        for target, attribute, value in (
            (app, "DB_PATH", database_path),
            (app, "BACKUP_DB_PATH", root / "videos_backup.db"),
            (app, "RECOVERED_DB_PATH", root / "videos_recovered.db"),
            (app, "STUDIO_ASSET_DIR", root / "creator_studio"),
            (database, "PRIMARY_DB", database_path),
            (database, "BACKUP_DB", root / "videos_backup.db"),
            (database, "RECOVERED_DB", root / "videos_recovered.db"),
            (database, "CORRUPT_DB", root / "videos.db.corrupt"),
        ):
            self.patches.enter_context(patch.object(target, attribute, value))
        self.patches.enter_context(patch.dict(os.environ, {"OPENAI_API_KEY": ""}))
        app.init_db()
        with app.get_db() as connection:
            self.user_ids = [
                connection.execute(
                    """
                    INSERT INTO users (username, email, password_hash)
                    VALUES (?, ?, ?)
                    """,
                    (f"studio-{index}", f"studio-{index}@example.test", "hash"),
                ).lastrowid
                for index in (1, 2)
            ]
            connection.executemany(
                """
                INSERT INTO terms_acceptances (user_id, policy_version)
                VALUES (?, ?)
                """,
                [(user_id, app.POLICY_VERSION) for user_id in self.user_ids],
            )
        self.client = app.app.test_client()
        self.csrf_token = "creator-studio-test-token"
        with self.client.session_transaction() as session:
            session["user_id"] = self.user_ids[0]
            session["csrf_token"] = self.csrf_token
        self.headers = {"X-CSRF-Token": self.csrf_token}

    def test_create_page_renders_studio_and_existing_navigation(self):
        response = self.client.get("/create")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Meu Play Creator Studio", response.data)
        self.assertIn(b"AI Video Editor", response.data)
        self.assertIn(b"creator_studio.css", response.data)
        self.assertIn(b"creator_studio.js", response.data)
        self.assertIn("📤".encode("utf-8"), response.data)
        self.assertIn(b'href="/mini-videos"', response.data)
        self.assertIn(b'href="/profile"', response.data)

    def test_homepage_create_button_is_accessible_and_opens_upload(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        markup = response.get_data(as_text=True)
        self.assertRegex(
            markup,
            r'<a class="home-create-button" href="/upload"'
            r'[^>]*aria-label="Create"[^>]*title="Create">',
        )
        self.assertIn('<svg class="home-create-icon"', markup)
        self.assertIn('d="M12 5v14M5 12h14"', markup)
        self.assertIn("🎤", markup)
        self.assertIn("Trending Videos", markup)
        self.assertIn("📈", markup)
        self.assertIn("Browse all videos →", markup)
        self.assertNotIn("ï¼‹", markup)
        self.assertNotIn("←—", markup)
        self.assertNotIn("←‘", markup)
        self.assertEqual(markup.count('class="home-create-button"'), 1)
        self.assertEqual(self.client.get("/upload").status_code, 200)

    def test_mini_videos_places_voice_controls_in_overflow_menu(self):
        response = self.client.get("/mini-videos")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b'<nav class="meu-app-nav"', response.data)
        self.assertIn(b'class="meu-settings-menu"', response.data)
        self.assertIn(b'id="voiceScrollToggle"', response.data)
        self.assertIn(b'href="/profile?tab=downloads#downloads"', response.data)
        self.assertNotIn(b'meu-category-bar', response.data)
        self.assertNotIn(b'Trending', response.data)

        bottom_navigation = response.data.split(
            b'<nav class="meu-app-nav"', maxsplit=1
        )[1].split(b"</nav>", maxsplit=1)[0]
        self.assertEqual(bottom_navigation.count(b'<a href='), 5)
        self.assertNotIn(b"Downloads", bottom_navigation)

    def test_projects_and_assets_are_private_and_reopenable(self):
        created = self.client.post(
            "/api/studio/projects",
            json={"title": "Launch edit", "state": {"asset_ids": [], "clips": []}},
            headers=self.headers,
        )
        self.assertEqual(created.status_code, 201)
        project_id = created.json["id"]
        listed = self.client.get("/api/studio/projects")
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(listed.json["projects"][0]["id"], project_id)

        image_bytes = b"\x89PNG\r\n\x1a\n" + b"\x00" * 8
        uploaded = self.client.post(
            "/api/studio/assets",
            data={"file": (BytesIO(image_bytes), "../cover.png")},
            headers=self.headers,
            content_type="multipart/form-data",
        )
        self.assertEqual(uploaded.status_code, 201)
        asset_id = uploaded.json["asset"]["id"]
        self.assertEqual(uploaded.json["asset"]["name"], "cover.png")

        saved = self.client.post(
            "/api/studio/projects",
            json={
                "id": project_id,
                "title": "Launch edit",
                "state": {"asset_ids": [asset_id], "photo_id": asset_id},
            },
            headers=self.headers,
        )
        self.assertEqual(saved.status_code, 200)
        reopened = self.client.get(f"/api/studio/projects/{project_id}")
        self.assertEqual(reopened.status_code, 200)
        self.assertEqual(reopened.json["project"]["title"], "Launch edit")
        media_response = self.client.get(
            reopened.json["project"]["assets"][0]["url"]
        )
        self.assertEqual(media_response.status_code, 200)
        self.assertEqual(media_response.data, image_bytes)
        media_response.close()

        detached = self.client.post(
            "/api/studio/projects",
            json={
                "id": project_id,
                "title": "Launch edit",
                "state": {"asset_ids": [], "clips": []},
            },
            headers=self.headers,
        )
        self.assertEqual(detached.status_code, 200)
        next_project = self.client.post(
            "/api/studio/projects",
            json={
                "title": "New cover",
                "state": {"asset_ids": [asset_id], "photo_id": asset_id},
            },
            headers=self.headers,
        )
        self.assertEqual(next_project.status_code, 201)
        reassigned = self.client.get(
            f"/api/studio/projects/{next_project.json['id']}"
        )
        self.assertEqual(
            reassigned.json["project"]["assets"][0]["id"],
            asset_id,
        )

        with self.client.session_transaction() as session:
            session["user_id"] = self.user_ids[1]
        self.assertEqual(
            self.client.get(f"/api/studio/projects/{project_id}").status_code,
            404,
        )
        self.assertEqual(
            self.client.get(f"/creator-studio/assets/{asset_id}").status_code,
            404,
        )

    def test_upload_and_project_writes_validate_files_and_csrf(self):
        rejected_file = self.client.post(
            "/api/studio/assets",
            data={"file": (BytesIO(b"not an image"), "cover.png")},
            headers=self.headers,
            content_type="multipart/form-data",
        )
        self.assertEqual(rejected_file.status_code, 400)

        rejected_extension = self.client.post(
            "/api/studio/assets",
            data={"file": (BytesIO(b"notes"), "notes.txt")},
            headers=self.headers,
            content_type="multipart/form-data",
        )
        self.assertEqual(rejected_extension.status_code, 400)

        missing_token = self.client.post(
            "/api/studio/projects",
            json={"title": "No token", "state": {}},
        )
        self.assertEqual(missing_token.status_code, 400)

    def test_create_video_publishes_to_the_public_feed_with_thumbnail(self):
        upload_dir = Path(self.temporary_directory.name) / "uploads"
        upload_dir.mkdir()
        moderation_result = {
            "done": True,
            "response": {
                "annotationResults": [
                    {"explicitAnnotation": {"frames": []}}
                ]
            },
        }
        with (
            patch.object(app, "UPLOAD_DIR", upload_dir),
            patch.dict(os.environ, {"MEUTUBE_MODERATION_WORKER": "1"}),
            patch.object(
                app.video_moderation,
                "thumbnail_contains_explicit_content",
                return_value=False,
            ),
            patch.object(
                app.video_moderation,
                "upload_for_moderation",
                return_value="projects/test/operations/creator",
            ),
            patch.object(
                app.video_moderation,
                "get_moderation_operation",
                return_value=moderation_result,
            ),
            patch.object(app.video_moderation, "delete_staged_video"),
        ):
            response = self.client.post(
                "/create-video",
                data={
                    "csrf_token": self.csrf_token,
                    "title": "Public creator upload",
                    "description": "Visible from the home feed",
                    "category": "education",
                    "video": (BytesIO(b"video bytes"), "creator.mp4"),
                    "thumbnail": (BytesIO(b"image bytes"), "cover.png"),
                },
                content_type="multipart/form-data",
            )
            self.assertEqual(response.status_code, 302)
            app.process_pending_moderation()

        with app.get_db() as connection:
            video = connection.execute(
                "SELECT id, filename, thumbnail, category FROM videos WHERE title = ?",
                ("Public creator upload",),
            ).fetchone()
            legacy_video = connection.execute(
                "SELECT 1 FROM user_videos WHERE title = ?",
                ("Public creator upload",),
            ).fetchone()

        self.assertIsNotNone(video)
        self.assertIsNone(legacy_video)
        self.assertEqual(video["category"], "education")
        self.assertEqual((upload_dir / video["filename"]).read_bytes(), b"video bytes")
        self.assertEqual((upload_dir / video["thumbnail"]).read_bytes(), b"image bytes")
        self.assertIn(b"Public creator upload", self.client.get("/").data)
        self.assertEqual(
            self.client.get(f"/watch/{video['id']}").status_code,
            200,
        )

    def test_existing_creator_videos_are_migrated_to_the_public_feed_once(self):
        with app.get_db() as connection:
            connection.execute(
                """
                INSERT INTO user_videos
                    (user_id, title, description, category, filename,
                     thumbnail, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    self.user_ids[0],
                    "Legacy creator upload",
                    "Previously stored outside the public feed",
                    "education",
                    "legacy-creator.mp4",
                    "legacy-cover.png",
                    "2026-01-01T00:00:00+00:00",
                ),
            )

        app.init_db()
        app.init_db()

        with app.get_db() as connection:
            migrated = connection.execute(
                """
                SELECT user_id, title, description, filename, thumbnail,
                       category
                FROM videos
                WHERE filename = ?
                """,
                ("legacy-creator.mp4",),
            ).fetchall()
        self.assertEqual(len(migrated), 1)
        self.assertEqual(
            tuple(migrated[0]),
            (
                self.user_ids[0],
                "Legacy creator upload",
                "Previously stored outside the public feed",
                "legacy-creator.mp4",
                "legacy-cover.png",
                "education",
            ),
        )

    def test_settings_history_preference_controls_future_watch_events(self):
        with app.get_db() as connection:
            video_ids = [
                connection.execute(
                    "INSERT INTO videos (title, filename) VALUES (?, ?)",
                    (f"History test {index}", f"history-{index}.mp4"),
                ).lastrowid
                for index in (1, 2)
            ]

        self.client.get(f"/watch/{video_ids[0]}")
        saved = self.client.post(
            "/settings/preferences",
            json={"save_history": False},
            headers=self.headers,
        )
        self.assertEqual(saved.status_code, 200)
        self.client.get(f"/watch/{video_ids[1]}")

        with app.get_db() as connection:
            history = connection.execute(
                "SELECT video_id FROM video_views ORDER BY video_id"
            ).fetchall()
        self.assertEqual([row["video_id"] for row in history], [video_ids[0]])

        invalid_token = self.client.post(
            "/settings/preferences",
            json={"save_history": True},
            headers={"X-CSRF-Token": "invalid"},
        )
        self.assertEqual(invalid_token.status_code, 400)

    def test_video_progress_migration_preserves_legacy_history(self):
        with app.get_db() as connection:
            video_id = connection.execute(
                "INSERT INTO videos (title, filename) VALUES (?, ?)",
                ("Legacy progress", "legacy-progress.mp4"),
            ).lastrowid
            connection.execute("DROP TABLE video_views")
            connection.execute(
                """
                CREATE TABLE video_views (
                    video_id INTEGER NOT NULL,
                    viewer_id TEXT NOT NULL,
                    viewed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (video_id, viewer_id),
                    FOREIGN KEY (video_id) REFERENCES videos(id) ON DELETE CASCADE
                )
                """
            )
            connection.execute(
                """
                INSERT INTO video_views (video_id, viewer_id, viewed_at)
                VALUES (?, ?, ?)
                """,
                (video_id, f"user:{self.user_ids[0]}", "2026-01-01 12:00:00"),
            )

        app.init_db()
        app.init_db()

        with app.get_db() as connection:
            migrated = connection.execute(
                """
                SELECT video_id, viewer_id, position_seconds,
                       duration_seconds, completed
                FROM video_views
                """
            ).fetchall()
        self.assertEqual(len(migrated), 1)
        self.assertEqual(
            tuple(migrated[0]),
            (video_id, f"user:{self.user_ids[0]}", 0, 0, 0),
        )

    def test_video_progress_api_is_scoped_validated_and_respects_privacy(self):
        with app.get_db() as connection:
            video_id = connection.execute(
                "INSERT INTO videos (title, filename) VALUES (?, ?)",
                ("Resume test", "resume-test.mp4"),
            ).lastrowid

        initial = self.client.get(f"/api/videos/{video_id}/progress")
        self.assertEqual(initial.status_code, 200)
        self.assertEqual(initial.json["position_seconds"], 0)
        self.assertTrue(initial.json["save_history"])

        rejected_csrf = self.client.post(
            f"/api/videos/{video_id}/progress",
            json={"position_seconds": 42, "duration_seconds": 100},
        )
        self.assertEqual(rejected_csrf.status_code, 400)

        rejected_position = self.client.post(
            f"/api/videos/{video_id}/progress",
            json={"position_seconds": 101, "duration_seconds": 100},
            headers=self.headers,
        )
        self.assertEqual(rejected_position.status_code, 400)

        saved = self.client.post(
            f"/api/videos/{video_id}/progress",
            json={"position_seconds": 42, "duration_seconds": 100},
            headers=self.headers,
        )
        self.assertEqual(saved.status_code, 200)
        self.assertTrue(saved.json["saved"])
        self.assertFalse(saved.json["completed"])

        other_client = app.app.test_client()
        with other_client.session_transaction() as session:
            session["user_id"] = self.user_ids[1]
            session["csrf_token"] = "other-viewer-token"
        other_initial = other_client.get(
            f"/api/videos/{video_id}/progress"
        )
        self.assertEqual(other_initial.json["position_seconds"], 0)
        other_completed = other_client.post(
            f"/api/videos/{video_id}/progress",
            json={"position_seconds": 96, "duration_seconds": 100},
            headers={"X-CSRF-Token": "other-viewer-token"},
        )
        self.assertTrue(other_completed.json["completed"])

        own_progress = self.client.get(
            f"/api/videos/{video_id}/progress"
        )
        self.assertEqual(own_progress.json["position_seconds"], 42)
        self.assertFalse(own_progress.json["completed"])

        with self.client.session_transaction() as session:
            session["save_history"] = False
        privacy_disabled = self.client.post(
            f"/api/videos/{video_id}/progress",
            json={"position_seconds": 55, "duration_seconds": 100},
            headers=self.headers,
        )
        self.assertFalse(privacy_disabled.json["saved"])
        unchanged = self.client.get(f"/api/videos/{video_id}/progress")
        self.assertEqual(unchanged.json["position_seconds"], 42)

    def test_homepage_displays_saved_progress_and_watch_page_has_pip_control(self):
        with app.get_db() as connection:
            video_id = connection.execute(
                "INSERT INTO videos (title, filename) VALUES (?, ?)",
                ("Progress card", "progress-card.mp4"),
            ).lastrowid
        self.client.post(
            f"/api/videos/{video_id}/progress",
            json={"position_seconds": 30, "duration_seconds": 60},
            headers=self.headers,
        )

        home = self.client.get("/")
        self.assertEqual(home.status_code, 200)
        self.assertIn(b'class="home-watch-progress"', home.data)
        self.assertIn(b"Playback progress is saved", home.data)

        watch = self.client.get(f"/watch/{video_id}")
        self.assertEqual(watch.status_code, 200)
        self.assertIn(b'id="pip-video"', watch.data)
        self.assertIn(b"/api/videos/", watch.data)

    def test_home_search_filters_combine_upload_period_and_sort_safely(self):
        with app.get_db() as connection:
            videos = {}
            for name, created_at in (
                ("old", "date('now', '-20 days')"),
                ("popular", "date('now', '-2 days')"),
                ("liked", "date('now', '-1 day')"),
            ):
                videos[name] = connection.execute(
                    f"""
                    INSERT INTO videos (title, filename, created_at)
                    VALUES (?, ?, {created_at})
                    """,
                    (f"Filter result {name}", f"filter-{name}.mp4"),
                ).lastrowid

            for name, count in (("old", 10), ("popular", 5), ("liked", 2)):
                connection.executemany(
                    "INSERT INTO video_views (video_id, viewer_id) VALUES (?, ?)",
                    [
                        (videos[name], f"filter-view-{name}-{index}")
                        for index in range(count)
                    ],
                )
            connection.executemany(
                "INSERT INTO video_likes (video_id, viewer_id) VALUES (?, ?)",
                [
                    (videos["old"], "filter-like-old"),
                    (videos["popular"], "filter-like-popular"),
                ] + [
                    (videos["liked"], f"filter-like-liked-{index}")
                    for index in range(4)
                ],
            )

        def result_ids(query):
            response = self.client.get(query)
            self.assertEqual(response.status_code, 200)
            markup = response.get_data(as_text=True)
            main_grid = re.search(
                r'<div class="home-video-grid" data-home-video-grid>(.*?)</section>',
                markup,
                re.DOTALL,
            )
            self.assertIsNotNone(main_grid)
            return [
                int(video_id)
                for video_id in re.findall(
                    r'<article class="home-video-card" id="video-(\d+)"',
                    main_grid.group(1),
                )
            ]

        self.assertEqual(
            result_ids("/?q=Filter%20result&period=week&sort=views"),
            [videos["popular"], videos["liked"]],
        )
        self.assertEqual(
            result_ids("/?q=Filter%20result&period=week&sort=likes"),
            [videos["liked"], videos["popular"]],
        )
        self.assertEqual(
            result_ids("/?q=Filter%20result&sort=oldest"),
            [videos["old"], videos["popular"], videos["liked"]],
        )
        self.assertEqual(
            result_ids("/?q=Filter%20result&period=month"),
            [videos["liked"], videos["popular"], videos["old"]],
        )

    def test_home_filters_render_without_breaking_existing_search(self):
        response = self.client.get(
            "/?q=example&sort=likes&period=week&category=education"
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Advanced search filters", response.data)
        self.assertIn(b'<option value="likes" selected>', response.data)
        self.assertIn(b'<option value="week" selected>', response.data)
        self.assertIn(b'name="q" value="example"', response.data)
        invalid = self.client.get("/?sort=missing&period=invalid")
        self.assertEqual(invalid.status_code, 200)
        self.assertIn(b'<option value="newest" selected>', invalid.data)
        self.assertIn(b'<option value="any" selected>', invalid.data)

    def test_clear_watch_history_deletes_only_current_viewer_history(self):
        with app.get_db() as connection:
            video_ids = [
                connection.execute(
                    "INSERT INTO videos (title, filename) VALUES (?, ?)",
                    (f"Clear history test {index}", f"clear-history-{index}.mp4"),
                ).lastrowid
                for index in (1, 2, 3)
            ]
            connection.executemany(
                "INSERT INTO video_views (video_id, viewer_id) VALUES (?, ?)",
                [
                    (video_ids[0], f"user:{self.user_ids[0]}"),
                    (video_ids[1], f"user:{self.user_ids[0]}"),
                    (video_ids[2], f"user:{self.user_ids[1]}"),
                ],
            )

        rejected = self.client.post("/history/clear")
        self.assertEqual(rejected.status_code, 400)

        cleared = self.client.post("/history/clear", headers=self.headers)
        self.assertEqual(cleared.status_code, 200)
        self.assertEqual(cleared.json["deleted"], 2)

        with app.get_db() as connection:
            remaining = connection.execute(
                "SELECT video_id, viewer_id FROM video_views"
            ).fetchall()
        self.assertEqual(
            [(row["video_id"], row["viewer_id"]) for row in remaining],
            [(video_ids[2], f"user:{self.user_ids[1]}")],
        )

    def test_settings_navigation_and_upload_forms_are_available_and_protected(self):
        settings = self.client.get("/profile?tab=settings")
        self.assertEqual(settings.status_code, 200)
        for category in (
            b"settings-creator",
            b"settings-subscriptions",
            b"settings-notifications",
            b"settings-privacy",
        ):
            self.assertIn(category, settings.data)
        self.assertIn(b'id="clearWatchHistory"', settings.data)
        self.assertIn(b"Manage membership", settings.data)
        settings_markup = settings.get_data(as_text=True)
        self.assertRegex(
            settings_markup,
            r'<section id="profile-panel"[^>]*\shidden>',
        )
        self.assertRegex(
            settings_markup,
            r'<section id="downloads-panel"[^>]*\shidden>',
        )
        self.assertNotRegex(
            settings_markup,
            r'<section id="settings-panel"[^>]*\shidden>',
        )

        upload = self.client.get("/upload")
        self.assertEqual(upload.status_code, 200)
        self.assertIn(
            b'name="csrf_token" value="creator-studio-test-token"',
            upload.data,
        )
        self.assertEqual(self.client.post("/upload").status_code, 400)
        self.assertEqual(
            self.client.post("/mini-videos/upload").status_code,
            400,
        )
        self.assertEqual(self.client.post("/create-video").status_code, 400)

    def test_backup_creation_is_reviewer_only_csrf_protected_and_hides_path(self):
        self.assertEqual(
            self.client.get("/generate_backup").status_code,
            403,
        )
        backup_path = Path(self.temporary_directory.name) / "videos_backup.db"
        with (
            patch.object(
                app,
                "_ad_reviewers",
                return_value={"studio-1@example.test"},
            ),
            patch.object(app, "generate_backup", return_value=backup_path),
        ):
            form = self.client.get("/generate_backup")
            self.assertEqual(form.status_code, 200)
            self.assertIn(b'name="csrf_token"', form.data)
            self.assertEqual(
                self.client.post("/generate_backup").status_code,
                400,
            )
            response = self.client.post(
                "/generate_backup",
                data={"csrf_token": self.csrf_token},
            )

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"videos_backup.db", response.data)
        self.assertNotIn(str(backup_path.parent).encode(), response.data)

    def test_account_mutations_require_csrf_and_bad_password_message_is_correct(self):
        self.assertEqual(
            self.client.post("/login", data={"email": "user@example.test"}).status_code,
            400,
        )
        self.assertEqual(self.client.get("/logout").status_code, 405)
        self.assertEqual(
            self.client.post("/profile/password", data={}).status_code,
            400,
        )

        with app.get_db() as connection:
            connection.execute(
                "UPDATE users SET password_hash = ? WHERE id = ?",
                (app.hash_password("current-password"), self.user_ids[0]),
            )
        response = self.client.post(
            "/profile/password",
            data={
                "csrf_token": self.csrf_token,
                "current_password": "current-password",
                "new_password": "short",
                "confirm_password": "short",
            },
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"New password must be between 8 and 1024 characters.", response.data)

    def test_ai_text_route_reports_unconfigured_provider(self):
        response = self.client.post(
            "/api/studio/ai",
            json={"action": "titles", "prompt": "A launch video"},
            headers=self.headers,
        )

        self.assertEqual(response.status_code, 503)
        self.assertIn("OPENAI_API_KEY", response.json["error"])

    def test_ai_provider_rejects_non_local_http_endpoints(self):
        with patch.dict(
            os.environ,
            {
                "OPENAI_API_KEY": "test-key",
                "OPENAI_API_URL": "http://ai-provider.example.test/v1/chat/completions",
            },
        ):
            response = self.client.post(
                "/api/studio/ai",
                json={"action": "titles", "prompt": "A launch video"},
                headers=self.headers,
            )

        self.assertEqual(response.status_code, 503)
        self.assertIn("HTTPS", response.json["error"])

    def test_ai_provider_redirects_are_not_followed(self):
        handler = app._StudioNoRedirectHandler()

        self.assertIsNone(
            handler.redirect_request(
                None,
                None,
                302,
                "Found",
                {},
                "https://attacker.example.test/collect",
            )
        )

    def test_ai_text_uses_server_credentials_and_returns_provider_text(self):
        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def read(self, _limit):
                return json.dumps({
                    "choices": [{"message": {"content": "Five launch titles"}}]
                }).encode("utf-8")

        with (
            patch.dict(
                os.environ,
                {
                    "OPENAI_API_KEY": "server-only-test-key",
                    "OPENAI_API_URL": "https://ai-provider.example.test/v1/chat/completions",
                },
            ),
            patch.object(
                app,
                "_studio_open_ai_request",
                return_value=FakeResponse(),
            ) as provider,
        ):
            response = self.client.post(
                "/api/studio/ai",
                json={"action": "titles", "prompt": "A launch video"},
                headers=self.headers,
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["text"], "Five launch titles")
        self.assertNotIn("server-only-test-key", response.get_data(as_text=True))
        request = provider.call_args.args[0]
        self.assertEqual(
            request.get_header("Authorization"),
            "Bearer server-only-test-key",
        )

    def test_creator_apis_require_sign_in(self):
        with self.client.session_transaction() as session:
            session.clear()

        response = self.client.get("/api/studio/projects")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json["error"], "Sign in to use Creator Studio.")


if __name__ == "__main__":
    unittest.main()
