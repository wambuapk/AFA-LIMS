"""Planning guidance from the supplied §2.14, Appendices A and B.

The source describes jobs. The suggested LIMS roles are proposals for Malaba.
Never use this presentation data to provision accounts or authorise a request.
"""

from typing import NamedTuple

from staff.models import Role


class Profile(NamedTuple):
    grade: int
    designation: str
    role: Role
    duties: str
    limit: str


QA_TRACKS = (
    (
        "A",
        "Assistant Quality Assurance Officers",
        (
            Profile(
                9,
                "Assistant Quality Assurance Officer III",
                Role.RECEPTION,
                "Receive, prepare and archive samples. Maintain equipment and calibration records.",
                "Training grade. Require a senior supervisor. No independent testing or result submission.",
            ),
            Profile(
                8,
                "Assistant Quality Assurance Officer II",
                Role.RECEPTION,
                "Receive and prepare samples, maintain equipment and carry out testing and grading.",
                "Add Analyst only for tests covered by a current competence grant.",
            ),
            Profile(
                7,
                "Assistant Quality Assurance Officer I",
                Role.ANALYST,
                "Test and grade samples, prepare results and maintain stock and equipment records.",
                "Limit stock duties to assigned standards, reagents and solutions.",
            ),
            Profile(
                6,
                "Senior Assistant Quality Assurance Officer",
                Role.ANALYST,
                "Test samples, draft reports, manage stock, implement maintenance schedules and initiate procedure reviews.",
                "Drafting reports does not authorise release.",
            ),
            Profile(
                5,
                "Principal Assistant Quality Assurance Officer",
                Role.ANALYST,
                "Test samples, manage stock, oversee archives and safety, review procedures, train staff and participate in proficiency testing.",
                "Archive supervision alone does not authorise receipt decisions or technical review.",
            ),
        ),
    ),
    (
        "B",
        "Quality Assurance Officers",
        (
            Profile(
                8,
                "Quality Assurance Officer II",
                Role.RECEPTION,
                "Receive, prepare and archive samples. Perform testing, grading and equipment checks under senior guidance.",
                "Training grade. Arrange senior oversight and verify competence before adding Analyst.",
            ),
            Profile(
                7,
                "Quality Assurance Officer I",
                Role.ANALYST,
                "Test and grade samples, prepare results and manage stock, archives and equipment records.",
                "Limit stock duties to assigned standards, reagents and solutions.",
            ),
            Profile(
                6,
                "Senior Quality Assurance Officer",
                Role.ANALYST,
                "Test samples, draft reports, manage stock, supervise equipment maintenance and initiate procedure reviews.",
                "Equipment supervision does not authorise receipt decisions or result review.",
            ),
            Profile(
                5,
                "Principal Quality Assurance Officer",
                Role.SUPERVISOR,
                "Plan work, budgets and rosters. Coordinate training, safety, stock and proficiency testing. Conduct tests and review procedures.",
                "Confirm delegation for assignments and receipt decisions. Authorise bench work separately as Analyst.",
            ),
            Profile(
                4,
                "Assistant Director, Quality Assurance",
                Role.MANAGER,
                "Oversee operations, staff training, procedures, accreditation, resources and periodic reports.",
                "Add Supervisor only with operational delegation. Management access shows aggregate figures.",
            ),
            Profile(
                3,
                "Deputy Director, Quality Assurance",
                Role.MANAGER,
                "Lead accreditation, good laboratory practice, performance oversight and approval of conformity certificate issuance.",
                "Conformity approval is a separate decision. Laboratory report signing requires its own written authority.",
            ),
        ),
    ),
)
