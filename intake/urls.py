from django.urls import path

from staff import notifications

from . import clients
from . import views as v

urlpatterns = [
    path("client/", clients.portal, name="portal"),
    path("client/reply/<int:pk>/", clients.reply, name="reply"),
    path("audit/", v.audit, name="audit"),
    path("audit/<uuid:pk>/", v.reconstruction, name="reconstruction"),
    path("case/<uuid:pk>/edit/", v.revise, name="revise"),
    path("notifications/", notifications.inbox, name="notifications"),
    path("notifications/count/", notifications.count, name="notification_count"),
    path("register/", v.register, name="register"),
    path("received/", v.register, {"tab": "received"}, name="received"),
    path("discrepancies/", v.register, {"tab": "issues"}, name="issues"),
    path("new/", v.new, name="new"),
    path("sampling/<uuid:pk>/complete/", v.new, name="finish_sampling"),
    path("case/<uuid:pk>/", v.detail, name="detail"),
    path("case/<uuid:pk>/add/", v.add, name="add"),
    path("case/<uuid:pk>/submit/", v.submit, name="submit"),
    path("receive/<int:pk>/", v.receive, name="receive"),
    path("decision/<int:pk>/", v.decide, name="decide"),
    path("scan/<int:pk>/", v.scan, name="scan"),
    path("label/<int:pk>/", v.label, name="label"),
]
