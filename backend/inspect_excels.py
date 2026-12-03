import openpyxl
import glob

for p in glob.glob("**/*.xlsx", recursive=True) + glob.glob("**/*.xls", recursive=True):
    if "node_modules" in p or ".git" in p:
        continue
    try:
        wb = openpyxl.load_workbook(p, read_only=True)
        print(f"EXCEL: {p} -> {wb.sheetnames}")
        for s in wb.sheetnames:
            ws = wb[s]
            print(f"   Sheet '{s}': {ws.max_row} rows, {ws.max_column} cols")
    except Exception as e:
        print(f"Error reading {p}: {e}")
