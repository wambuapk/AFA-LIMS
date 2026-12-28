from django.urls import path

from config import urls
from staff import views as accounts

from . import (
    access_control,
    audit,
    disposal,
    drafts,
    implementation,
    insights,
    registers,
    views,
    work,
)

urlpatterns = [
    path("", views.welcome, name="welcome"),
    path("sign-in/", accounts.login, name="login"),
    path("audit-trail/", audit.trail, name="audit_trail"),
    path("audit-trail/results/<uuid:pk>/", audit.versions, name="result_history"),
    path("audit-trail/verify/<int:pk>/", audit.verify, name="verify_result"),
    path("quality-reviews/", implementation.register, name="iso_register"),
    path("iso-17025/", implementation.legacy_register, name="legacy_reviews"),
    path("insights/", insights.insights, name="insights"),
    path("scheduled/", insights.archive, name="archive"),
    path("ict/reset/<int:pk>/", access_control.recovery, name="recovery"),
    path("ict/", insights.controls, name="controls"),
    path("forms/<slug:key>/", drafts.editor, name="draft_editor"),
    path("forms/<slug:key>/download/", drafts.download, name="form_download"),
    path("registers/disposal/", disposal.register, name="disposal"),
    path("registers/samples/", registers.samples, name="samples"),
    path("registers/references/", registers.references, name="references"),
    path("registers/", registers.guide, name="register_guide"),
    *[
        path(f"registers/{key}/", registers.register, {"key": key}, name=key)
        for key in registers.REGISTERS
    ],
    *[
        path(
            f"registers/{key}/new/", registers.entry, {"key": key}, name=f"{key}_entry"
        )
        for key in registers.FORMS
    ],
    path("home/", views.home, name="home"),
    path("work/", work.queue, name="lab_work"),
    path("worksheets/<int:pk>/evidence/", work.raw_evidence, name="raw_evidence"),
    path("workflow/", views.workflow, name="workflow"),
    path("reception/scan/", views.scan_label, name="scan_label"),
    path("reports/", views.reports, name="reports"),
    path("quality/", views.resources, name="resources"),
    *[
        p
        for p in urls.urlpatterns
        if getattr(p, "name", None) not in ("login", "home", "reports", "resources")
    ],
]
handler500 = urls.handler500
