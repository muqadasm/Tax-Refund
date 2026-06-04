

from __future__ import annotations

import argparse
import re
from pathlib import Path
from urllib.parse import quote_plus

import pandas as pd


BASE_DIR = Path(__file__).resolve().parent
SOURCE_CSV = BASE_DIR / "cobb_excess_funds.csv"
UPLOAD_CSV = BASE_DIR / "skiptrace_upload.csv"
FINAL_CSV = BASE_DIR / "final_contacts_with_emails.csv"


COMPANY_WORDS = {
    "LLC",
    "INC",
    "LTD",
    "LP",
    "CORP",
    "COMPANY",
    "PROPERTIES",
    "HOMES",
    "REALTY",
    "INVESTMENTS",
    "FOUNDATION",
    "TRUST",
}


def clean_text(value: object) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def is_company_name(name: str) -> bool:
    tokens = {token.strip(".,&").upper() for token in name.split()}
    return bool(tokens & COMPANY_WORDS)


def build_truepeople_url(owner: str) -> str:
    return (
        "https://www.truepeoplesearch.com/results?"
        f"name={quote_plus(owner)}&citystatezip=GA"
    )


def build_thatsthem_url(owner: str) -> str:
    return f"https://thatsthem.com/name/{quote_plus(owner)}"


def build_google_email_url(owner: str) -> str:
    query = f'"{owner}" email Georgia'
    return f"https://www.google.com/search?q={quote_plus(query)}"


def prepare_upload() -> None:
    if not SOURCE_CSV.exists():
        raise RuntimeError(
            f"Input not found: {SOURCE_CSV}\n"
            "First run the PDF-to-CSV script."
        )

    df = pd.read_csv(SOURCE_CSV)

    rows = []
    for _, row in df.iterrows():
        owner = clean_text(row.get("owner", ""))
        parcel_id = clean_text(row.get("parcel_id", ""))

        rows.append(
            {
                "owner_name": owner,
                "company_or_person": "company" if is_company_name(owner) else "person",
                "county": clean_text(row.get("county", "Cobb County")),
                "state": clean_text(row.get("state", "GA")),
                "parcel_id": parcel_id,
                "parcel_id_clean": clean_text(row.get("parcel_id_clean", "")),
                "excess_funds": clean_text(row.get("excess_funds", "")),
                "pending_claim": clean_text(row.get("pending_claim", "")),
                "truepeople_search": build_truepeople_url(owner),
                "thatsthem_search": build_thatsthem_url(owner),
                "google_email_search": build_google_email_url(owner),
                "email_1": "",
                "email_2": "",
                "phone_1": "",
                "matched_address": "",
                "contact_source": "",
                "notes": "",
            }
        )

    out = pd.DataFrame(rows)
    out.to_csv(UPLOAD_CSV, index=False)
    print(f"Upload/search file saved: {UPLOAD_CSV}")
    print("Use this file with BatchData / PropStream / REISkip, or fill emails manually.")


def find_column(df: pd.DataFrame, candidates: list[str]) -> str | None:
    normalized = {str(col).lower().strip().replace(" ", "_"): col for col in df.columns}
    for candidate in candidates:
        if candidate in normalized:
            return normalized[candidate]
    return None


def merge_results(results_path: Path) -> None:
    if not SOURCE_CSV.exists():
        raise RuntimeError(f"Input not found: {SOURCE_CSV}")
    if not results_path.exists():
        raise RuntimeError(f"Results file not found: {results_path}")

    source = pd.read_csv(SOURCE_CSV)
    results = pd.read_csv(results_path)

    source["owner_key"] = source["owner"].astype(str).str.lower().str.replace(r"\s+", " ", regex=True).str.strip()
    results_owner_col = find_column(results, ["owner_name", "owner", "name", "full_name"])
    results_email_col = find_column(results, ["email_1", "email", "email_address", "primary_email"])
    results_phone_col = find_column(results, ["phone_1", "phone", "phone_number", "primary_phone"])
    results_address_col = find_column(results, ["matched_address", "address", "mailing_address"])

    if not results_owner_col:
        raise RuntimeError("Could not find owner/name column in results CSV.")
    if not results_email_col:
        raise RuntimeError("Could not find email column in results CSV.")

    results["owner_key"] = (
        results[results_owner_col]
        .astype(str)
        .str.lower()
        .str.replace(r"\s+", " ", regex=True)
        .str.strip()
    )

    keep_cols = ["owner_key", results_email_col]
    rename = {results_email_col: "email_1"}

    if results_phone_col:
        keep_cols.append(results_phone_col)
        rename[results_phone_col] = "phone_1"
    if results_address_col:
        keep_cols.append(results_address_col)
        rename[results_address_col] = "matched_address"

    clean_results = results[keep_cols].rename(columns=rename)
    clean_results = clean_results.drop_duplicates(subset=["owner_key"], keep="first")

    final = source.merge(clean_results, on="owner_key", how="left")
    final = final.drop(columns=["owner_key"])
    final["email_status"] = final["email_1"].fillna("").apply(
        lambda value: "email_found" if str(value).strip() else "no_email_found"
    )

    final.to_csv(FINAL_CSV, index=False)
    print(f"Final merged file saved: {FINAL_CSV}")


def main() -> None:
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("prepare")

    merge_parser = subparsers.add_parser("merge")
    merge_parser.add_argument("--results", type=Path, required=True)

    args = parser.parse_args()

    if args.command == "prepare":
        prepare_upload()
    elif args.command == "merge":
        merge_results(args.results)


if __name__ == "__main__":
    main()
