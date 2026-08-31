# ZIM-VAT Automator 🇿🇼

A single-file Streamlit application for calculating and reconciling a Zimbabwe VAT return from accounting transactions.

## Features

- 15.5% standard VAT rate configuration.
- Separate 0% zero-rated and 10% export treatment.
- Output VAT calculation from VAT-exclusive or VAT-inclusive amounts.
- Allowable input VAT calculation.
- Input-tax eligibility checks for invoice validity, taxable use and the 12-month claim window.
- Output/input adjustments.
- VAT withheld credits.
- Imported-services reverse-charge support.
- Transaction-level audit trail.
- CSV/Excel upload and editable transaction grid.
- VAT return summary and downloadable audit CSV.
- Compliance/data-quality warnings.
- Loading/progress screen.
- Responsive Streamlit UI with dashboard, return, transactions and audit pages.

## Important tax basis

The application was designed against current ZIMRA material available at the build date (31 August 2026), including:

- ZIMRA VAT Mechanics guidance: standard VAT rate 15.5%; VAT7 output/input calculation; input-tax documentation and claim-window requirements.
- ZIMRA 2026 public notices concerning the change from 15% to 15.5% effective 1 January 2026.
- ZIMRA 2026 notices concerning TaRMS, FDMS and fiscal tax invoices.
- ZIMRA material on the 10% export rate introduced under Finance Act changes.

Tax legislation, public notices, filing dates and transaction-specific rules can change. This application is a calculation/reconciliation aid and does not replace the official TaRMS VAT return or professional advice.

## Input format

Required columns:

`transaction_id,date,type,description,amount,amount_includes_vat,vat_category`

Recommended optional columns:

`vat_rate,input_claim,invoice_valid,invoice_date,taxable_use_pct,adjustment_output,adjustment_input,vat_withheld,imported_service,currency,notes`

### Transaction types

- `sale`
- `purchase`
- `input`
- `expense`
- `asset`
- `output`
- `income`

### VAT categories

- `standard`
- `zero`
- `exempt`
- `10_export`
- `out_of_scope`

## Run locally

```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

pip install -r requirements.txt
streamlit run app.py
```

## Streamlit Cloud deployment

1. Create a GitHub repository, e.g. `zim-vat-automator`.
2. Upload `app.py`, `sample_transactions.csv`, `requirements.txt` and `README.md`.
3. In Streamlit Community Cloud, choose the GitHub repository.
4. Set the main file to `app.py`.
5. Deploy.
6. Test with `sample_transactions.csv`.
7. Reconcile the result to your accounting records before using it for a live VAT return.

## Git commands

```bash
git init
git add app.py sample_transactions.csv requirements.txt README.md
git commit -m "Initial ZIM-VAT Automator"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/zim-vat-automator.git
git push -u origin main
```

## Disclaimer

This system does not submit to ZIMRA, access FDMS/TaRMS, or guarantee legal compliance. It should be reviewed against the applicable VAT Act, Finance Act amendments, ZIMRA public notices, taxpayer category and the exact return period before filing.
