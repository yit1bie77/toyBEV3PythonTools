import csv
import sys
import os
import matplotlib.pyplot as plt

CSV_PATH = sys.argv[1] if len(sys.argv) > 1 else "timestamps.csv"

if not os.path.isfile(CSV_PATH):
    print(f"CSV not found: {CSV_PATH}")
    sys.exit(1)

# Read semicolon-delimited CSV and take last three columns
headers = []
rows = []
with open(CSV_PATH, 'r', newline='') as f:
    reader = csv.reader(f, delimiter=';')
    for i, row in enumerate(reader):
        if i == 0:
            headers = row
        else:
            rows.append(row)

if len(headers) < 3:
    print("CSV has fewer than 3 columns; cannot plot last three.")
    sys.exit(1)

last3_headers = headers[-3:]
series = [[], [], []]
for r in rows:
    try:
        # Attempt to parse as float; empty cells become None and are skipped
        vals = [float(r[-3]) if r[-3] != '' else None,
                float(r[-2]) if r[-2] != '' else None,
                float(r[-1]) if r[-1] != '' else None]
    except Exception:
        # If parsing fails, skip row
        vals = [None, None, None]
    for idx in range(3):
        series[idx].append(vals[idx])

# Build x-axis as simple index
x = list(range(1, len(rows) + 1))

plt.figure(figsize=(10, 6))
for idx, (label, data) in enumerate(zip(last3_headers, series)):
    # Filter out None values for plotting continuity
    y = [d if d is not None else float('nan') for d in data]
    plt.plot(x, y, label=label)

plt.title('Timestamp Differences (last three columns)')
plt.xlabel('Row Index')
plt.ylabel('Delta [ms]')
plt.legend()
plt.grid(True, alpha=0.3)
plt.tight_layout()
plt.show()
