# Index the supplied blank templates without registering draft SOPs as approved.
SOURCES = (
    ("SOP-028", "Calibration of equipment", "Calibration & service", "calibration"),
    ("SOP-009", "Sample reception and registration", "Sample register", "samples"),
    ("F-02", "Sample rejection or qualification", "Reception decisions", "samples"),
    ("F-03", "Sampling and custody", "Custody history", "samples"),
    ("F-04", "Sample preparation", "Worksheet links only", "runs"),
    ("F-05", "Microbiology worksheet", "Generic worksheets", "runs"),
    ("F-06", "Chemistry worksheet", "Generic worksheets", "runs"),
    ("F-07", "Media preparation and QC", "Form pending", None),
    ("F-08", "Reagent and standard preparation", "Lot register only", "stock"),
    ("SOP-028", "Equipment master register", "Equipment", "equipment"),
    ("SOP-029", "Temperature monitoring", "Excursion references only", "calibration"),
    ("F-11", "Autoclave cycle log", "Form pending", None),
    ("SOP-004", "Cleaning and disinfection", "Form pending", None),
    ("F-13", "QC and control charts", "Run checks only", "resources"),
    ("F-14", "Nonconformity and corrective action", "Corrective actions", "resources"),
    ("F-15", "Incident and exposure report", "Restricted form pending", None),
    ("SOP-001", "Training and competency", "Competence grants only", None),
    ("F-17", "Proficiency testing", "Form pending", None),
    ("F-18", "Waste disposal", "Stock disposal entries only", "movements"),
    ("F-19", "Report review checklist", "Review records only", None),
    ("F-20", "Document master list", "Document versions", "documents"),
)


# SOP-028 has a master and a separate service log.
def source_key(code, target):
    return f"{code}-{target}" if code == "SOP-028" else code


REFERENCE_TYPES = [
    (source_key(code, target), f"FSL-{code} · {name}")
    for code, name, _, target in SOURCES
] + [("other", "Other controlled record")]
