"""Run one local LIMS installation. Never use an ambient database connection."""

import csv
import hashlib
import os
import secrets
import shlex
import subprocess
import sys
import sysconfig
import threading
import time
import webbrowser
from importlib.resources import files
from pathlib import Path
from urllib.request import ProxyHandler, build_opener

import psycopg

ROOT = Path(__file__).resolve().parents[2]
LOCAL = ROOT / ".local"
DATA = LOCAL / "data"
BIN = Path(sysconfig.get_path("purelib")) / "pgserver/pginstall/bin"
WINDOWS = os.name == "nt"
URL = "http://127.0.0.1:9020/"


def pg(name, *args, check=False, **options):
    program = BIN / (name + ".exe" if WINDOWS else name)
    return subprocess.run([program, "-D", DATA, *args], check=check, **options)


def grant_windows_database_access():
    # PostgreSQL drops administrator permissions before reading its password
    # file. Grant the signed-in user's SID access even on elevated runners.
    system = Path(os.environ["SystemRoot"]) / "System32"
    identity = subprocess.check_output(
        [system / "whoami.exe", "/user", "/fo", "csv", "/nh"]
    )
    _, sid = next(csv.reader(identity.decode("ascii", errors="replace").splitlines()))
    subprocess.run(
        [system / "icacls.exe", LOCAL, "/grant", f"*{sid}:(OI)(CI)M"],
        check=True,
        stdout=subprocess.DEVNULL,
    )


def install_windows_timezones():
    # The pgserver 0.1.4 Windows wheel omits the IANA zone files. Use the
    # same pinned tzdata as Python for Django sessions and Nairobi reports.
    destination = BIN.parent / "share/postgresql/timezone"
    zones = files("tzdata") / "zoneinfo"
    for name in ("UTC", "Africa/Nairobi"):
        path = destination / name
        data = (zones / name).read_bytes()
        if not path.exists() or path.read_bytes() != data:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)


def secret(path):
    if not path.exists():
        if (DATA / "PG_VERSION").exists():
            sys.exit(
                "Missing local key. Restore this installation's original keys before restarting."
            )
        with path.open("x") as f:
            f.write(secrets.token_urlsafe(64))
    value = path.read_text().strip()
    if not value:
        sys.exit("Empty local key. Contact ICT before restarting.")
    return value


def database(action):
    # Preserve existing Mac clusters and keep Unix socket names short even in deep folders.
    initialized = (DATA / "PG_VERSION").is_file()
    if action == "setup" and not initialized:
        sys.exit("Start this installation before using setup.")
    if action == "stop":
        if (
            initialized
            and pg("pg_ctl", "status", stdout=subprocess.DEVNULL).returncode == 0
        ):
            pg("pg_ctl", "-m", "fast", "-w", "stop", check=True)
        return
    if WINDOWS and not initialized:
        grant_windows_database_access()
    secret(LOCAL / "key")
    connection = {}
    if WINDOWS:
        install_windows_timezones()
        # No peer sockets on Windows. Use SCRAM, a private random key and loopback only.
        key = LOCAL / "postgres.key"
        connection.update(
            host="127.0.0.1", port=55432, user="lims_local", password=secret(key)
        )
        auth = ["--auth=scram-sha-256", "-U", "lims_local", f"--pwfile={key}"]
        options = "-h 127.0.0.1 -p 55432"
    else:
        socket = Path.home() / (".afa-" + hashlib.sha256(os.getcwdb()).hexdigest()[:16])
        if len(os.fsencode(socket / ".s.PGSQL.5432")) >= 104 or not os.access(
            socket.parent, os.W_OK
        ):
            socket = Path("/tmp") / f"{socket.name}-{os.getuid()}"
        if initialized and (DATA / "postmaster.pid").exists():
            lines = (DATA / "postmaster.pid").read_text().splitlines()
            if len(lines) > 4 and lines[4] == str(LOCAL):
                socket = LOCAL
        socket.mkdir(mode=0o700, exist_ok=True)
        if (
            socket.is_symlink()
            or socket.stat().st_uid != os.getuid()
            or socket.stat().st_mode & 0o077
        ):
            sys.exit("Expected a private socket directory owned by the current user.")
        connection.update(host=str(socket), port=5432)
        auth = ["--auth-local=peer", "--auth-host=reject"]
        options = f"-k {shlex.quote(str(socket))} -h '' -p 5432"

    if not initialized:
        pg(
            "initdb",
            *auth,
            "--encoding=UTF8",
            "--locale=C",
            "--no-instructions",
            check=True,
        )
    if pg("pg_ctl", "status", stdout=subprocess.DEVNULL).returncode != 0:
        if action == "setup":
            sys.exit("Leave LIMS running while you set up the first account.")
        pg(
            "pg_ctl",
            "-l",
            LOCAL / "server.log",
            "-o",
            options,
            "-w",
            "start",
            check=True,
        )

    with psycopg.connect(
        dbname="postgres", autocommit=True, connect_timeout=5, **connection
    ) as db:
        directory, address = db.execute(
            "SELECT current_setting('data_directory'), host(inet_server_addr())"
        ).fetchone()
        if Path(directory).resolve() != DATA or address != (
            "127.0.0.1" if WINDOWS else None
        ):
            sys.exit("Unexpected database server. No changes made.")
        if not db.execute("SELECT 1 FROM pg_database WHERE datname='lims'").fetchone():
            if action == "setup":
                sys.exit("Start LIMS to initialise the local database first.")
            db.execute("CREATE DATABASE lims")
    return connection


