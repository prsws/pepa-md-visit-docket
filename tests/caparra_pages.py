"""Invented pages in the Plaza Caparra layout. Every name, number, date and
result here is made up; only the lab's name is real."""
KEYS = ("test_name", "unit", "value", "graphic", "low", "high")
IN, LEFT, RIGHT = "[ * ]", "*[ ]", "[ ]*"
NAME_WIDTH = 24  # a name this long runs straight into its unit

# Each page is a list of rows (name, unit, value, graphic, low, high) or headings (a string).
PAGES = {
    # The original smoke-test page, unchanged.
    "dotted": [[
        ("WHITE BLOOD COUNT", "X10-3/C.MM", "7.20", IN, "4.80", "10.80"),
        ("RED BLOOD COUNT", "X10-6/C.MM", "4.61", IN, "4.00", "5.50"),
        ("HEMOGLOBIN", "G/DL", "14.10", IN, "12.00", "18.00"),
        ("HEMATOCRIT", "%", "41.00", IN, "36.00", "52.00"),
        ("PLATELETS", "x10^3", "212.00", IN, "140.00", "400.00"),
        ("LYMPHOCYTES %", "%", "22.00", LEFT, "25.00", "52.00"),
        ("MONOCYTES", "%", "6.10", IN, "0.00", "12.00"),
        ("GLUCOSE", "MG/DL", "88", IN, "70", "99"),
        ("SODIUM", "MMOL/L", "141", IN, "136", "145"),
        ("CREATININE", "MG/DL", "1.02", IN, "0.70", "1.30"),
    ]],
    # Section headings, the same name as a percentage and as a count, two pages.
    "groups": [[
        "HEMATOLOGY",
        ("WHITE BLOOD COUNT", "X10-3/C.MM", "6.35", IN, "4.80", "10.80"),
        ("HEMOGLOBIN", "G/DL", "11.40", LEFT, "12.00", "18.00"),
        "DIFFERENTIAL",
        ("NEUTROPHILS", "%", "58.20", IN, "40.00", "74.00"),
        ("LYMPHOCYTES", "%", "31.70", IN, "25.00", "52.00"),
        ("MONOCYTES", "%", "7.90", IN, "0.00", "12.00"),
        ("EOSINOPHILS", "%", "2.20", IN, "0.00", "7.00"),
        ("NEUTROPHILS", "X10-3/C.MM", "3.70", IN, "1.90", "8.00"),
        ("LYMPHOCYTES", "X10-3/C.MM", "2.01", IN, "1.20", "5.60"),
        ("MONOCYTES", "X10-3/C.MM", "0.50", IN, "0.00", "1.30"),
        ("EOSINOPHILS", "X10-3/C.MM", "0.14", IN, "0.00", "0.80"),
    ], [
        "CHEMISTRY",
        ("GLUCOSE", "MG/DL", "104", RIGHT, "70", "99"),
        ("UREA NITROGEN", "MG/DL", "17", IN, "7", "25"),
        ("POTASSIUM", "MMOL/L", "4.4", IN, "3.5", "5.1"),
        "THYROID",
        ("TSH", "UIU/ML", "2.310", IN, "0.450", "4.500"),
        ("FREE T4", "NG/DL", "1.12", IN, "0.82", "1.77"),
    ]],
    # Names that run into the unit, and the asterisk left, inside and right.
    "glued": [[
        ("CHOLESTEROL", "MG/DL", "231", RIGHT, "100", "200"),
        ("HIGH DENSITY LIPOPRO CHO", "MG/DL", "38", LEFT, "40", "60"),
        ("LOW DENSITY LIPOPROT CHO", "MG/DL", "148", RIGHT, "0", "130"),
        ("VERY LOW DENSITY LIP CHO", "MG/DL", "29", IN, "5", "40"),
        ("TRIGLYCERIDES", "MG/DL", "146", IN, "30", "150"),
        ("MEAN CORPUSCULAR HGB CON", "G/DL", "33.10", IN, "32.00", "36.00"),
        ("ALKALINE PHOSPHATASE TOT", "U/L", "131", RIGHT, "40", "129"),
        ("ALT (SGPT)", "U/L", "22", IN, "0", "41"),
        ("VITAMIN B12", "PG/ML", "198", LEFT, "232", "1245"),
        ("HEMOGLOBIN A1C", "%", "5.9", RIGHT, "4.0", "5.6"),
    ]],
    # Results and ranges in words, rows with no unit, no range, or neither.
    "urine": [[
        "URINALYSIS",
        ("COLOR", "", "AMBER", "", "", ""),
        ("APPEARANCE", "", "SLIGHTLY CLOUDY", "", "CLEAR", ""),
        ("SPECIFIC GRAVITY", "", "1.021", IN, "1.005", "1.030"),
        ("PH", "", "7.5", IN, "5.0", "8.0"),
        ("PROTEIN", "MG/DL", "TRACE", RIGHT, "NEGATIVE", ""),
        ("GLUCOSE", "MG/DL", "NEGATIVE", IN, "NEGATIVE", ""),
        ("KETONES", "MG/DL", "NEGATIVE", IN, "NEGATIVE", ""),
        ("OCCULT BLOOD", "", "1+", RIGHT, "NEGATIVE", ""),
        ("NITRITE", "", "POSITIVE", RIGHT, "NEGATIVE", ""),
        "MICROSCOPIC",
        ("WBC", "/HPF", "0-5", IN, "0", "5"),
        ("RBC", "/HPF", "3-5", RIGHT, "0", "2"),
        ("BACTERIA", "/HPF", "MODERATE", "", "NONE", ""),
        ("MICROALBUMIN", "MG/L", "12.4", "", "", ""),
    ]],
    # "<0.5", "5,8" and Spanish names, some with accents.
    "spanish": [[
        "QUÍMICA SANGUÍNEA",
        ("GLUCOSA", "MG/DL", "97", IN, "70", "99"),
        ("ÁCIDO ÚRICO", "MG/DL", "5,8", IN, "3,4", "7,0"),
        ("CREATININA", "MG/DL", "0,94", IN, "0,70", "1,30"),
        ("BILIRRUBINA TOTAL", "MG/DL", "<0.5", IN, "0.0", "1.2"),
        ("PROTEÍNA C REACTIVA", "MG/L", "<0.5", IN, "<5.0", ""),
        "HEMATOLOGÍA",
        ("GLÓBULOS BLANCOS", "X10-3/C.MM", "11,30", RIGHT, "4,80", "10,80"),
        ("HEMOGLOBINA", "G/DL", "13,6", IN, "12,0", "18,0"),
        ("PLAQUETAS", "x10^3", "138", LEFT, "140", "400"),
        ("ANTÍGENO PROSTÁTICO", "NG/ML", ">100.0", RIGHT, "0.0", "4.0"),
    ]],
    # Dots inside names, and names that begin like the column title "Test".
    "dots": [[
        ("TESTOSTERONE", "NG/DL", "412", IN, "264", "916"),
        ("TESTOSTERONE, FREE", "PG/ML", "7.4", LEFT, "8.7", "25.1"),
        ("VIT. D 25-OH", "NG/ML", "24.6", LEFT, "30.0", "100.0"),
        ("VIT. B12", "PG/ML", "512", IN, "232", "1245"),
        ("T. BILIRUBIN", "MG/DL", "0.7", IN, "0.0", "1.2"),
        ("D. BILIRUBIN", "MG/DL", "0.2", IN, "0.0", "0.4"),
        ("ALK. PHOS.", "U/L", "131", RIGHT, "40", "129"),
        ("T. PROTEIN", "G/DL", "7.1", IN, "6.0", "8.5"),
        ("SED. RATE", "MM/HR", "18", IN, "0", "20"),
        ("H. PYLORI AB", "", "NEGATIVE", IN, "NEGATIVE", ""),
    ]],
}


