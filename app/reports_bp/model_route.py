from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from flask import current_app
from psycopg2 import Error

from app.db.context_manager import DBContextManager
from app.db.select import select_list
from app.db.sql_provider import SQLProvider


provider = SQLProvider(Path(__file__).parent / "sql")


@dataclass
class ResultInfo:
    status: str
    period: date | None = None
    rows: list = field(default_factory=list)
    options: list = field(default_factory=list)
    selection: dict | None = None
    error: str = ""
    status_code: int = 200


def report_period(values):
    try:
        return date(int(values.get("year", "")), int(values.get("month", "")), 1)
    except ValueError:
        raise ValueError("Введите год от 1 до 9999 и месяц от 1 до 12.") from None


def model_route(report_name, report, action, values):
    try:
        period = report_period(values)
    except ValueError as error:
        return ResultInfo("error", error=str(error), status_code=400)

    if "db_config" not in current_app.config:
        current_app.logger.error("Не загружен файл app/data/db_config.json")
        return ResultInfo("error", error="База данных недоступна.", status_code=503)

    params = {"year": period.year, "month": period.month}
    try:
        if action == "create":
            status = create_report(provider.get(report["create_sql"]), params)
            if status == "invalid_period":
                return ResultInfo(
                    "error", error="Отчёт можно создать только за завершённый месяц.", status_code=400,
                )
            return ResultInfo(status, period)
        return view_report(report, period, params, values.get("filter_value"))
    except Error:
        current_app.logger.exception("Ошибка работы с отчётом %s", report_name)
        return ResultInfo("error", error="Не удалось выполнить операцию с отчётом.", status_code=503)


def create_report(sql, params):
    with DBContextManager(current_app.config["db_config"]) as cursor:
        cursor.execute(sql, (params["year"], params["month"]))
        return cursor.fetchone()[0]


def view_report(report, period, params, filter_value):
    report_filter = report.get("filter")
    selection = None
    if report_filter:
        options = select_list(provider.get(report_filter["options_sql"]), params)
        if not options:
            return ResultInfo("missing", period)

        selection = next((option for option in options if str(option["value"]) == filter_value), None)
        if selection is None:
            if filter_value is not None:
                return ResultInfo(
                    "filter", period, options=options, error="Выберите значение из списка.", status_code=400,
                )
            return ResultInfo("filter", period, options=options)
        params = {**params, "filter_value": selection["value"]}

    rows = select_list(provider.get(report["view_sql"]), params)
    if not rows:
        return ResultInfo("missing", period)
    return ResultInfo("view", period, rows=rows, selection=selection)
