from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pandas as pd
import requests


PAGE_URL = "https://www.cobbtax.gov/property/delinquent_taxes/index.php"
PDF_URL = (
    "https://www.cobbtax.gov/Property/Delinquent/Delinquent/"
    "Excess%20Funds%20for%20web%20site%20Excel%20Template%20Seal_May.pdf"
    "?t=202605120819180"
)

FALLBACK_PDF_URL = (
    "https://cms9files.revize.com/cobbcounty/Property/Delinquent/Delinquent/"
    "Excess%20Funds%20for%20web%20site%20Excel%20Template%20Seal_May.pdf"
    "?t=202605120819180"
)

BASE_DIR = Path(__file__).resolve().parent
PDF_FILE = BASE_DIR / "cobb_excess_funds.pdf"
CSV_FILE = BASE_DIR / "cobb_excess_funds.csv"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/125 Safari/537.36"
}

def clean_text(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()

def download_pdf() -> Path:
  
    page_response = requests.get(PAGE_URL, headers=HEADERS, timeout=60)
    page_response.raise_for_status()
    print(f"Visited page: {PAGE_URL}")

    for url in [PDF_URL, FALLBACK_PDF_URL]:
        response = requests.get(url, headers=HEADERS, timeout=90)
        if response.ok and response.content[:4] == b"%PDF":
            PDF_FILE.write_bytes(response.content)
            print(f"Downloaded PDF: {PDF_FILE}")
            print(f"PDF URL used: {url}")
            return PDF_FILE

        print(f"PDF download failed from: {url} | status={response.status_code}")

    raise RuntimeError("Could not download the Cobb Excess Funds PDF.")


def extract_pdf_rows(pdf_path: Path) -> list[dict[str, str]]:
    import pdfplumber

    rows: list[dict[str, str]] = []

    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            lines: dict[float, list[dict[str, Any]]] = {}

            for word in page.extract_words() or []:
                text = word["text"]
                top = round(float(word["top"]), 1)
                x0 = float(word["x0"])

               
                if top < 210 or top > 720:
                    continue
                if text in {"(770)", "528-8600", "www.cobbtax.gov", "tax@cobbtax.gov"}:
                    continue

                matched_top = None
                for existing_top in lines:
                    if abs(existing_top - top) <= 2:
                        matched_top = existing_top
                        break

                if matched_top is None:
                    matched_top = top
                    lines[matched_top] = []

                lines[matched_top].append({"text": text, "x0": x0})

            for _, words in sorted(lines.items()):
                date_words = [w["text"] for w in words if w["x0"] < 105]
                date_of_sale = clean_text(" ".join(date_words))

                if not re.match(r"^\d{1,2}/\d{1,2}/\d{4}$", date_of_sale):
                    continue

                purchaser = " ".join(w["text"] for w in words if 105 <= w["x0"] < 295)
                owner = " ".join(w["text"] for w in words if 295 <= w["x0"] < 497)
                parcel_id = " ".join(w["text"] for w in words if 497 <= w["x0"] < 592)
                excess_funds = " ".join(w["text"] for w in words if 592 <= w["x0"] < 676)
                pending_claim = " ".join(w["text"] for w in words if w["x0"] >= 676)

                rows.append(
                    {
                        "county": "Cobb County",
                        "state": "GA",
                        "date_of_sale": date_of_sale,
                        "purchaser": clean_text(purchaser),
                        "owner": clean_text(owner),
                        "parcel_id": clean_text(parcel_id),
                        "parcel_id_clean": clean_text(parcel_id).replace("-", ""),
                        "excess_funds": clean_text(excess_funds),
                        "pending_claim": clean_text(pending_claim),
                        "source_page": PAGE_URL,
                    }
                )

    return rows


def main() -> None:
    pdf_path = download_pdf()
    rows = extract_pdf_rows(pdf_path)

    df = pd.DataFrame(rows)
    df.to_csv(CSV_FILE, index=False)

    print(f"Rows extracted: {len(df)}")
    print(f"CSV saved: {CSV_FILE}")


if __name__ == "__main__":
    main()