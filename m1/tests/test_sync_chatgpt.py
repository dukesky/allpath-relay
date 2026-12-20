"""The ChatGPT sync plan: new projects, changed memory sections, the work screen and the bad-read guard.
Standard library only:  python3 -m unittest discover -s tests -v"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT))

import sync_chatgpt as sc  # noqa: E402
from relay import engine  # noqa: E402

SCREEN = {"work_patterns": [r"\bacme\b", "Acme 工作"], "skip_projects": ["Office Stuff"],
          "section_scopes": {"家庭": "project:gpt-family"}, "skip_sections": ["财务"]}


def config():
    cfg = json.loads((ROOT / "config.example.json").read_text(encoding="utf8"))
    cfg["executors"]["claude-write"] = {"type": "worker", "tier": "R1"}
    return cfg


def state(names):
    return {"projects": {n: "gpt-x%d" % i for i, n in enumerate(names)}, "sections": {}}


class ProjectPlanTests(unittest.TestCase):
    def test_a_new_name_becomes_a_chatgpt_project_that_validates(self):
        cfg = config()
        p = sc.plan({"projects": ["Garden Planning", "网球"]}, cfg, {}, SCREEN)
        self.assertEqual([a["name"] for a in p["add_projects"]], ["Garden Planning", "网球"])
        a = p["add_projects"][0]
        self.assertEqual(a["id"], "gpt-garden-planning")
        self.assertEqual(a["project"]["home"], "chatgpt")
        self.assertIn("claude-write", a["project"]["excluded_executors"])
        self.assertEqual(a["project"]["aliases"], ["Garden Planning"])
        self.assertTrue(p["add_projects"][1]["id"].startswith("gpt-p"))
        for x in p["add_projects"]:
            cfg["projects"][x["id"]] = x["project"]
        self.assertEqual(engine.validate(cfg), [])

    def test_known_names_are_not_added_and_gone_ones_are_only_reported(self):
        p = sc.plan({"projects": ["A one", "B two"]}, config(), state(["A one", "B two", "C three"]), SCREEN)
        self.assertEqual(p["add_projects"], [])
        self.assertEqual(p["missing_projects"], ["C three"])

    def test_work_projects_are_left_out_by_pattern_or_by_name(self):
        p = sc.plan({"projects": ["ACME Onboarding", "Office Stuff", "Hobby"]}, config(), {}, SCREEN)
        self.assertEqual(sorted(p["skipped_projects"]), ["ACME Onboarding", "Office Stuff"])
        self.assertEqual([a["name"] for a in p["add_projects"]], ["Hobby"])

    def test_a_short_or_overlapping_name_gets_no_alias(self):
        p = sc.plan({"projects": ["Tax", "sidecar notes"]}, config(), {}, SCREEN)
        self.assertEqual([a["project"]["aliases"] for a in p["add_projects"]], [[], []])

    def test_ids_never_collide(self):
        cfg = config()
        cfg["projects"]["gpt-garden"] = dict(sc.PROJECT_TEMPLATE, title="x", aliases=[])
        p = sc.plan({"projects": ["Garden"]}, cfg, {}, SCREEN)
        self.assertEqual(p["add_projects"][0]["id"], "gpt-garden-2")

    def test_a_read_that_lost_most_projects_is_refused(self):
        p = sc.plan({"projects": ["A one"]}, config(), state(["A one", "B two", "C three"]), SCREEN)
        self.assertIn("bad read", p["refused"])
        self.assertEqual(p["add_projects"], [])


class SectionPlanTests(unittest.TestCase):
    def test_a_new_section_becomes_a_fact_with_its_scope(self):
        p = sc.plan({"projects": [], "memory_sections": [{"title": "家庭", "text": "孩子在练习自己拿勺。"}]},
                    config(), {}, SCREEN)
        f = p["add_facts"][0]
        self.assertEqual((f["scope"], f["title"]), ("project:gpt-family", "家庭（ChatGPT 记忆摘要）"))
        self.assertEqual(p["retire_facts"], [])

    def test_an_unchanged_section_does_nothing_and_a_changed_one_retires_the_old_fact(self):
        text = "孩子在练习自己拿勺。"
        st = {"sections": {"家庭": {"id": "f-old", "hash": sc._hash(text)}}}
        same = sc.plan({"memory_sections": [{"title": "家庭", "text": text}]}, config(), st, SCREEN)
        self.assertEqual((same["add_facts"], same["retire_facts"]), ([], []))
        changed = sc.plan({"memory_sections": [{"title": "家庭", "text": text + "开始选玩具。"}]}, config(), st, SCREEN)
        self.assertEqual(len(changed["add_facts"]), 1)
        self.assertEqual(changed["retire_facts"], [{"section": "家庭", "id": "f-old"}])

    def test_amounts_are_dropped(self):
        text = "在评估换房。预算约 120 万至 150 万美元。比较过几个学区。月租 $2,400。"
        p = sc.plan({"memory_sections": [{"title": "住房", "text": text}]}, config(), {}, SCREEN)
        body = p["add_facts"][0]["body"]
        self.assertNotIn("美元", body)
        self.assertNotIn("$", body)
        self.assertIn("比较过几个学区", body)
        self.assertIn("有 2 句含金额", body)

    def test_work_and_held_back_sections_are_left_out(self):
        secs = [{"title": "工作", "text": "Acme 工作里的排序模型"}, {"title": "联系", "text": "邮箱 someone@example.com"}]
        p = sc.plan({"memory_sections": secs}, config(), {}, SCREEN)
        self.assertEqual(p["add_facts"], [])
        self.assertEqual([s["why"] for s in p["skipped_sections"]], ["work", "holdback:email"])

    def test_a_section_the_owner_keeps_out_is_left_alone(self):
        p = sc.plan({"memory_sections": [{"title": "财务", "text": "账户结构。"}]}, config(), {}, SCREEN)
        self.assertEqual(p["add_facts"], [])
        self.assertEqual(p["skipped_sections"][0]["why"], "owner kept it out")


if __name__ == "__main__":
    unittest.main()
