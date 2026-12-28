"""Only loaded by the test runner through override_settings."""

from django.urls import path


def fail(request):
    raise RuntimeError()


urlpatterns = [path("failure/", fail, name="failure")]
handler500 = "staff.views.server_error"
