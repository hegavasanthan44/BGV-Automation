import unittest
from backend.utils.bgv_workflow import build_workflow, compact_observation

def doc(id, category):
    return {"document_id": id, "document_type": category, "filename": id + ".pdf"}

def result(category, provider="Local rules", difference=False):
    return {"suggested_type": category, "provider": provider, "type_observation": "Different label" if difference else "Same label",
            "text_length": 100, "comparisons":[{"field":"full_name", "observation":"Not comparable"}], "notes":[]}

class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.docs = [doc("a","BGV Form"),doc("b","PAN Card")]
    def invoke(self, inventory, fn, ids=None):
        graph = build_workflow(lambda cid: inventory, fn)
        return graph.invoke({"case_id":"fictional", "gemini_ids": ids or []})
    def test_complete_and_reused(self):
        s = self.invoke({"documents":self.docs,"mandatory":["BGV Form","PAN Card"],"conditional":[]},
                        lambda d,g:(result(d["document_type"]), "saved analysis"))
        self.assertEqual(s["summary"]["reused_analyses"],2)
        self.assertEqual(s["summary"]["missing_mandatory"],[])
        self.assertEqual(len(s["trace"]),4)
    def test_missing_category(self):
        s = self.invoke({"documents":self.docs,"mandatory":["Passport"],"conditional":["Bank Statement"]},
                        lambda d,g:(result(d["document_type"]), "saved analysis"))
        self.assertEqual(s["summary"]["missing_mandatory"],["Passport"])
        self.assertEqual(s["summary"]["conditional_for_human_review"],["Bank Statement"])
    def test_empty_inventory_branch(self):
        def forbidden(d,g):
            self.fail("Empty case must skip processing")
        s = self.invoke({"documents":[],"mandatory":["BGV Form"],"conditional":[]},forbidden)
        self.assertEqual(s["summary"]["analyzed_documents"],0)
        self.assertEqual(len(s["trace"]),3)
    def test_difference(self):
        s = self.invoke({"documents":self.docs,"mandatory":[],"conditional":[]},
                        lambda d,g:(result("Unknown",difference=True),"new analysis"))
        self.assertEqual(s["summary"]["difference_count"],2)
        self.assertEqual(s["summary"]["official_decision"],"Not made")
    def test_gemini_selection(self):
        seen=[]
        def processor(d,g):
            seen.append((d["document_id"],g))
            return result(d["document_type"],"Gemini + local comparison" if g else "Local rules"), "new analysis"
        s=self.invoke({"documents":self.docs,"mandatory":[],"conditional":[]},processor,["b"])
        self.assertEqual(seen,[("a",False),("b",True)])
        self.assertEqual(s["summary"]["gemini_used"],1)
    def test_gemini_fallback(self):
        s=self.invoke({"documents":self.docs,"mandatory":[],"conditional":[]},
                      lambda d,g:(result(d["document_type"]), "new analysis"),["a"])
        self.assertEqual(s["summary"]["gemini_requested"],1)
        self.assertEqual(s["summary"]["gemini_used"],0)
    def test_manual_inspection(self):
        r=compact_observation(self.docs[0],result("BGV Form"),"saved analysis")
        self.assertTrue(r["needs_inspection"])
        self.assertEqual(r["not_comparable"],["full_name"])

if __name__=="__main__":
    unittest.main()
