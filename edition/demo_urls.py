from django.shortcuts import redirect
from django.urls import include, path

from staff import operations

from . import demo, practice, urls

# Nested names preserve all reverse() calls while keeping staff URLs off the preview.
urlpatterns = [
    path("robots.txt", operations.robots, name="robots"),
    path("demo/work/", practice.work, name="lab_work"),
    path("demo/", demo.login, name="login"),
    path("demo/tour/", lambda request: redirect("/"), name="welcome"),
    path(
        "demo/",
        include(
            [
                p
                for p in urls.urlpatterns
                if getattr(p, "name", None)
                not in ("login", "welcome", "robots", "lab_work")
            ]
        ),
    ),
]
handler500 = urls.handler500
