from pathlib import Path
import fitz

output = Path("review_samples")
output.mkdir(exist_ok=True)
for year in (2025, 2024):
    with fitz.open() as pdf:
        p = pdf.new_page()
        p.insert_text((50, 60), "SYNTHETIC TEST DOCUMENT", fontsize=18)
        p.insert_text((50, 95), f"Graduation Certificate\nFull Name: Demo Candidate\nDate of Birth: 2000-01-01\nGraduation Year: {year}\nNo real personal information. Not official.", fontsize=12)
        pdf.save(output / f"graduation_{year}.pdf")
print("Created two fictional test certificates in review_samples.")
