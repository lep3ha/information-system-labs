from flask import Blueprint, abort, current_app, render_template, request

from app.access import group_required
from app.reports_bp.model_route import model_route


blueprint_reports = Blueprint("reports_bp", __name__, template_folder="templates")
FORM_MESSAGES = {
    "created": "Отчёт создан.",
    "exists": "Отчёт за этот месяц уже создан.",
    "no_data": "За этот месяц нет поставок.",
    "missing": "Отчёт за этот месяц ещё не создан.",
}


@blueprint_reports.route("/")
@group_required
def report_menu():
    return render_template("report_menu.html", reports=current_app.config["reports"])


@blueprint_reports.route("/<report_name>", methods=["GET", "POST"])
@group_required
def report_handler(report_name):
    report = current_app.config["reports"].get(report_name)
    if report is None:
        abort(404)

    values = request.form.to_dict()
    form = {"report": report, "report_name": report_name, "values": values}
    if request.method == "GET":
        return render_template("report_form.html", **form)

    action = values.get("action")
    if action not in ("create", "view"):
        return render_template("report_form.html", **form, error="Выберите действие."), 400

    result = model_route(report_name, report, action, values)
    if result.status in ("filter", "view"):
        period = f"{result.period.month:02d}.{result.period.year:04d}"
        if result.status == "filter":
            return render_template(
                "report_filter.html", **form, period=period, options=result.options, error=result.error,
            ), result.status_code
        return render_template(
            "report_result.html", **form, period=period, rows=result.rows, selection=result.selection,
        )
    return render_template(
        "report_form.html", **form, message=FORM_MESSAGES.get(result.status, ""), error=result.error,
    ), result.status_code
