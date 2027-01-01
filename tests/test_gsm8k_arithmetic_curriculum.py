import unittest
from gaifia.core import GaifiaError
from gaifia.gsm8k_arithmetic_curriculum import train_gsm8k_arithmetic


def rows():
    values=[]
    for i in range(12):
        x=i+1
        y=(i%4)+2
        values.append({
            "experience_id": f"e{i}", "group_id": f"family-{i}",
            "content":{"task_type":"arithmetic","x":x,"y":y,"output":x+y},
        })
    return values


class GSM8KArithmeticCurriculumTests(unittest.TestCase):
    def test_trains_g14_and_reports_group_disjoint_heldout_scores(self):
        report=train_gsm8k_arithmetic(rows(),dataset_id="owner/gsm8k",revision="a"*40)
        self.assertEqual(report.selected_procedure,"(x + y)")
        self.assertTrue(set(report.training_groups).isdisjoint(report.validation_groups))
        self.assertTrue(set(report.training_groups).isdisjoint(report.test_groups))
        self.assertTrue(set(report.validation_groups).isdisjoint(report.test_groups))
        self.assertEqual(report.validation_accuracy,1.0)
        self.assertEqual(report.test_accuracy,1.0)
        self.assertTrue(report.passed)

    def test_accepts_provider_normalized_json_content(self):
        data=rows()
        import json
        for row in data:
            row["content"]=json.dumps(row["content"])
        report=train_gsm8k_arithmetic(data,dataset_id="owner/gsm8k",revision="a"*40)
        self.assertTrue(report.passed)

    def test_rejects_non_arithmetic_experience(self):
        data=rows()
        data[0]["content"]["task_type"]="python_structure"
        with self.assertRaises(GaifiaError):
            train_gsm8k_arithmetic(data,dataset_id="owner/gsm8k",revision="a"*40)

    def test_requires_independent_source_families(self):
        data=rows()
        for row in data: row["group_id"]="one-family"
        with self.assertRaises(GaifiaError):
            train_gsm8k_arithmetic(data,dataset_id="owner/gsm8k",revision="a"*40)


if __name__=="__main__":
    unittest.main()
