"""Run from backend with python -m unittest test_report_library."""
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from tempfile import TemporaryDirectory
from fastapi.testclient import TestClient
from app import main, library_routes


class ReportLibraryTests(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder=Path(tmp.name)/"reports"
        self.folder.mkdir()
        for module in (main,library_routes):
            swap=patch.object(module,"REPORTS_DIR",self.folder)
            swap.start()
            self.addCleanup(swap.stop)
        self.client=TestClient(main.app)
        self.addCleanup(self.client.close)

    def test_restoration_and_rename(self):
        result=self.client.post("/api/reports/upload",params={"company":"My Company"},
                                files={"file":("annual.pdf",b"%PDF-test","application/pdf")})
        name=result.json()["stored_filename"]
        library_routes.snapshot(self.folder/name,{"current_year":{"financial_year":2026}})
        r=self.client.put("/api/library/"+name,json={"company":"Updated"})
        self.assertEqual(r.status_code,200)
        with TestClient(main.app) as new:
            saved=new.get("/api/library").json()["reports"][0]
            self.assertEqual(saved["filename"],"annual.pdf")
            self.assertEqual(saved["company"],"Updated")
            self.assertEqual(saved["analysis"]["current_year"]["financial_year"],2026)
            self.assertEqual(new.get("/api/library/"+name+"/pdf").content,b"%PDF-test")
        (self.folder/name).write_bytes(b"%PDF-changed")
        self.assertIsNone(self.client.get("/api/library").json()["reports"][0]["analysis"])
        (self.folder/name).unlink()
        self.assertEqual(self.client.get("/api/library").json()["reports"],[])

    def test_earlier_upload(self):
        name="d"*32+".pdf"
        (self.folder/name).write_bytes(b"%PDF-older")
        self.assertEqual(self.client.get("/api/library").json()["older"][0]["id"],name)
        self.assertEqual(self.client.put("/api/library/"+name,json={"company":"  "}).status_code,422)
        self.client.put("/api/library/"+name,json={"company":"Issuer"})
        data=self.client.get("/api/library").json()
        self.assertFalse(data["older"])
        self.assertEqual(data["reports"][0]["company"],"Issuer")

    def test_invalid_files(self):
        (self.folder/"unrelated.pdf").write_bytes(b"%PDF-unrelated")
        self.assertEqual(self.client.get("/api/library/unrelated.pdf/pdf").status_code,404)
        self.assertEqual(self.client.post("/api/reports/upload",files={"file":("bad.pdf",b"invalid")}).status_code,400)
        self.assertEqual(self.client.get("/api/library").json(),{"reports":[],"older":[]})
