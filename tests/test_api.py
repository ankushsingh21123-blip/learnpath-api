import os, tempfile, unittest
from app import create_app, TOPICS


class ApiTests(unittest.TestCase):
    def setUp(self):
        fd, self.path = tempfile.mkstemp(suffix=".sqlite3")
        os.close(fd)
        self.c = create_app(self.path).test_client()

    def tearDown(self):
        os.remove(self.path)

    def learner(self, **kw):
        body = {"name": "Mira", "age": 6}
        body.update(kw)
        return self.c.post("/api/learners", json=body)

    def answer(self, lid, topic, ok):
        return self.c.post(f"/api/learners/{lid}/answers", json={"topic": topic, "correct": ok})

    def test_learner_and_answer_require_objects(self):
        self.assertEqual(self.learner(name=None).status_code, 400)
        learner = self.learner().get_json()
        for path in ["/api/learners", f"/api/learners/{learner['id']}/answers"]:
            response = self.c.post(path, json=["example"])
            self.assertEqual(response.status_code, 400)
            self.assertIn("error", response.get_json())

    def test_health(self):
        self.assertEqual(self.c.get("/api/health").get_json(), {"status": "ok", "db": "up"})

    def test_create_and_validate_learner(self):
        r = self.learner()
        self.assertEqual(r.status_code, 201)
        self.assertEqual(self.learner(name="  ").status_code, 400)
        self.assertEqual(self.learner(age=2).status_code, 400)
        self.assertEqual(self.learner(age=True).status_code, 400)
        self.assertEqual(self.learner(age="6").status_code, 400)

    def test_answer_validation_and_404(self):
        lid = self.learner().get_json()["id"]
        self.assertEqual(self.c.post(f"/api/learners/{lid}/answers", json={"topic": "x", "correct": True}).status_code, 400)
        self.assertEqual(self.c.post(f"/api/learners/{lid}/answers", json={"topic": "shapes", "correct": "yes"}).status_code, 400)
        self.assertEqual(self.answer(999, "shapes", True).status_code, 404)
        self.assertEqual(self.c.get("/api/learners/999/next").status_code, 404)
        self.assertEqual(self.c.get("/api/learners/999/progress").status_code, 404)

    def test_mastery_moves_with_answers(self):
        lid = self.learner().get_json()["id"]
        for _ in range(5):
            self.answer(lid, "addition", True)
        for _ in range(5):
            self.answer(lid, "shapes", False)
        t = self.c.get(f"/api/learners/{lid}/progress").get_json()["topics"]
        self.assertGreater(t["addition"]["mastery"], 0.8)
        self.assertLess(t["shapes"]["mastery"], 0.2)
        self.assertEqual(t["colors"]["mastery"], 0.5)

    def test_recent_answers_weigh_more(self):
        a = self.learner().get_json()["id"]
        b = self.learner(name="Ravi").get_json()["id"]
        for ok in [True] * 4 + [False] * 4:
            self.answer(a, "counting", ok)
        for ok in [False] * 4 + [True] * 4:
            self.answer(b, "counting", ok)
        ma = self.c.get(f"/api/learners/{a}/progress").get_json()["topics"]["counting"]["mastery"]
        mb = self.c.get(f"/api/learners/{b}/progress").get_json()["topics"]["counting"]["mastery"]
        self.assertGreater(mb, ma)

    def test_next_explores_then_targets_weakest(self):
        lid = self.learner().get_json()["id"]
        first = self.c.get(f"/api/learners/{lid}/next").get_json()
        self.assertEqual(first["topic"], TOPICS[0])
        self.assertEqual(first["difficulty"], "easy")
        for t in TOPICS:
            for ok in (True, True, True) if t != "phonics" else (False, False, False):
                self.answer(lid, t, ok)
        nxt = self.c.get(f"/api/learners/{lid}/next").get_json()
        self.assertEqual(nxt["topic"], "phonics")
        self.assertEqual(nxt["difficulty"], "easy")

    def test_difficulty_rises_with_mastery(self):
        lid = self.learner().get_json()["id"]
        for t in TOPICS:
            for _ in range(8):
                self.answer(lid, t, True)
        nxt = self.c.get(f"/api/learners/{lid}/next").get_json()
        self.assertEqual(nxt["difficulty"], "hard")

    def test_index(self):
        self.assertEqual(self.c.get("/").get_json()["service"], "LearnPath API")


if __name__ == "__main__":
    unittest.main()
