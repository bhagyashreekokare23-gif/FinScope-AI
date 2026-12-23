import os
import logging

import pymupdf

def extract_pdf_text(pdf_path):
    """
    Extract text from a PDF while preserving original page numbers.
    """

    extracted_pages = []

    try:
        with pymupdf.open(pdf_path) as document:

            total_pages = len(document)

            for page_number, page in enumerate(document, start=1):

                page_text = page.get_text("text").strip()

                ocr = False
                if len(page_text)<55 and os.getenv('FINSCOPE_OCR','0')=='1' and page.get_images():
                    try:
                        layer=page.get_textpage_ocr(language=os.getenv('FINSCOPE_OCR_LANG','eng'),dpi=240,full=True)
                        candidate=page.get_text('text',textpage=layer,sort=True).strip()
                        if len(candidate)>len(page_text):
                            ocr=True
                            page_text=candidate
                    except Exception as exc:
                        logging.warning('OCR unavailable for page %s (%s). Check TESSDATA_PREFIX.',page_number,type(exc).__name__)
                if page_text:
                    extracted_pages.append({
                        "page_number": page_number,
                        "text": page_text,
                        "ocr": ocr,
                        "word_count": len(page_text.split())
                    })

        return {
            "total_pages": total_pages,
            "pages_with_text": len(extracted_pages),
            "pages": extracted_pages
        }

    except Exception as error:
        raise ValueError(
            f"PDF extraction failed: {str(error)}"
        ) from error
