"""Invented readings in the AIIC layout. Every name, number, date and finding
here is made up. The logo is not drawn: each letter is a meaningless zigzag with
the number of strokes and the place the template looks for."""
from md_visit_docket.templates.img_aiic import LOGO

PIN, RECORD, BORN = "000111", "R-000222-00", "FEB 1, 1903"
TOP = ["Patient: DOE, INVENTED A (F)", f"DOB: {BORN} Age: 99 YEARS", f"Rec#: {RECORD}",
       "Date: MARCH 5, 2031", "Physician: NOBODY, INVENTED"]
NOTE = "*NOTE:* To access all the acquired images, kindly scan the QR code and enter the associated PIN."
THANKS = ["Thank you very much for this kind referral. As always, please feel free to contact me with any questions",
          "+or concerns regarding Doe, Invented A or any other patient where I may be of assistance."]
SIGNED = "Electronically Signed By: Nobody At All, M.D."

# A line between asterisks begins in bold. A line that begins with + follows the
# one before it closely, in the same paragraph.
KNEE = ["INVENTED KNEE SERIES", "*CLINICAL INDICATION:* Invented reason for a test page.", "*DIAGNOSIS CODE:* X00.0",
        "*COMPARISON:* None, this page is invented.", "*TECHNIQUE:*", "Two invented views.", "*FINDINGS:*",
        "The first invented sentence is long enough to go on to the next line of the page, as a well-",
        "+known sentence does. It measures <3 mm.", "A second invented paragraph.", "*IMPRESSION:*",
        "1. Nothing here is real.", "2. This is a test page.", NOTE, *THANKS, SIGNED]
SCAN = ["INVENTED ANKLE SCAN", "*HISTORY:*", "Invented history.", "*TECHNIQUE:*", "An invented method.", "*FINDINGS:*",
        "An invented measurement of 77 units.", "*IMPRESSION:*", "1. Invented conclusion.", NOTE, "+" + SIGNED]


def draw_logo(pdf):
    for strokes, left, bottom, right, top in LOGO:
        path = pdf.beginPath()
        path.moveTo(left, bottom)
        for n in range(1, strokes):
            path.lineTo(right if n % 2 else left, top if n % 4 in (1, 2) else bottom)
        pdf.drawPath(path, stroke=0, fill=1)


def aiic_page(body, top=TOP, pin=PIN, footer="Created by mdTimeline (Electronic Health System) v0.0.0", page="Page 1 / 1",
              logo=True, below=None):
    """A page drawer for conftest's make_pdf."""
    def draw(pdf):
        if logo:
            draw_logo(pdf)
        pdf.setFont("Helvetica", 11)
        for n, text in enumerate(top):
            pdf.drawString(28, 668 - 14 * n, text)
        if pin:
            pdf.drawString(520, 668 - 14 * (len(top) - 1), f"PIN: {pin}")
        y = 589
        for text in body:
            y += 9 if text.startswith("+") else 0
            text = text.removeprefix("+")
            x = 28
            if text.startswith("*"):
                bold, _, text = text[1:].partition("*")
                pdf.setFont("Helvetica-Bold", 10)
                pdf.drawString(x, y, bold)
                x += pdf.stringWidth(bold, "Helvetica-Bold", 10)
            pdf.setFont("Helvetica", 10)
            pdf.drawString(x, y, text)
            y -= 21
        pdf.setFont("Times-Roman", 9)
        pdf.drawString(28, 68, footer)
        pdf.drawString(540, 68, page)
        pdf.setFont("Helvetica", 1)
        pdf.drawString(3, 2, "Powered by nothing")
        if below:
            pdf.setFont("Helvetica", 10)
            pdf.drawString(28, 40, below)
    return draw
