"""Generate due internal reports on demand or continuously."""

import logging
import time

from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError, close_old_connections

from staff.reporting import Site, generate

log = logging.getLogger("lims.ops")


def run_once():
    count = 0
    failure = None
    for pk in Site.objects.filter(active=True).values_list("pk", flat=True):
        try:
            count += generate(pk)
        except (DatabaseError, ValueError, OSError) as exc:
            # A failed site transaction must not delay other labs until the next poll.
            failure = exc
    if failure is not None:
        raise failure
    return count


def watch():
    while True:
        close_old_connections()
        try:
            count = run_once()
            if count:
                log.info("Internal reports generated %d", count)
        except (DatabaseError, ValueError, OSError) as exc:
            log.error("Report generation failed %s", type(exc).__name__)
        finally:
            close_old_connections()
        time.sleep(max(1, 60 - time.time() % 60))


class Command(BaseCommand):
    help = "Generate missing 06:00 Nairobi reports for approved active sites."

    def add_arguments(self, parser):
        parser.add_argument("--watch", action="store_true")

    def handle(self, *args, **options):
        if options["watch"]:
            watch()
        else:
            try:
                count = run_once()
            except (DatabaseError, ValueError, OSError) as exc:
                raise CommandError("Report generation failed.") from exc
            self.stdout.write(f"{count} internal reports generated.")
