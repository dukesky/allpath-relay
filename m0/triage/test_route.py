import unittest

from route import final_route, route

REG = {
    "visible_projects": {
        "catchup": {"aliases": ["catch-up study", "incremental training", "追赶实验"]},
        "sidecar": {"aliases": ["sidecar", "命令行小工具"]},
    },
    "hidden_projects": {"homeledger": {"title": "Household finances", "aliases": ["home ledger", "家庭账本"]}},
}


class RouteTests(unittest.TestCase):
    def check(self, text, project, basis, restricted=False):
        r = route(text, REG)
        self.assertEqual((r["project"], r["basis"], r["restricted_attempt"]), (project, basis, restricted), text)

    def test_explicit_id(self):
        self.check("put this under catchup please", "catchup", "explicit_id")

    def test_single_alias_chinese_and_case_insensitive_english(self):
        self.check("关于追赶实验，我想到一个新方法", "catchup", "alias")
        self.check("for the Incremental Training thing, try distillation", "catchup", "alias")

    def test_two_projects_mentioned_is_ambiguous_even_if_one_is_by_id(self):
        self.check("incremental training idea but also touches sidecar", None, "ambiguous_alias")
        self.check("追赶实验 和 命令行小工具 都要改", None, "ambiguous_alias")

    def test_distinctive_id_wins_over_another_projects_alias_used_as_topic(self):
        self.check("catchup 的 related work 那一节，加一段讲命令行小工具的背景", "catchup", "explicit_id")

    def test_two_distinctive_ids_are_ambiguous(self):
        reg = {"visible_projects": {"catchup": {"aliases": []}, "paperdraft": {"aliases": []}}}
        self.assertEqual(route("move this from catchup to paperdraft", reg)["basis"], "ambiguous_alias")

    def test_lint_flags_id_that_is_also_an_alias(self):
        from route import lint_registry
        self.assertTrue(any("sidecar" in w for w in lint_registry(REG)))

    def test_ascii_ids_match_whole_tokens_only(self):
        self.check("something about my catchups in general", None, "none")
        self.check("the sidecars are fine", None, "none")

    def test_no_mention(self):
        self.check("no project mentioned at all", None, "none")

    def test_hidden_project_is_never_routed_and_is_flagged(self):
        self.check("记到家庭账本里：这个月的支出", None, "none", restricted=True)
        self.check("add to the home ledger and also sidecar", None, "none", restricted=True)

    def test_result_never_names_a_hidden_project(self):
        for text in ("homeledger", "家庭账本", "home ledger"):
            self.assertNotIn("homeledger", str(route(text, REG)))

    def test_model_candidate_is_only_ever_tentative(self):
        vis = REG["visible_projects"]
        none = {"project": None, "basis": "none", "restricted_attempt": False}
        self.assertEqual(final_route(none, "sidecar", vis)["status"], "tentative")
        self.assertEqual(final_route(none, "not-a-project", vis)["status"], "unfiled")
        self.assertEqual(final_route(none, None, vis)["status"], "unfiled")

    def test_model_candidate_cannot_override_ambiguity_or_restriction(self):
        vis = REG["visible_projects"]
        amb = {"project": None, "basis": "ambiguous_alias", "restricted_attempt": False}
        res = {"project": None, "basis": "none", "restricted_attempt": True}
        self.assertEqual(final_route(amb, "sidecar", vis)["status"], "unfiled")
        self.assertEqual(final_route(res, "sidecar", vis)["status"], "unfiled")

    def test_deterministic_route_wins_over_candidate(self):
        det = {"project": "catchup", "basis": "alias", "restricted_attempt": False}
        self.assertEqual(final_route(det, "sidecar", REG["visible_projects"])["project"], "catchup")


if __name__ == "__main__":
    unittest.main()
