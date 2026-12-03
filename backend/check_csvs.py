import os
import glob
import pandas as pd

# Check CSV files in data
csv_files = glob.glob("data/**/*.csv", recursive=True) + glob.glob("backend/**/*.csv", recursive=True)
for f in csv_files:
    try:
        df = pd.read_csv(f, nrows=2)
        cols = [c for c in df.columns if any(k in c.lower() for k in ["boron", "na", "ex", "tex"])]
        if cols:
            print(f, cols)
    except Exception as e:
        pass
