import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

import app
import database


class SeoTests(unittest.TestCase):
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
            (database, "PRIMARY_DB", database_path),
            (database, "BACKUP_DB", root / "videos_backup.db"),
            (database, "RECOVERED_DB", root / "videos_recovered.db"),
            (database, "CORRUPT_DB", root / "videos.db.corrupt"),
        ):
            self.patches.enter_context(patch.object(target, attribute, value))
        app.init_db()
        self.client = app.app.test_client()

    def test_homepage_contains_canonical_metadata_and_optional_verification(self):
        with patch.dict(
            app.os.environ,
            {"GOOGLE_SITE_VERIFICATION": "AbCdEf1234567890_-XYZ987654321"},
            clear=False,
        ):
            response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        markup = response.get_data(as_text=True)
        self.assertIn(
            "<title>Meu Play – Watch, Share and Discover Videos</title>",
            markup,
        )
        self.assertIn(
            '<meta name="google-site-verification" '
            'content="AbCdEf1234567890_-XYZ987654321">',
            markup,
        )
        self.assertIn(
            '<meta name="robots" content="index, follow">',
            markup,
        )
        self.assertIn(
            '<link rel="canonical" href="https://meu-tube.onrender.com/">',
            markup,
        )
        self.assertIn('<meta property="og:type" content="website">', markup)

    def test_invalid_verification_token_is_not_rendered(self):
        with patch.dict(
            app.os.environ,
            {"GOOGLE_SITE_VERIFICATION": "<script>alert(1)</script>"},
            clear=False,
        ):
            response = self.client.get("/")

        markup = response.get_data(as_text=True)
        self.assertNotIn('name="google-site-verification"', markup)

    def test_robots_and_sitemap_are_public_and_canonical(self):
        robots = self.client.get("/robots.txt")
        self.assertEqual(robots.status_code, 200)
        self.assertEqual(robots.mimetype, "text/plain")
        robots_text = robots.get_data(as_text=True)
        self.assertIn("Allow: /", robots_text)
        self.assertIn("Disallow: /profile", robots_text)
        self.assertIn(
            "Sitemap: https://meu-tube.onrender.com/sitemap.xml",
            robots_text,
        )

        sitemap = self.client.get("/sitemap.xml")
        self.assertEqual(sitemap.status_code, 200)
        self.assertEqual(sitemap.mimetype, "application/xml")
        sitemap_xml = sitemap.get_data(as_text=True)
        self.assertIn("<loc>https://meu-tube.onrender.com/</loc>", sitemap_xml)
        self.assertIn(
            "<loc>https://meu-tube.onrender.com/privacy-policy</loc>",
            sitemap_xml,
        )
        self.assertNotIn("/premium", sitemap_xml)
        self.assertNotIn("/login", sitemap_xml)

    def test_private_profile_has_noindex_header(self):
        response = self.client.get("/profile")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.headers.get("X-Robots-Tag"),
            "noindex, nofollow",
        )
