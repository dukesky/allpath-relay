"""Projects that live in ChatGPT: routable like any other, never handed to an executor that needs a checkout.
Standard library only:  python3 -m unittest discover -s tests -v"""
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import test_relay as tr  # noqa: E402
from relay import engine  # noqa: E402

GPT_PROJECT = {"title": "科学育儿：孩子的成长（在 ChatGPT 里）", "aliases": ["科学育儿", "育儿"], "home": "chatgpt",
               "default_executor": "claude", "kind_executors": {"change": "chatgpt"},
               "excluded_executors": ["codex"], "max_auto_tier": "R1"}


class HomeBase(tr.Base):
    def setUp(self):
        super().setUp()
        self.configure(self.add_gpt_project)

    @staticmethod
    def add_gpt_project(cfg):
        cfg["projects"]["gpt-parenting"] = dict(GPT_PROJECT)
        cfg["principals"]["muse"]["projects"].append("gpt-parenting")

    def configure(self, change):
        cfg = json.loads(pathlib.Path(self.cfg_path).read_text(encoding="utf8"))
        change(cfg)
        pathlib.Path(self.cfg_path).write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf8")
        self.ctx = engine.Ctx(self.cfg_path)

    def chosen(self, tid):
        rows = engine.Ctx(self.cfg_path).conn.execute(
            "SELECT data FROM events WHERE task_id=? AND kind='state' ORDER BY seq", (tid,)).fetchall()
        return [json.loads(r["data"]) for r in rows if "executor_chosen_by" in json.loads(r["data"])][-1]


class RoutingTests(HomeBase):
    def test_an_alias_routes_to_the_chatgpt_project(self):
        r = self.muse('submit --text "育儿：拿勺练习下一步做什么" --kind question')
        self.assertEqual((r["ok"], r["project"], r["executor"]), (True, "gpt-parenting", "claude"))

    def test_a_change_becomes_a_hand_off_to_chatgpt(self):
        r = self.muse('submit --text "科学育儿：把练习表改成按周记录" --kind change')
        self.assertEqual((r["project"], r["executor"]), ("gpt-parenting", "chatgpt"))

    def test_an_excluded_executor_gives_way_to_the_projects_default(self):
        r = self.muse('submit --text "科学育儿：second opinion on the feeding plan"')
        self.assertEqual(r["executor"], "claude")
        self.assertIn("codex excluded", self.chosen(r["task_id"])["executor_chosen_by"])

    def test_a_repo_project_is_unaffected(self):
        r = self.muse('submit --text "sidecar: second opinion on the parser"')
        self.assertEqual(r["executor"], "codex")


class ProjectsVerbTests(HomeBase):
    def test_muse_sees_its_projects_with_titles_and_homes(self):
        r = self.muse("projects")
        self.assertTrue(r["ok"])
        by_id = {p["id"]: p for p in r["projects"]}
        self.assertEqual(by_id["gpt-parenting"]["home"], "chatgpt")
        self.assertEqual(by_id["sidecar"]["home"], "repo")
        self.assertIn("育儿", by_id["gpt-parenting"]["aliases"])
        self.assertIn("成长", by_id["gpt-parenting"]["title"])

    def test_a_restricted_or_unlisted_project_is_not_shown(self):
        ids = {p["id"] for p in self.muse("projects")["projects"]}
        self.assertNotIn("homeledger", ids)
        self.assertEqual(len(ids), self.muse("projects")["count"])

    def test_the_worker_key_cannot_list_projects(self):
        r = tr.gate.handle("worker", self.cfg_path, "projects")
        self.assertFalse(r["ok"])


class ValidationTests(HomeBase):
    def bad(self, change):
        cfg = json.loads(pathlib.Path(self.cfg_path).read_text(encoding="utf8"))
        change(cfg)
        return engine.validate(cfg)

    def test_an_unknown_home_is_refused(self):
        problems = self.bad(lambda c: c["projects"]["gpt-parenting"].update(home="notion"))
        self.assertTrue(any("home must be" in p for p in problems))

    def test_excluding_an_unknown_executor_is_refused(self):
        problems = self.bad(lambda c: c["projects"]["gpt-parenting"].update(excluded_executors=["nobody"]))
        self.assertTrue(any("excluded_executors" in p for p in problems))

    def test_excluding_the_default_executor_is_refused(self):
        problems = self.bad(lambda c: c["projects"]["gpt-parenting"].update(excluded_executors=["claude"]))
        self.assertTrue(any("default executor is excluded" in p for p in problems))


if __name__ == "__main__":
    unittest.main()
