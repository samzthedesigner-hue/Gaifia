"""G33: bounded, hash-verified JSONL curriculum ingestion."""
import hashlib, json, unittest
from gaifia.core import GaifiaError
from gaifia.g25_curriculum import DatasetMetadata, IntakeStatus, assess_dataset, split_experiences
from gaifia.g33_stream_intake import read_jsonl_experiences

def make_metadata(fingerprint):
    return DatasetMetadata("dataset-33","Controlled course","programming",
      "https://example.org/data","Example University","CC-BY-4.0",
      "https://example.org/license","1.0","Reviewed controlled fixture",
      0.95,3,fingerprint,True)

def row(eid,group,content,**extra):
    data={"experience_id":eid,"group_id":group,"content":content,
          "safety_reviewed":True,"contains_personal_data":False}
    data.update(extra)
    return (json.dumps(data,sort_keys=True)+"\n").encode()

class G33StreamIntakeTests(unittest.TestCase):
    def test_stream_hash_and_records_are_verified(self):
        raw=[row("a","family-a","Add two numbers",source_locator="lesson:1"),
             row("b","family-b","Subtract two numbers"),
             row("c","family-c","Multiply two numbers")]
        blob=b"".join(raw); meta=make_metadata(hashlib.sha256(blob).hexdigest())
        result=read_jsonl_experiences(meta,raw,expected_stream_sha256=meta.content_fingerprint)
        self.assertEqual(len(result.experiences),3)
        self.assertEqual(result.experiences[0].source_locator,"lesson:1")
        split=split_experiences(result.experiences)
        self.assertTrue(split.training and split.validation)
        self.assertFalse({x.group_id for x in split.training}&{x.group_id for x in split.validation})
    def test_hash_mismatch_fails_closed(self):
        raw=[row("a","g1","one"),row("b","g2","two")]
        blob=b"".join(raw); meta=make_metadata("0"*64)
        # Dataset eligibility is checked before the stream is read.
        self.assertEqual(assess_dataset(meta).status,IntakeStatus.ELIGIBLE)
        with self.assertRaisesRegex(GaifiaError,"approved dataset fingerprint"):
            read_jsonl_experiences(meta,raw,expected_stream_sha256=meta.content_fingerprint)
    def test_unreviewed_or_personal_data_rows_are_rejected(self):
        raw=[row("a","g1","safe",safety_reviewed=False),
             row("b","g2","private",contains_personal_data=True)]
        blob=b"".join(raw); meta=make_metadata(hashlib.sha256(blob).hexdigest())
        result=read_jsonl_experiences(meta,raw,expected_stream_sha256=meta.content_fingerprint)
        self.assertFalse(result.experiences)
        self.assertIn("1:safety_review_not_confirmed",result.rejected)
        self.assertIn("2:personal_data_not_cleared",result.rejected)
    def test_duplicate_ids_and_content_rejected(self):
        raw=[row("same","g1","identical"),
             row("same","g2","different"),
             row("third","g3","identical")]
        blob=b"".join(raw); meta=make_metadata(hashlib.sha256(blob).hexdigest())
        result=read_jsonl_experiences(meta,raw,expected_stream_sha256=meta.content_fingerprint)
        self.assertEqual(len(result.experiences),1)
        self.assertIn("2:duplicate_experience_id",result.rejected)
        self.assertIn("3:duplicate_content",result.rejected)
    def test_malformed_utf8_json_and_schema_are_quarantined(self):
        raw=[b"\xff\n",b"{bad json}\n",b"[]\n",b'{"experience_id":"x"}\n',
             row("ok","g1","valid")]
        blob=b"".join(raw); meta=make_metadata(hashlib.sha256(blob).hexdigest())
        result=read_jsonl_experiences(meta,raw,expected_stream_sha256=meta.content_fingerprint)
        self.assertEqual(len(result.experiences),1)
        self.assertEqual(len(result.rejected),4)
    def test_line_and_total_byte_budgets_are_hard_limits(self):
        raw=[row("a","g1","long content")]
        blob=b"".join(raw); meta=make_metadata(hashlib.sha256(blob).hexdigest())
        with self.assertRaisesRegex(GaifiaError,"line byte limit"):
            read_jsonl_experiences(meta,raw,expected_stream_sha256=meta.content_fingerprint,
                                   max_line_bytes=5)
        with self.assertRaisesRegex(GaifiaError,"total byte limit"):
            read_jsonl_experiences(meta,raw,expected_stream_sha256=meta.content_fingerprint,
                                   max_total_bytes=5)
    def test_ineligible_dataset_never_enters_stream(self):
        raw=[row("a","g1","one")]; blob=b"".join(raw)
        meta=make_metadata(hashlib.sha256(blob).hexdigest())
        bad=DatasetMetadata(**{**meta.__dict__,"license_id":"unknown"}) if hasattr(meta,"__dict__") else make_metadata(meta.content_fingerprint)
        if not hasattr(meta,"__dict__"):
            from dataclasses import replace
            bad=replace(meta,license_id="unknown")
        with self.assertRaisesRegex(GaifiaError,"dataset is not eligible"):
            read_jsonl_experiences(bad,raw,expected_stream_sha256=bad.content_fingerprint)

if __name__=="__main__": unittest.main()
