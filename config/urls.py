from django.urls import include, path
from django.views.generic import TemplateView

from catalogue import views as catalogue
from science import views as lab
from staff import operations, views

urlpatterns = [
    path("robots.txt", operations.robots, name="robots"),
    path("health/ready/", operations.ready, name="ready"),
    path("privacy/", TemplateView.as_view(template_name="legal.html"), name="legal"),
    path("account/", views.account, name="account"),
    path("account/requests/", views.requests, name="account_requests"),
    path("help/", TemplateView.as_view(template_name="help.html"), name="help"),
    path("intake/", include("intake.urls")),
    path("", views.login, name="login"),
    path("sign-out/", views.logout, name="logout"),
    path("assignments/", views.switch, name="switch"),
    path("home/", views.home, name="home"),
]
handler500 = "staff.views.server_error"


urlpatterns += [
    path("catalogue/", catalogue.imports, name="imports"),
    path("catalogue/<int:pk>/", catalogue.batch, name="batch"),
    path("catalogue/<int:pk>/publish/", catalogue.publish, name="publish"),
]


urlpatterns += [
    path("quality/", lab.resources, name="resources"),
    path("quality/check/<int:pk>/", lab.qc, name="qc"),
    path("quality/block/<int:pk>/", lab.block, name="block"),
    path("worksheets/", lab.runs, name="runs"),
    path("worksheets/<int:pk>/", lab.worksheet, name="worksheet"),
    path("reports/", lab.reports, name="reports"),
    path("reports/<uuid:pk>/", lab.download, name="download"),
    path("summary/", lab.summary, name="summary"),
]
urlpatterns += [
    path("allocate/<int:pk>/", lab.allocate, name="allocate"),
    path("withdraw/<uuid:pk>/", lab.withdrawals, name="withdraw"),
]
urlpatterns += [
    path("quality/resource/", lab.resource_new, name="resource_new"),
    path("quality/action/", lab.capa, name="capa"),
    path("quality/action/<int:pk>/", lab.close, name="close"),
]
urlpatterns += [path("summary/drafts/", lab.statistics, name="statistics")]
