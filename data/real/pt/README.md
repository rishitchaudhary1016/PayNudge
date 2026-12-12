# Real receipt photos (Portugal) - test data

60 phone photos of real shop receipts and invoices, with their field labels. Picked at random (seed 7) from the
1,003 in **InvoicesReceiptsPT** by Francisco Cruz, published on Hugging Face
(https://huggingface.co/datasets/Francisco-Cruz/InvoicesReceiptsPT) under the
**Apache License 2.0** (https://www.apache.org/licenses/LICENSE-2.0). The files are unchanged.

- `images/` the photos, `labels/` the dataset's labels (company, date, address, total, invoice number, VAT)
- `truth.json` labels turned into PayNudge fields; where PayNudge and the label disagreed, the photo was
  checked and the correction is recorded in `label_fix`

Why they are here: they are real, messy phone photos, and they are documents PayNudge should **refuse** to make
a payment link for (amounts in euros, already paid at the till, no client). See `docs/real_data_report.md`.
