import csv

from django.http import HttpResponse
from django.utils import timezone
from openpyxl import Workbook


def safe(value):
    text = str(value)
    return (
        "'" + text
        if text.lstrip().startswith(("=", "+", "-", "@"))
        or text.startswith(("\t", "\n", "\r"))
        else text
    )


def spreadsheet(kind, site, filters, headers, rows):
    rows = list(rows)
    data = [
        ["Laboratory", site.name],
        ["Generated EAT", timezone.localtime().isoformat()],
        ["Filters", filters],
        ["Rows", len(rows)],
        headers,
        *rows,
    ]
    excel = kind == "xlsx"
    response = HttpResponse(
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        if excel
        else "text/csv"
    )
    response["Content-Disposition"] = f'attachment; filename="register.{kind}"'
    if excel:
        book = Workbook()
        write = book.active.append
    else:
        write = csv.writer(response).writerow
    for row in data:
        write([safe(v) for v in row])
    if excel:
        book.save(response)
    return response
