"""Offline regression tests. Run python -m unittest test_report_layouts from backend."""
from unittest import TestCase
from unittest.mock import patch, MagicMock
from pathlib import Path
import tempfile
import pymupdf
from app.services.layout import interpret, years, disclosures
from app.services.evidence import structured, answer
from app.services.pdf_service import extract_pdf_text

class LayoutTests(TestCase):
    def read(self,kind,lines):
        scope=('consolidated',kind,(2026,2025),'INR','crore',10000000)
        return {r['metric']:r['value'] for r in interpret(scope,[(1,s) for s in lines]) if r['financial_year']==2026}

    def test_components_must_reconcile(self):
        rows=['Sale of goods 180 120','Sale of services 20 30','Other income 15 10','Total income 215 160']
        self.assertEqual(self.read('pl',rows)['revenue'],200)
        self.assertNotIn('revenue',self.read('pl',rows[:-1]+['Total income 215 161']))

    def test_two_debt_sections(self):
        first=['Current liabilities','Borrowings 20 19']
        self.assertNotIn('total_debt',self.read('bs',first))
        self.assertEqual(self.read('bs',first+['Non-current liabilities','Borrowings 70 60'])['total_debt'],90)

    def test_unlabelled_total(self):
        lines=['Current Assets','Inventories 33 30','Receivables 22 20']
        self.assertEqual(self.read('bs',lines+['55 50'])['current_assets'],55)
        self.assertNotIn('current_assets',self.read('bs',lines+['54 50']))

    def test_years_and_negative(self):
        self.assertEqual(years(['FY2023-24 FY2024-25']),(2024,2025))
        self.assertIsNone(years(['2026 2024']))
        self.assertEqual(self.read('pl',['Net income (20.51) 32.50'])['net_profit'],-20.51)

    def test_no_mixing_ratios(self):
        page={'text':'Standalone\nConsolidated\n2026\n2025\n2026\n2025\nOperating margin (%)\n5\n4\n10\n11','page_number':8}
        self.assertEqual(disclosures([page],'consolidated',2026)['operating_profit_margin']['current'],10)
        self.assertFalse(disclosures([page],'consolidated',2027))

    def test_unseen_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'unknown.pdf'
            with pymupdf.open() as d:
                page=d.new_page()
                page.insert_text((40,60),'Consolidated Statements of Earnings\nUSD in millions\n2023 2024\nNet sales 110 121\nNet income 5 7')
                d.save(path)
            a=structured(path,'How did revenue change?')
            self.assertIn('USD 121.00 million',a['answer'])
            self.assertIn('10.00%',a['answer'])
            self.assertEqual(a['sources'],[{'page_number':1}])

    def test_bad_page_withheld(self):
        from app.services.gemini_service import generate_financial_answer
        client=MagicMock()
        client.models.generate_content.return_value.text='Supplier delays [Page 79].'
        with patch('app.services.gemini_service.get_gemini_client',return_value=client):
            r=generate_financial_answer('What issues were disclosed?',[dict(page_number=3,text='Supplier delays')])
            self.assertEqual(r['sources'],[])
            self.assertNotIn('79',r['answer'])

    def test_local_search(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'test.pdf'
            with pymupdf.open() as d:
                d.new_page().insert_text((40,60),'Supply chain delays due to severe storms.')
                d.new_page().insert_text((40,60),'New processes reduce energy usage.')
                d.save(path)
            with patch.dict('os.environ',{'GEMINI_API_KEY':''}),patch('app.services.rag_service.hybrid_search',return_value=[]):
                r=answer(path,'What caused supply chain delays?',5)
                self.assertEqual(r['answer_method'],'search_only')
                self.assertEqual(r['sources'],[{'page_number':1}])
