"""Build editable Excel working copies. Never embed operational lookups or formulas from user input."""

from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

from django import forms
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from .form_library import TITLES, WorkingCopy
from .standards import review_topics

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def text_cell(
    ws, row, col, value, background="F2F7F5", color="183B32", bold=False, size=11
):
    cell = ws.cell(row, col)
    if value is not None:
        cell.value = str(value)
        cell.data_type = "s"
    cell.number_format = "@"
    cell.fill = PatternFill("solid", fgColor=background)
    cell.font = Font(name="Calibri", size=size, bold=bold, color=color)
    cell.alignment = Alignment(wrap_text=True, vertical="center", indent=1)
    return cell


def workbook(key, site, values=None):
    form = WorkingCopy(key)
    topics = ", ".join(title for _, title in review_topics(key))
    fields = list(form.fields.items())
    wb = Workbook()
    sheet = wb.active
    sheet.title = "Form"
    ledger = wb.create_sheet("Register")
    options = wb.create_sheet("Choices")
    options.sheet_state = "hidden"
    for ws in (sheet, ledger):
        ws.sheet_view.showGridLines = False
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0
        ws.page_setup.paperSize = ws.PAPERSIZE_A4
        ws.print_title_rows = "1:4"
        ws.oddFooter.center.text = "Working copy  •  &P / &N"
        ws.freeze_panes = "B5"
        width = 2 if ws == sheet else len(fields)
        for row, caption in enumerate(
            (
                f"{site}   /   {TITLES[key]}",
                f"INTERNAL · Unsigned working copy · {topics} · "
                + timezone.localtime().strftime("%d %b %Y, %H:%M EAT"),
                (
                    "Fill the blue cells below. Use Register for multiple entries."
                    if ws == sheet
                    else "Enter one record per row. Use approved references only."
                )
                + "   Keep private. No automatic upload.",
            ),
            1,
        ):
            ws.merge_cells(start_row=row, end_row=row, start_column=1, end_column=width)
            text_cell(
                ws,
                row,
                1,
                caption,
                "105D47" if row == 1 else "E3F2EA",
                "FFFFFF" if row == 1 else "174936",
                row == 1,
                14 if row == 1 else 10,
            )
            ws.row_dimensions[row].height = {1: 38, 2: 52, 3: 29}[row]
        ws.row_dimensions[4].height = 40
    sheet.column_dimensions["A"].width = 43
    sheet.column_dimensions["B"].width = 60
    ledger.page_setup.orientation = "landscape"
    ledger.auto_filter.ref = f"A4:{get_column_letter(len(fields))}54"
    for col, title in enumerate(("Field", "Entry"), 1):
        text_cell(sheet, 4, col, title, "245347", "FFFFFF", True)
    for idx, (name, field) in enumerate(fields, 1):
        letter = get_column_letter(idx)
        row = idx + 4
        label = field.label
        ledger.column_dimensions[letter].width = min(42, max(24, len(label) + 4))
        text_cell(ledger, 4, idx, label, "245347", "FFFFFF", True)
        text_cell(sheet, row, 1, label, bold=True)
        sheet.row_dimensions[row].height = 42 if len(label) > 32 else 32
        value = (values or {}).get(name)
        rule = None
        fmt = "@"
        if isinstance(field, forms.ChoiceField):
            choices = {str(k): str(v) for k, v in field.choices if k != ""}
            for n, option in enumerate(choices.values(), 1):
                text_cell(options, n, idx, option)
            rule = {
                "type": "list",
                "formula1": f"'Choices'!${letter}$1:${letter}${len(choices)}",
            }
            value = choices.get(value, value)
        elif isinstance(field, forms.DateField):
            timed = isinstance(field, forms.DateTimeField)
            fmt = "yyyy-mm-dd hh:mm" if timed else "yyyy-mm-dd"
            if name in form.historical:
                rule = {
                    "type": "date",
                    "operator": "lessThanOrEqual",
                    "formula1": "NOW()" if timed else "TODAY()",
                }
            if value:
                value = field.to_python(value)
                if timed:
                    value = timezone.localtime(value).replace(tzinfo=None)
        elif isinstance(field, forms.DecimalField):
            fmt = "0.0###"
        if rule:
            for ws, cells in ((sheet, f"B{row}"), (ledger, f"{letter}5:{letter}504")):
                validation = DataValidation(
                    **rule, allow_blank=True, showErrorMessage=True
                )
                validation.error = (
                    "Choose a listed option."
                    if rule["type"] == "list"
                    else "Use a completed date."
                )
                ws.add_data_validation(validation)
                validation.add(cells)
        for ws, r, c, entry in [(sheet, row, 2, value)] + [
            (ledger, n, idx, None) for n in range(5, 55)
        ]:
            cell = text_cell(
                ws, r, c, None, "EAF4FF" if ws == sheet or r % 2 else "F7FAFE"
            )
            cell.number_format = fmt
            if ws == ledger:
                ws.row_dimensions[r].height = 30
            if entry is not None:
                if isinstance(entry, str):
                    cell.value = entry
                    cell.data_type = "s"
                else:
                    cell.value = entry
    out = BytesIO()
    wb.save(out)
    return out.getvalue()


def bundle(site):
    output = BytesIO()
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        for key in TITLES:
            archive.writestr(f"{key}.xlsx", workbook(key, site))
    return output.getvalue()
