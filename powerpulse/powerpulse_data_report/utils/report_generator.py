import csv
import pandas as pd
from fpdf import FPDF

def generate_csv(user_id, data):
    filename = f"/tmp/{user_id}_report.csv"
    keys = data[0].keys() if data else []
    with open(filename, 'w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=keys)
        writer.writeheader()
        writer.writerows(data)
    return filename

def generate_excel(user_id, data):
    filename = f"/tmp/{user_id}_report.xlsx"
    df = pd.DataFrame(data)
    df.to_excel(filename, index=False)
    return filename

def generate_pdf(user_id, data):
    filename = f"/tmp/{user_id}_report.pdf"
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Arial", size=12)
    for row in data:
        pdf.cell(200, 10, txt=str(row), ln=True)
    pdf.output(filename)
    return filename
