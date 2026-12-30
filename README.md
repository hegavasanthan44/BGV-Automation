# Generate unsigned vendor BGV report — merge upgrade

For the existing Multi-Company BGV Automation Agent after the authorized original-document vendor handoff upgrade.

This adds a **Generate BGV Report** button to the same vendor portal. No new case, document upload, Gemini reanalysis, email configuration, credentials, or database migration is required.

## Install on Windows PowerShell

1. Pause automation, wait for any active work to finish, and stop your existing demo launcher with Ctrl+C.
2. Extract this ZIP into Downloads. Run these commands from the existing project root:

```powershell
$merge = "$env:USERPROFILE\Downloads\BGV_Vendor_Report_Generation_Merge"
python "$merge\apply_vendor_report.py" --project . --check
python "$merge\apply_vendor_report.py" --project .
python -m unittest discover -s tests -p test_vendor_report_generation.py -v
python "$merge\apply_vendor_report.py" --project . --check
```

If the ZIP was extracted to another path, set `$merge` to the folder containing `apply_vendor_report.py`. If preflight detects unexpected changed files, stop and resolve the conflict rather than overwriting them. The installer backs up edited code; it does not modify the application's case data, .env or secrets.

The report uses the existing ReportLab dependency. If ReportLab is missing, install it in the environment used by the app:
```powershell
python -m pip install "reportlab>=4,<5"
```

3. Restart the existing deployment:
```powershell
python -m scripts.run_demo --with-worker --confirm-fictional --open-recruiter
```
The legacy launcher and its existing safeguards are retained. Original cases still need the previously approved original-document configuration and vendor grant. Resume automation if paused.

## Use your current case

- Open your existing vendor invitation in the authorized local portal and enter the separate recruiter-issued code.
- Confirm authorized review. After all existing document and independent verification items have a saved Passed result and nonblank remarks, click **Generate BGV Report**.
- Click **Download unsigned BGV report**. Inspect the generated PDF, including the recorded results, remarks and any conditional requirements. Enter the representative name, designation, actual verification completion date, signature and signing date using an approved signing process (or print, sign and scan). The system never creates a vendor signature.
- Upload the signed report using the existing **Submit signed report** flow when the signed-report request has been accepted by Gmail. HR must inspect the signed report and separately approve closure under the existing process.

## Data and security

The server regenerates the document from the exact approved inventory and current recorded vendor items after existing case-scoped access/grant, expiry, freshness, revocation and access-code checks. It logs a generation event with the package and result snapshot fingerprints, but does not submit or store the PDF as a signed report. The download is not emailed to anyone. Cached draft buttons are invalidated on the next authenticated refresh if the recorded results change; already downloaded copies cannot be recalled, so regenerate before signing if any result or remark changes.

The generated report includes the authorized reference name, company, case reference, vendor, BGV type, independent checks and document entries, saved vendor remarks, conditional items, saved AI counts and blank signing fields. It deliberately omits reference-form DOB, addresses, phone numbers, UAN and other direct form identifiers. Avoid unnecessary sensitive data in remarks or filenames. Vendor-entered remarks may contain sensitive material; check the PDF before sharing. Fictional test reports are clearly labelled as such. Original reports require the same existing authorization as original document access.

The generation timestamp is not the actual date a vendor performed checks. Record the latter in the signing section. The PDF does not attest document authenticity, manufacture outcomes or signatures, authenticate uploaded signatures, or make employment decisions. The existing upload checks and HR final inspection remain the controls for signed-report acceptance. This is a local workspace feature; remote-access deployment is unchanged.

Most English and Latin-character text works with ReportLab's bundled Vera font. Common installed Windows TrueType fonts are tried for additional characters. For unsupported characters, an optional path to a suitable locally licensed TrueType font may be supplied with `BGV_VENDOR_REPORT_FONT`. Review multilingual rendering and the entire generated report before signing; complex-script rendering may depend on the installed fonts and PDF engine.

## Tests

Eight new offline tests check PDF contents and pagination, exact inventory, unchanged signature/upload gates, fictional marking, access enforcement and result fingerprint changes. Existing local regression tests are also run on a reconstructed application. No live PostgreSQL, real candidate data, Gmail, or Windows portal is used for those tests.
