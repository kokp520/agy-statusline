import unittest
from agy_statusline import Payload, SAMPLE_PAYLOAD, Presentation, ind_agent_state, ind_model, ind_context, ind_quota, ind_quota_reset, ind_git, ind_cwd, ind_sandbox, ind_plan, ind_artifacts, ind_subagents, ind_tasks, ind_tokens, ind_version, ind_cid

class TestAgyStatusline(unittest.TestCase):
    def test_payload_basic(self):
        p = Payload(SAMPLE_PAYLOAD)
        self.assertEqual(p.agent_state, "working")
        self.assertEqual(p.cwd, "/Users/adiwu/flutterApp/agy-statusline")
        self.assertEqual(p.terminal_width, 120)

    def test_presentation(self):
        t = Presentation(classic=True)
        self.assertEqual(t.fg(255, 0, 0), "")
        self.assertEqual(t.glyph("󰟷", "◆"), "◆")

        t2 = Presentation(classic=False)
        self.assertEqual(t2.fg(255, 0, 0), "\033[38;2;255;0;0m")
        self.assertEqual(t2.glyph("󰟷", "◆"), "󰟷")

    def test_indicators_with_sample_payload(self):
        p = Payload(SAMPLE_PAYLOAD)
        t = Presentation(classic=True)

        self.assertIn("WORK", ind_agent_state(p, t))
        self.assertIn("Gemini 3 Pro", ind_model(p, t))
        self.assertIn("42%", ind_context(p, t))
        self.assertIn("63%", ind_quota(p, t))
        self.assertIn("2h20m", ind_quota_reset(p, t))
        self.assertIn("main", ind_git(p, t))
        self.assertIn("agy-statusline", ind_cwd(p, t))
        self.assertIn("no-net", ind_sandbox(p, t))
        self.assertIn("Pro", ind_plan(p, t))
        self.assertIn("3", ind_artifacts(p, t))
        self.assertIn("2", ind_subagents(p, t))
        self.assertIn("1", ind_tasks(p, t))
        self.assertIn("13023", ind_tokens(p, t))
        self.assertIn("1.4.2", ind_version(p, t))
        self.assertIn("a1b2c3d4", ind_cid(p, t))

if __name__ == '__main__':
    unittest.main()
