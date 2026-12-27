import unittest
from gaifia.g22_source_drift import analyze_source_drift, detect_correlated_errors, run_g22_diagnostics

class G22SourceDriftTests(unittest.TestCase):
    def test_detects_source_that_degrades_between_disjoint_anchor_windows(self):
        truth={f"i{i}": bool(i%2) for i in range(12)}
        obs={"s":{k:(v if i<6 else not v) for i,(k,v) in enumerate(truth.items())}}
        d=analyze_source_drift(truth,obs,early_items=tuple(list(truth)[:6]),recent_items=tuple(list(truth)[6:]),drift_threshold=.3)[0]
        self.assertTrue(d.drifted)
        self.assertLess(d.recent_reliability,d.early_reliability)
    def test_detects_shared_errors_not_merely_shared_correctness(self):
        truth={f"i{i}":bool(i%2) for i in range(10)}
        a={k:(not v if i<5 else v) for i,(k,v) in enumerate(truth.items())}
        b=dict(a)
        link=detect_correlated_errors(truth,{"a":a,"b":b},minimum_shared_errors=3,link_rate=.6)[0]
        self.assertTrue(link.linked)
    def test_no_link_when_sources_make_independent_opposite_errors(self):
        truth={"a":True,"b":False,"c":True,"d":False}
        result=detect_correlated_errors(truth,{"x":{"a":False,"b":False,"c":True,"d":True},"y":{"a":True,"b":True,"c":False,"d":False}},minimum_shared_errors=2,link_rate=.5)
        self.assertFalse(result[0].linked)
    def test_anchor_windows_must_be_disjoint(self):
        with self.assertRaises(ValueError):
            analyze_source_drift({"a":True},{"s":{"a":True}},early_items=("a",),recent_items=("a",))
    def test_seeded_diagnostics_are_reproducible_and_expose_drift(self):
        a=run_g22_diagnostics(seeds=(1,2,3,4))
        b=run_g22_diagnostics(seeds=(1,2,3,4))
        self.assertEqual(a,b)
        self.assertTrue(any(x.source=="drifter" and x.drifted for x in a.drift))
        self.assertTrue(any(x.linked for x in a.error_links))
if __name__=="__main__": unittest.main()
