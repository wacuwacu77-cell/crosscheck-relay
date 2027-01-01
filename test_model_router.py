import unittest

from model_router import assess, pair, select


def entry(model, effort, provider="codex", **overrides):
    return {
        "provider": provider, "model": model, "canonical_id": model,
        "effort": effort, "available": True, "approved": True, **overrides,
    }


class RoutingTests(unittest.TestCase):
    def setUp(self):
        self.inventory = [
            entry(m, e) for m in (
                "gpt-6-luna", "gpt-6.2-sol", "gpt-6.2-astra", "gpt-6.3-astra"
            ) for e in ("low", "medium", "high", "xhigh")
        ] + [
            entry(m, e, "claude") for m in ("sonnet", "opus")
            for e in ("medium", "high")
        ] + [entry("auto", "auto", "copilot", opaque_approved=True)]

    def test_research_changes_model_and_effort(self):
        simple = select("research", 0, self.inventory)
        complex_ = select("research", 3, self.inventory)
        self.assertEqual((simple["model"], simple["effort"]), ("gpt-6-luna", "low"))
        self.assertEqual((complex_["model"], complex_["effort"]), ("gpt-6.3-astra", "xhigh"))

    def test_audits_change_effort_and_models(self):
        low = pair(1, 1, self.inventory)
        high = pair(3, 3, self.inventory)
        self.assertEqual(low["audit2"]["effort"], "medium")
        self.assertEqual(high["audit2"]["effort"], "xhigh")
        self.assertNotEqual(low["audit1"]["canonical_id"], low["audit2"]["canonical_id"])

    def test_insufficient_distinct_auditors(self):
        one = [entry("gpt-6.2-astra", "high")]
        self.assertEqual(pair(2, 2, one)["status"], "BLOCKED")

    def test_audit_role_specific_approval(self):
        first = [entry("gpt-6.2-astra", "high")]
        second = [entry("gpt-6.3-astra", "high", approved=False)]
        self.assertEqual(pair(2, 2, first, audit2_inventory=second)["status"], "BLOCKED")
        second[0]["approved"] = True
        self.assertEqual(pair(2, 2, first, audit2_inventory=second)["status"], "OK")

    def test_alias_collision(self):
        aliases = [entry("gpt-6.2-astra", "high", canonical_id="same"),
                   entry("gpt-6.3-astra", "high", canonical_id="same")]
        self.assertEqual(pair(2, 2, aliases)["status"], "BLOCKED")

    def test_pair_searches_non_greedy(self):
        inv = [entry("gpt-6.2-sol", "medium"),
               entry("gpt-6.2-astra", "medium", canonical_id="other")]
        result = pair(1, 1, inv)
        self.assertEqual(result["status"], "OK")
        self.assertNotEqual(result["audit1"]["canonical_id"], result["audit2"]["canonical_id"])

    def test_no_downgrade(self):
        self.assertEqual(select("research", 3, [entry("gpt-6.3-astra", "high")])["status"],
                         "BLOCKED")

    def test_unavailable_and_unapproved(self):
        for field in ("available", "approved"):
            inv = [entry("gpt-6-luna", "low", **{field: False})]
            self.assertEqual(select("research", 0, inv)["status"], "BLOCKED")

    def test_claude_verify_dynamic(self):
        self.assertEqual(select("verify", 1, self.inventory)["model"], "sonnet")
        self.assertEqual(select("verify", 3, self.inventory)["model"], "opus")
        for role in ("plan", "verify"):
            self.assertEqual(select(role, 2, self.inventory)["model"], "sonnet")
            inv = [entry("opus", "high", "claude"), entry("sonnet", "high", "claude", available=False)]
            self.assertEqual(select(role, 2, inv)["model"], "opus")

    def test_copilot_only(self):
        self.assertEqual(select("implement", 1, self.inventory)["provider"], "copilot")
        self.assertEqual(select("implement", 2, self.inventory)["status"], "BLOCKED")
        self.assertEqual(select("implement", 2, self.inventory[:-1])["status"], "BLOCKED")

    def test_copilot_dynamic_explicit(self):
        inv = [entry("example-fast", "medium", "copilot", capability_level=1),
               entry("example-deep", "high", "copilot", capability_level=2)]
        self.assertEqual(select("implement", 1, inv)["model"], "example-fast")
        self.assertEqual(select("implement", 2, inv)["model"], "example-deep")
        self.assertEqual(select("implement", 3, inv)["status"], "BLOCKED")

    def test_assessment_unknown_and_risk(self):
        self.assertEqual(assess(0, None, 0, 0), 2)
        self.assertEqual(assess(0, 0, 3, 0), 3)
        with self.assertRaises(ValueError):
            assess(True, 0, 0, 0)

    def test_conflicting_identity(self):
        with self.assertRaises(ValueError):
            pair(1, 1, [entry("gpt-6.2-sol", "medium"),
                        entry("gpt-6.2-sol", "high", canonical_id="different")])

    def test_determinism(self):
        expected = pair(2, 2, self.inventory)
        for _ in range(100):
            self.assertEqual(pair(2, 2, self.inventory), expected)


if __name__ == "__main__":
    unittest.main()
