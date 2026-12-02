"""Add ESU column to Nebraska school datasets.

District names differ between the ESU sheet ("ALLEN 70") and the NDE data files
("ALLEN CONSOLIDATED SCHOOLS"). The enrollment-option file has an AGENCYID
(e.g. 26-0070-000) whose first 7 characters equal the ESU sheet's Base_Code,
so it is used as the bridge: district name -> base code -> ESU.

Usage: python3 add_esu.py <folder with source CSVs> <output folder>
"""
import csv
import sys
from pathlib import Path

src = Path(sys.argv[1])
out = Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)


def read(name):
    with open(src / name, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write(name, rows, fields):
    with open(out / name, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def norm(s):
    return " ".join(s.strip().upper().split())


# --- ESU lookup by base code -------------------------------------------------
esu_by_code = {r["Base_Code"].strip(): r["ESU"].strip() for r in read("ESUS - Sheet1.csv")}

# Codes in the NDE files that differ from the ESU sheet (unified systems,
# consolidations, renumbering). Mapped to the ESU sheet's code for the same district.
CODE_FIX = {
    "01-0003": "01-2003",  # Kenesaw
    "01-0018": "01-2018",  # Hastings
    "01-0090": "01-1990",  # Adams Central
    "02-0009": "02-2009",  # Neligh-Oakdale
    "02-0018": "02-2018",  # Elgin
    "04-0001": "04-2001",  # Banner County
    "05-0071": "05-1971",  # Sandhills
    "06-0001": "06-2001",  # Boone Central
    "06-0017": "06-2017",  # St Edward
    "06-0075": "06-1975",  # Riverside
    "07-0006": "07-2006",  # Alliance
    "07-0010": "07-2010",  # Hemingford
    "08-0051": "08-1951",  # Boyd County
    "09-0010": "09-2010",  # Ainsworth
    "10-0002": "10-2002",  # Gibbon
    "10-0007": "10-2007",  # Kearney
    "10-0009": "10-2009",  # Elm Creek
    "10-0019": "10-2019",  # Shelton
    "10-0069": "10-1969",  # Ravenna
    "11-0001": "11-2001",  # Tekamah-Herman
    "11-0014": "11-2014",  # Oakland-Craig
    "11-0020": "11-2020",  # Lyons-Decatur Northeast
    "12-0056": "12-1956",  # David City
    "30-0001": "76-0090",  # Exeter-Milligan -> now Exeter-Milligan-Friend 90
    "76-0068": "76-0090",  # Friend          -> now Exeter-Milligan-Friend 90
    "65-2005": "65-0005",  # South Central NE Unified 5 -> Lawrence/Nelson 5 (ESU 9)
    "85-2001": "85-0094",  # Bruning-Davenport Unified -> Bruning 94 (ESU 5)
}


def esu_for_code(code):
    return esu_by_code.get(CODE_FIX.get(code, code), "")


# --- district name -> base code (from enrollment file) -----------------------
enr = read("nebraska_enrollment_option_rejections_2023_24.csv")
code_by_name = {norm(r["DISTRICT NAME"]): r["AGENCYID"].strip()[:7] for r in enr}
# Names that appear in other years but not in the 2023-24 enrollment file.
code_by_name.update({
    "SANTEE COMMUNITY SCHOOLS": "54-0505",          # renamed Isanti Community School
    "LAWRENCE - NELSON PUBLIC SCHOOLS": "65-0005",  # Lawrence/Nelson 5
    "SANDY CREEK SCHOOLS": "18-0501",               # Sandy Creek 1C
})

unmatched = []

# --- enrollment option rejections + ESU --------------------------------------
for r in enr:
    r["ESU"] = esu_for_code(r["AGENCYID"].strip()[:7])
    if not r["ESU"]:
        unmatched.append(("enrollment", r["DISTRICT NAME"]))
write("nebraska_enrollment_option_rejections_2023_24_ESU.csv", enr,
      ["ESU"] + [k for k in enr[0] if k != "ESU"])

# --- retention JOIN spedall, per year -----------------------------------------
YEARS = [("2020_2021", "2021"), ("2021_2022", "2122"), ("2022_2023", "2223"),
         ("2023_2024", "2324"), ("2024_2025", "2425")]
RET_COLS = ["SPED teacher count (district)", "% retained (district)",
            "Retention level status (district)"]
SPED_COLS = ["County", "SchoolYear", "SpecialEducationCount", "SpecialEducationPercent"]
FIELDS = ["ESU", "Base_Code", "School District Name"] + SPED_COLS + RET_COLS

for ret_year, sped_year in YEARS:
    ret = {norm(r["School District Name"]): r
           for r in read(f"nebraska_sped_teacher_retention_{ret_year}.csv")}
    sped = {norm(r["Name"]): r for r in read(f"spedall - {sped_year}.csv")}
    rows = []
    for name in sorted(set(ret) | set(sped)):  # full outer join on district name
        r, s = ret.get(name, {}), sped.get(name, {})
        if not r or not s:
            unmatched.append((f"{ret_year} join", f"{name} (only in {'retention' if r else 'spedall'})"))
        code = code_by_name.get(name, "")
        row = {"School District Name": name, "Base_Code": code, "ESU": esu_for_code(code) if code else ""}
        row.update({c: s.get(c, "") for c in SPED_COLS})
        row.update({c: r.get(c, "") for c in RET_COLS})
        if not row["ESU"]:
            unmatched.append((f"{ret_year} ESU", name))
        rows.append(row)
    write(f"sped_retention_joined_{ret_year}_ESU.csv", rows, FIELDS)
    print(f"{ret_year}: {len(rows)} rows ({len(ret)} retention, {len(sped)} spedall)")

print(f"enrollment: {len(enr)} rows")
print("Unmatched:", unmatched or "none")