def open_when_ready():
    client = build_opener(ProxyHandler({}))
    for _ in range(60):
        try:
            with client.open(URL, timeout=1) as response:
                if b'data-mode="tour"' in response.read():
                    webbrowser.open(URL)
                    return
        except OSError:
            pass
        time.sleep(0.5)


def main(action):
    os.chdir(ROOT)
    os.umask(0o077)
    for name in list(os.environ):
        if name.startswith(("PG", "DJANGO_")) or name == "HTTPS_ONLY":
            del os.environ[name]
    LOCAL.mkdir(mode=0o700, exist_ok=True)
    if (
        LOCAL.is_symlink()
        or DATA.is_symlink()
        or LOCAL.is_junction()
        or DATA.is_junction()
    ):
        sys.exit("Use a private local installation without linked data directories.")
    conn = database(action)
    if action == "stop":
        return
    os.environ.update(
        DJANGO_SETTINGS_MODULE="edition.settings",
        PGDATABASE="lims",
        PGHOST=conn["host"],
        PGPORT=str(conn["port"]),
        PGUSER=conn.get("user", ""),
    )
    sys.path.insert(0, str(ROOT))
    import django
    from django.conf import settings
    from django.core.management import call_command

    settings.DATABASES["default"]["PASSWORD"] = conn.get("password", "")
    django.setup()
    if action != "setup":
        call_command("migrate", interactive=False)
        call_command("check")
    if action in ("setup", "check"):
        from edition.scripts.enrol import enrol

        enrol(check_only=action == "check")
        if action == "check":
            from django.db import connection
            from django.test import Client

            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT EXTRACT(HOUR FROM TIMESTAMPTZ '2026-01-01 03:00:00+00' "
                    "AT TIME ZONE 'Africa/Nairobi')"
                )
                if cursor.fetchone()[0] != 6:
                    sys.exit("Local database failed the Nairobi time zone check.")
            client = Client(HTTP_HOST="127.0.0.1")
            for path, marker in (
                ("/", b"Laboratory overview"),
                ("/sign-in/", b"Authenticator code"),
                ("/health/ready/", b"ready"),
            ):
                response = client.get(path)
                if response.status_code != 200 or marker not in response.content:
                    sys.exit(f"Local page check failed for {path}.")
            print("Overview, sign-in and readiness checks passed.")
        return
    print(
        f"Open {URL} and leave this window open. Press Ctrl+C to stop the web server.",
        flush=True,
    )
    from staff.management.commands.report_worker import watch

    threading.Thread(target=watch, daemon=True).start()
    if "--no-browser" not in sys.argv:
        threading.Thread(target=open_when_ready, daemon=True).start()
    call_command(
        "runserver", "127.0.0.1:9020", insecure_serving=True, use_reloader=False
    )


if __name__ == "__main__":
    try:
        main(sys.argv[1])
    except (OSError, subprocess.CalledProcessError, psycopg.Error) as error:
        sys.exit(
            f"Local database failed ({type(error).__name__}). Check .local/server.log and the project folder permissions."
        )
