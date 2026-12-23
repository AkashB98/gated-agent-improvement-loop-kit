
import json, pathlib, sys, tempfile, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from gated_agent_improvement_loop_kit.core import *

class TestSets(unittest.TestCase):
    def test_mining_size(self): self.assertEqual(len(generate_mining_cases()),60)
    def test_golden_size(self): self.assertEqual(len(generate_golden_cases()),60)
    def test_disjoint_ids(self): self.assertFalse({c["id"] for c in generate_mining_cases()} & {c["id"] for c in generate_golden_cases()})
    def test_deterministic(self): self.assertEqual(generate_mining_cases(), generate_mining_cases())
    def test_kinds_present(self): self.assertEqual({c["kind"] for c in generate_golden_cases()},{"plain","negation","long","rare"})

class TestAgent(unittest.TestCase):
    def test_plain_pass_v1(self):
        r=run_cases([c for c in generate_golden_cases() if c["kind"]=="plain"],CONFIG_V1); self.assertTrue(all(x["passed"] for x in r))
    def test_negation_fails_v1(self):
        r=run_cases([c for c in generate_golden_cases() if c["kind"]=="negation"],CONFIG_V1); self.assertTrue(all(not x["passed"] for x in r))
    def test_long_fails_v1(self):
        r=run_cases([c for c in generate_golden_cases() if c["kind"]=="long"],CONFIG_V1); self.assertTrue(all(not x["passed"] for x in r))
    def test_negation_fixed(self):
        cfg=dict(CONFIG_V1, handle_negation=True); r=run_cases([c for c in generate_golden_cases() if c["kind"]=="negation"],cfg); self.assertTrue(all(x["passed"] for x in r))
    def test_long_fixed(self):
        cfg=dict(CONFIG_V1, max_tokens=32); r=run_cases([c for c in generate_golden_cases() if c["kind"]=="long"],cfg); self.assertTrue(all(x["passed"] for x in r))
    def test_rare_fixed(self):
        cfg=dict(CONFIG_V1, rare_threshold=0.3); r=run_cases([c for c in generate_golden_cases() if c["kind"]=="rare"],cfg); self.assertTrue(all(x["passed"] for x in r))

class TestMiningProposer(unittest.TestCase):
    def test_three_patterns(self):
        pats=mine_patterns(run_cases(generate_mining_cases(),CONFIG_V1)); self.assertEqual(len(pats),3)
    def test_pattern_names(self):
        pats=mine_patterns(run_cases(generate_mining_cases(),CONFIG_V1)); self.assertEqual([p["pattern"] for p in pats],["negation","long_input","rare_category"])
    def test_proposer_is_rule_table(self):
        props=propose(mine_patterns(run_cases(generate_mining_cases(),CONFIG_V1))); self.assertTrue(all(p["source"]=="rule_table" for p in props))
    def test_proposals_count(self): self.assertEqual(len(propose(mine_patterns(run_cases(generate_mining_cases(),CONFIG_V1)))),3)

class TestGate(unittest.TestCase):
    def setUp(self): self.golden=generate_golden_cases(); self.props=propose(mine_patterns(run_cases(generate_mining_cases(),CONFIG_V1)))
    def test_good_pass(self): self.assertTrue(all(gate_proposal(p,self.golden)["passed"] for p in self.props))
    def test_good_zero_regressions(self): self.assertTrue(all(gate_proposal(p,self.golden)["num_regressions"]==0 for p in self.props))
    def test_good_target_delta_positive(self): self.assertTrue(all(gate_proposal(p,self.golden)["target_delta"]>0 for p in self.props))
    def test_bad1_blocked(self):
        b=bad_proposals(generate_mining_cases())[0]; g=gate_proposal(b,self.golden); self.assertFalse(g["passed"]); self.assertGreater(g["num_regressions"],0)
    def test_bad1_fixes_target_but_regresses(self):
        b=bad_proposals(generate_mining_cases())[0]; g=gate_proposal(b,self.golden); self.assertGreater(g["target_delta"],0); self.assertGreater(g["num_regressions"],0)
    def test_bad2_blocked(self):
        b=bad_proposals(generate_mining_cases())[1]; g=gate_proposal(b,self.golden); self.assertFalse(g["passed"]); self.assertEqual(g["target_delta"],0)
    def test_bad2_helps_mining_not_golden(self):
        b=bad_proposals(generate_mining_cases())[1]
        self.assertGreater(accuracy(run_cases(generate_mining_cases(),b["config"])), accuracy(run_cases(generate_mining_cases(),CONFIG_V1)))
        self.assertEqual(gate_proposal(b,self.golden)["target_delta"],0)

class TestLedgerMerge(unittest.TestCase):
    def setUp(self):
        self.golden=generate_golden_cases(); self.props=propose(mine_patterns(run_cases(generate_mining_cases(),CONFIG_V1))); self.gates=[gate_proposal(p,self.golden) for p in self.props]
    def test_merge_without_accept_fails(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(ValueError): merge_proposals(self.props[:1],self.gates,pathlib.Path(td)/"l.jsonl")
    def test_merge_with_accept_succeeds(self):
        with tempfile.TemporaryDirectory() as td:
            lp=pathlib.Path(td)/"l.jsonl"; append_decision(lp,self.props[0]["proposal_id"],"accept","looks good")
            merged,_=merge_proposals(self.props[:1],self.gates,lp); self.assertTrue(merged["handle_negation"])
    def test_reject_does_not_authorize(self):
        with tempfile.TemporaryDirectory() as td:
            lp=pathlib.Path(td)/"l.jsonl"; append_decision(lp,self.props[0]["proposal_id"],"reject","no")
            with self.assertRaises(ValueError): merge_proposals(self.props[:1],self.gates,lp)
    def test_ledger_append_only_read(self):
        with tempfile.TemporaryDirectory() as td:
            lp=pathlib.Path(td)/"l.jsonl"; append_decision(lp,"x","accept","r1"); append_decision(lp,"y","reject","r2"); recs=read_ledger(lp); self.assertEqual(len(recs),2); self.assertTrue(has_accept(lp,"x")); self.assertFalse(has_accept(lp,"y"))
    def test_merge_blocked_proposal_fails_even_with_accept(self):
        with tempfile.TemporaryDirectory() as td:
            lp=pathlib.Path(td)/"l.jsonl"; bad=bad_proposals(generate_mining_cases())[0]; bg=[gate_proposal(bad,self.golden)]; append_decision(lp,bad["proposal_id"],"accept","try anyway")
            with self.assertRaises(ValueError): merge_proposals([bad],bg,lp)

class TestReport(unittest.TestCase):
    def test_v2_better(self):
        r=run_all(); self.assertGreater(r["golden_accuracy_v2"],r["golden_accuracy_v1"])
    def test_v2_perfect(self): self.assertEqual(run_all()["golden_accuracy_v2"],1.0)
    def test_check_ok(self): self.assertTrue(check_report()[0])
    def test_report_disjoint_flag(self): self.assertTrue(run_all()["mining_disjoint_from_golden"])

if __name__=="__main__": unittest.main()
