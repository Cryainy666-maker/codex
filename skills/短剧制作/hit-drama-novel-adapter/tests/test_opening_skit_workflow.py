"""Opening-skit bookkeeping regressions; synthetic records are not media acceptance."""
import copy
import json
import zipfile
import unittest
import test_adaptation_workflow as base
import test_delivery_contract as delivery
w = base.w

class OpeningSkitWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.f = delivery.DeliveryRegressionTests()
        self.f.setUp()
        self.f.word_pair()
        self.p, self.path, self.root = self.f.p, self.f.path, self.f.root

    def tearDown(self):
        self.f.tearDown()

    def errors(self, stage="delivery"):
        return {e["code"] for e in w.check(self.p, self.path, stage, include_reviews=False)["errors"]}

    def ref(self, name):
        return {"path": name, "sha256": w.file_hash(self.root/name)}

    def skit(self):
        self.f.f.write("work/skit.json", w.read_json(self.root/"work/script.json"))
        self.f.f.write("work/skit-cast.json", w.read_json(self.root/"work/cast.json"))
        self.f.write_docx("outputs/skit.docx", True)
        target = self.root/"outputs/skit.docx"
        with zipfile.ZipFile(target) as z:
            contents = {n:z.read(n) for n in z.namelist()}
        contents["word/document.xml"] = contents["word/document.xml"].replace("第01集".encode(), "独立小剧场".encode())
        with zipfile.ZipFile(target,"w") as z:
            for n,b in contents.items():z.writestr(n,b)
        report=w.word_pair_module().check_bilingual_only(self.root,"work/skit.json","work/skit-cast.json","outputs/skit.docx")
        self.assertEqual(report["status"],"STRUCTURE_PASS",report)
        self.f.f.write("work/skit-report.json",report)
        receipt=w.read_json(self.root/"reviews/documents.json")
        receipt["documents"]=receipt["documents"][:1]
        receipt["documents"][0].update(path="outputs/skit.docx",sha256=w.file_hash(target))
        self.f.f.write("reviews/skit-document.json",receipt)
        self.p["opening_skit"]={"required":True,"concept":"SYNTHETIC independent mini event, not part of the source-story timeline.",
             **{key:self.ref(name) for key,name in {
               "script":"work/skit.json","cast":"work/skit-cast.json","main_cast":"work/cast.json",
               "bilingual":"outputs/skit.docx","report":"work/skit-report.json",
               "document_review":"reviews/skit-document.json"}.items()}}
        return self.p["opening_skit"]

    def test_legacy_without_node_is_unchanged(self):
        self.assertNotIn("opening_skit",self.p)
        self.assertFalse(self.errors())

    def test_new_full_project_cannot_drop_or_disable_required_skit(self):
        p=w.template("new-drama","New full project")
        self.assertTrue(p["opening_skit"]["required"])
        p["scope"]["full_event_inventory"]=True
        for node in (None,{"required":False}):
            if node is None:p.pop("opening_skit",None)
            else:p["opening_skit"]=node
            codes={e["code"] for e in w.check(p,self.path,"plan",include_reviews=False)["errors"]}
            self.assertIn("OPENING_SKIT_REQUIRED",codes)

    def test_three_documents_and_original_pair_unchanged(self):
        before=[(self.root/name).read_bytes() for name in ("outputs/es.docx","outputs/bi.docx","work/pair-report.json")]
        self.skit()
        self.assertFalse(self.errors())
        self.assertEqual(len(list((self.root/"outputs").glob("*.docx"))),3)
        self.assertEqual(before,[(self.root/name).read_bytes() for name in ("outputs/es.docx","outputs/bi.docx","work/pair-report.json")])

    def test_phase_requirements_and_prior_phase_isolation(self):
        before=w.fingerprint(self.p,self.path,"analysis")
        self.p["opening_skit"]={"required":True,"concept":""}
        self.assertIn("EMPTY_OR_PLACEHOLDER",self.errors("design"))
        self.p["opening_skit"]["concept"]="A standalone character reaction."
        self.assertFalse(self.errors("design"))
        self.assertIn("FILE_INVALID",self.errors("draft"))
        self.assertEqual(before,w.fingerprint(self.p,self.path,"analysis"))

    def test_cast_is_current_master_subset(self):
        node=self.skit()
        cast=w.read_json(self.root/"work/skit-cast.json")
        cast["characters"][0]["es"]="Wrong Person"
        self.f.f.write("work/skit-cast.json",cast)
        node["cast"]=self.ref("work/skit-cast.json")
        self.assertIn("OPENING_SKIT_CAST",self.errors("draft"))

    def test_both_source_drift_and_stale_report_are_detected(self):
        node=self.skit()
        source=w.read_json(self.root/"work/skit.json")
        source[0]["scenes"][0]["beats"][1]["zh"]="新的中文。"
        self.f.f.write("work/skit.json",source)
        self.assertIn("FILE_DRIFT",self.errors())
        node["script"]=self.ref("work/skit.json")
        self.assertIn("OPENING_SKIT_REPORT_STALE",self.errors())
        self.assertIn("OPENING_SKIT_CHECK",self.errors())

    def test_report_rehash_alone_does_not_adopt_report(self):
        node=self.skit()
        report=w.read_json(self.root/"work/skit-report.json")
        report["counts"]["speech_beats"]=999
        self.f.f.write("work/skit-report.json",report)
        node["report"]=self.ref("work/skit-report.json")
        self.assertIn("OPENING_SKIT_REPORT_STALE",self.errors())

    def test_separate_document_receipt_is_required(self):
        node=self.skit()
        node["document_review"]=self.ref("reviews/documents.json")
        self.assertIn("DELIVERY_DOCUMENT_REVIEW",self.errors())

    def test_mutation_invalidates_skit_and_aggregate_but_not_pair(self):
        self.skit()
        self.f.finalize()
        self.assertEqual(w.check(self.p,self.path,"delivery")["status"],"RECORDS_CURRENT")
        draft=w.fingerprint(self.p,self.path,"draft")
        final=w.fingerprint(self.p,self.path,"delivery","final_check")
        self.f.f.write("work/skit.json",w.read_json(self.root/"work/skit.json")+[])
        # Change bytes without changing semantic content.
        with (self.root/"work/skit.json").open("a",encoding="utf-8") as f:f.write("\n")
        self.assertNotEqual(draft,w.fingerprint(self.p,self.path,"draft"))
        self.assertNotEqual(final,w.fingerprint(self.p,self.path,"delivery","final_check"))
        self.assertIn("REVIEW_STALE",self.errors_with_reviews())
        pair=self.p["delivery_contract"]["word_pair"]
        self.assertEqual(w.word_pair_module().check(self.root,pair["script"],pair["cast"],pair["spanish"],pair["bilingual"]),
                         w.read_json(self.root/"work/pair-report.json"))

    def errors_with_reviews(self):
        return {e["code"] for e in w.check(self.p,self.path,"delivery")["errors"]}

    def test_render_page_bytes_are_bound(self):
        node=self.skit()
        before=w.fingerprint(self.p,self.path,"delivery")
        (self.root/"work/ES.png").write_bytes(b"invalid image")
        self.assertNotEqual(before,w.fingerprint(self.p,self.path,"delivery"))
        self.assertIn("FILE_DRIFT",self.errors())

    def test_main_document_cannot_be_reused_as_skit(self):
        node=self.skit()
        node["bilingual"]=self.ref("outputs/bi.docx")
        self.assertIn("OPENING_SKIT_COLLISION",self.errors())

    def test_malformed_node_is_not_silent_legacy(self):
        self.p["opening_skit"]=None
        self.assertIn("SCHEMA_TYPE",self.errors())

if __name__=="__main__":
    unittest.main()

