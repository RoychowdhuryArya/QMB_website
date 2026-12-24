"""Run with: python -m unittest
Set DATABASE_URL to an empty throwaway Postgres to test that path as well."""
import io
import os
import tempfile
import unittest
from contextlib import closing
from unittest import mock

os.environ["QMB_DATA_DIR"] = tempfile.mkdtemp()
os.environ["QMB_ADMIN_USER"] = "tester"
os.environ["QMB_ADMIN_PASS"] = "local-test-only"
import app as qmb  # noqa: E402

FORM = "https://docs.google.com/forms/d/e/abc123/viewform?usp=sharing"


class SiteTest(unittest.TestCase):
    def setUp(self):
        with closing(qmb.db()) as con, con:
            qmb.set_meta(con, "_failed_logins", "{}")
        self.guest = qmb.app.test_client()
        self.admin = qmb.app.test_client()
        r = self.admin.post("/api/login", json={"username": "tester", "password": "local-test-only"})
        self.assertEqual(r.status_code, 200)

    def add_quiz(self, **fields):
        r = self.admin.post("/api/upcoming", data={"title": "Quiz", **fields})
        self.assertEqual(r.status_code, 201, r.text)
        self.addCleanup(self.admin.delete, f"/api/upcoming/{r.json['id']}")
        return r.json["id"]

    def seen(self, client, item_id, kind="upcoming"):
        return next((i for i in client.get(f"/api/{kind}").json if i["id"] == item_id), None)

    def test_seeded_and_page_renders(self):
        self.assertEqual(len(self.guest.get("/api/past").json), 4)
        self.assertEqual(len(self.guest.get("/api/team").json), 6)
        page = self.guest.get("/").text
        self.assertIn("<strong>9th April, 2008</strong>", page)

    def test_guest_cannot_write(self):
        for method, url in [("post", "/api/team"), ("put", "/api/team/1"), ("delete", "/api/team/1"),
                            ("post", "/api/settings"), ("get", "/api/settings"), ("post", "/api/password"),
                            ("post", "/api/upcoming/1/mode"), ("post", "/api/team/1/move"),
                            ("post", "/api/team/1/visible")]:
            self.assertEqual(getattr(self.guest, method)(url).status_code, 401, url)

    def test_old_public_password_and_lockout(self):
        bad = {"username": "qmb_admin", "password": "quizmaniac2024"}
        for _ in range(10):
            self.assertEqual(self.guest.post("/api/login", json=bad).status_code, 401)
        self.assertEqual(self.guest.post("/api/login", json=bad).status_code, 429)

    def test_cross_site_write_blocked(self):
        r = self.admin.post("/api/team", data={"name": "x"}, headers={"Sec-Fetch-Site": "cross-site"})
        self.assertEqual(r.status_code, 403)

    def test_form_link_secret_until_live(self):
        i = self.add_quiz(form_link=FORM)
        self.assertNotIn("form_link", self.seen(self.guest, i))
        self.assertEqual(self.seen(self.admin, i)["form_link"], FORM)
        self.admin.post(f"/api/upcoming/{i}/mode", json={"mode": "live"})
        q = self.seen(self.guest, i)
        self.assertEqual((q["status"], q["form_link"]), ("live", FORM))
        self.assertEqual(q["embed_link"], FORM.replace("usp=sharing", "embedded=true"))
        self.admin.post(f"/api/upcoming/{i}/mode", json={"mode": "closed"})
        self.assertNotIn("form_link", self.seen(self.guest, i))

    def test_schedule(self):
        q = {"mode": "schedule", "starts_at": "2027-01-10T18:00", "ends_at": "2027-01-10T19:00"}
        for now, want in [("17:59", "upcoming"), ("18:00", "live"), ("18:59", "live"), ("19:00", "closed")]:
            self.assertEqual(qmb.quiz_status(q, f"2027-01-10T{now}"), want)

    def test_quiz_validation(self):
        bad = [{"title": ""}, {"reg_link": "javascript:alert(1)"}, {"form_link": "https://evil.example/forms/viewform"},
               {"form_link": "https://docs.google.com/forms/d/abc/edit"}, {"starts_at": "2027-01-10T18:00"},
               {"form_link": FORM, "starts_at": "2027-01-10T18:00", "ends_at": "2027-01-10T17:00"}]
        for fields in bad:
            r = self.admin.post("/api/upcoming", data={"title": "Quiz", **fields})
            self.assertEqual(r.status_code, 400, fields)
        i = self.add_quiz()
        self.assertEqual(self.admin.post(f"/api/upcoming/{i}/mode", json={"mode": "live"}).status_code, 400)

    def test_short_link(self):
        with mock.patch.object(qmb, "resolve_short_form", return_value=FORM):
            i = self.add_quiz(form_link="https://forms.gle/xyz")
        self.assertEqual(self.seen(self.admin, i)["form_link"], FORM)
        self.assertEqual(qmb.embed_link("https://forms.gle/xyz"), "")

    def test_edit_hide_move(self):
        a, b = self.add_quiz(), self.add_quiz()
        self.admin.put(f"/api/upcoming/{a}", data={"title": "Renamed"})
        self.assertEqual(self.seen(self.guest, a)["title"], "Renamed")
        self.admin.post(f"/api/upcoming/{b}/move", json={"direction": "up"})
        ids = [i["id"] for i in self.guest.get("/api/upcoming").json]
        self.assertLess(ids.index(b), ids.index(a))
        self.admin.post(f"/api/upcoming/{a}/visible", json={"visible": False})
        self.assertIsNone(self.seen(self.guest, a))
        self.assertFalse(self.seen(self.admin, a)["visible"])

    def test_photos(self):
        up = lambda n: (io.BytesIO(b"img"), n)
        r = self.admin.post("/api/past", data={"title": "E", "photos": [up("a.jpg"), up("b.png")]})
        i = r.json["id"]
        first, second = self.seen(self.guest, i, "past")["photos"]
        self.assertEqual(self.guest.get(first).status_code, 200)
        self.admin.put(f"/api/past/{i}", data={"title": "E", "remove_photos": first})
        self.assertEqual(self.seen(self.guest, i, "past")["photos"], [second])
        self.assertEqual(self.guest.get(first).status_code, 404)
        self.admin.delete(f"/api/past/{i}")
        self.assertEqual(self.guest.get(second).status_code, 404)
        r = self.admin.post("/api/past", data={"title": "E", "photos": up("x.html")})
        self.assertEqual(r.status_code, 400)

    def test_settings(self):
        self.admin.post("/api/settings", data={"hero_date": "<b>**Hi**", "announcement": "**A** <i>", "show_team": "0"})
        page = self.guest.get("/").text
        self.assertIn("&lt;b&gt;**Hi**", page)
        self.assertIn("<strong>A</strong> &lt;i&gt;", page)
        self.assertEqual(self.guest.get("/api/team").json, [])
        self.assertEqual(len(self.admin.get("/api/team").json), 6)
        self.admin.post("/api/settings", data={"show_team": "1"})

    def test_password_change_logs_out_other_sessions(self):
        other = qmb.app.test_client()
        other.post("/api/login", json={"username": "tester", "password": "local-test-only"})
        r = self.admin.post("/api/password", json={"current": "local-test-only", "new": "another-test-pass"})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(self.admin.get("/api/me").json["is_admin"])
        self.assertFalse(other.get("/api/me").json["is_admin"])
        self.admin.post("/api/password", json={"current": "another-test-pass", "new": "local-test-only"})


if __name__ == "__main__":
    unittest.main()
