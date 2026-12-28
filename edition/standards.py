"""Local implementation prompts. References follow AFA draft QMS manual section 33."""

SECTIONS = {
    "4": "Impartiality and confidentiality",
    "5": "Organisation",
    "6": "Resources",
    "7": "Laboratory processes",
    "8": "Management system",
}
# Clause, local subject, AFA manual section, evidence to check.
CONTROLS = {
    "4.1": (
        "Impartiality",
        "4",
        "Identify conflicts, record safeguards and check that reviewers can act independently.",
    ),
    "4.2": (
        "Confidentiality",
        "4",
        "Check disclosure authority, confidentiality agreements and records of access.",
    ),
    "5": (
        "Structure and scope",
        "3",
        "Confirm legal responsibility, site scope, deputies and authorised reporting lines.",
    ),
    "6.1": (
        "Resource planning",
        "5–8",
        "Review staffing, facilities, systems and resources against the approved workload.",
    ),
    "6.2": (
        "Personnel competence",
        "5–8",
        "Check training, observed competence, task authorisations and reassessment dates.",
    ),
    "6.3": (
        "Facilities and environment",
        "5–8",
        "Link environmental records, limits, excursions and their impact on work.",
    ),
    "6.4": (
        "Equipment",
        "5–8",
        "Verify equipment identity, fitness, calibration status, maintenance and return to service.",
    ),
    "6.5": (
        "Metrological traceability",
        "5–8",
        "Check the calibration chain, uncertainties, provider scope and reference material certificates.",
    ),
    "6.6": (
        "External providers",
        "5–8",
        "Record selection criteria, acceptance checks, referral authority and supplier reassessment.",
    ),
    "7.1": (
        "Agreement review",
        "9",
        "Review the intended work, capability, agreed method, referrals and decision rules before sampling.",
    ),
    "7.2": (
        "Method suitability",
        "11",
        "Check the method edition and scope, verification or validation, and authorised deviations.",
    ),
    "7.3": (
        "Sampling",
        "10",
        "Identify the plan, collector, place, time, conditions, equipment and deviations.",
    ),
    "7.4": (
        "Sample handling",
        "10",
        "Trace ID, condition, exceptions, custody, storage, retention and disposal.",
    ),
    "7.5": (
        "Technical records",
        "14",
        "Reconstruct observations, calculations, people, times, corrections and preserved originals.",
    ),
    "7.6": (
        "Measurement uncertainty",
        "12",
        "Link the approved evaluation and relevant contributions, including sampling when applicable.",
    ),
    "7.7": (
        "Validity of results",
        "13",
        "Review controls, trends, proficiency tests or comparisons and follow-up of exceptions.",
    ),
    "7.8": (
        "Reporting and amendments",
        "15",
        "Check signatory authority, limitations, uncertainty, any conformity rule, referrals and amended versions.",
    ),
    "7.9": (
        "Complaints",
        "16",
        "Track receipt, investigation, independent review of the outcome and communication through closure.",
    ),
    "7.10": (
        "Nonconforming work",
        "17",
        "Record containment, impact on prior work, notification, recall and authority to resume.",
    ),
    "7.11": (
        "Data and systems",
        "23",
        "Review LIMS validation, changes, access logs, calculations, transfers, failures and restore tests.",
    ),
    "8.1": (
        "Management system approach",
        "33.1",
        "Document the chosen management system option and its applicability to the laboratory.",
    ),
    "8.2": (
        "Policies and objectives",
        "20",
        "Identify approved quality objectives, management commitment and staff access.",
    ),
    "8.3": (
        "Document control",
        "20",
        "Confirm approval, version, review cycle, distribution and removal of superseded copies.",
    ),
    "8.4": (
        "Record control",
        "20",
        "Check retrieval, protection, backup, retention and authorised destruction of records.",
    ),
    "8.5": (
        "Risks and opportunities",
        "18–19",
        "Identify risks, proportionate actions, responsible people and effectiveness checks.",
    ),
    "8.6": (
        "Improvement",
        "18–19",
        "Evaluate feedback and document the outcomes of improvement actions.",
    ),
    "8.7": (
        "Corrective action",
        "18–19",
        "Trace the cause, extent, response and independent evidence of effectiveness.",
    ),
    "8.8": (
        "Internal audit",
        "21",
        "Review programme, scope, auditor independence, findings, follow-up and closure.",
    ),
    "8.9": (
        "Management review",
        "22",
        "Link inputs, decisions, resource needs, action owners, deadlines and follow-up.",
    ),
}
FORM_MAP = {
    "equipment": "6.4 6.5",
    "calibration": "6.4 6.5 6.6",
    "samples": "7.1 7.4 7.5",
    "F-02": "7.4 7.10",
    "F-03": "7.3 7.4",
    "F-04": "7.2 7.5",
    "F-05": "7.2 7.5 7.7",
    "F-06": "7.5 7.6 7.7",
    "F-07": "6.4 7.7",
    "F-08": "6.5 6.6 7.5",
    "SOP-029": "6.3 7.10",
    "F-11": "6.4 7.7",
    "SOP-004": "6.3",
    "F-13": "7.7",
    "F-14": "7.10 8.7",
    "F-15": "6.3 8.5",
    "SOP-001": "6.2",
    "F-17": "7.7",
    "F-18": "7.4 8.4",
    "F-19": "7.5 7.6 7.8",
    "documents": "8.2 8.3",
    "stock": "6.4 6.5 6.6",
    "movements": "6.4 7.5",
    "references": "8.3 8.4",
    "work-sampling": "7.1 7.3",
    "work-receipt": "7.4",
    "work-decision": "7.4 7.10",
    "work-assign": "6.2 6.4 6.5 7.2",
    "work-qc": "7.7 7.10",
    "work-analysis": "6.3 7.5 7.6",
    "work-review": "4.1 7.7 7.8",
    "work-publish": "7.8",
    "work-disposal": "7.4 8.4",
}


def review_topics(key):
    """Display local topic names while preserving the controlled mapping."""
    return [(code, CONTROLS[code][0]) for code in FORM_MAP.get(key, "").split()]