def line(n, u, v, g, lo, hi):
    left = (n + "." * (NAME_WIDTH - len(n)) + u).ljust(37, ".")
    if len(v) > 9:  # a long word result eats into the dots
        left = left[:46 - len(v)]
    return f"{left}{v:>{46 - len(left)}}  {g:<6}{lo:>9}{hi:>9}".rstrip()


HEAD = [
    "INVENTED LAB REPORT                     Patient Number  Birthdate   Sex  Page",
    "Laboratorio Clinico Plaza Caparra, Inc",
    "0000 INVENTED STREET        Col. Tec. Med. P.R.        1234567-89     1/02/1903   M      1",
    "Exp: 01/31/2031",
    "Request                 Reference          Ordered On          Room",
    "DOE, INVENTED A.                      MAR 5,2031  8:15AM   X",
    "Reported On",
    "SOMEWHERE, PR 00000   *00000000* MAR 7,2031 10:20AM   X",
    "Test                    Units            Results  Graphic   Normal Range",
]
FOOT = ["TEST PERFORMED BY: X:0000-X 03/06/2031 9:00AM", "TEST CHECKED BY: X:0000-X 03/06/2031 9:30AM"]


def caparra_page(body, change=None):
    """A page drawer for conftest's make_pdf: these lines inside the lab's
    frame. `change` maps a frame line's text to another, or to None."""
    def draw(pdf):
        pdf.setFont("Courier", 8)
        y = 760
        for text in HEAD + list(body) + FOOT:
            for old, new in (change or {}).items():
                if old in text:
                    text = None if new is None else text.replace(old, new)
                    break
            if text is not None:
                pdf.drawString(40, y, text)
            y -= 12
    return draw
