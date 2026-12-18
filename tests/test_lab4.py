import unittest
from unittest.mock import patch

from flask import request, template_rendered
from psycopg2 import OperationalError

from app.main_menu import app


class ReportTests(unittest.TestCase):
    def setUp(self):
        previous_config = app.config.copy()
        self.addCleanup(app.config.update, previous_config)
        self.addCleanup(app.config.clear)
        app.config.update(TESTING=True, db_config={})
        self.client = app.test_client()
        self.login("admin")

    def login(self, group):
        with self.client.session_transaction() as session:
            session.clear()
            if group:
                session.update(user_id=1, user_group=group)

    def post(self, report="workpieces", **values):
        period = {"year": "2026", "month": "3"}
        return self.client.post(f"/reports/{report}", data={**period, **values})

    def test_menu_and_access_for_all_operations(self):
        self.assertIn("Работа с отчётами", self.client.get("/").get_data(as_text=True))
        menu = self.client.get("/reports/").get_data(as_text=True)
        for report in ("workpieces", "supplier", "materials"):
            self.assertIn(f"/reports/{report}", menu)
        self.assertEqual(self.client.get("/reports/unknown").status_code, 404)
        self.assertEqual(self.post("unknown", action="view").status_code, 404)

        for group, status in ((None, 302), ("storekeeper", 403), ("unknown", 403)):
            with self.subTest(group=group):
                self.login(group)
                self.assertEqual(self.client.get("/reports/").status_code, status)
                self.assertEqual(self.client.get("/reports/supplier").status_code, status)
                self.assertEqual(self.post(action="create").status_code, status)
                self.assertEqual(self.post("supplier", action="view").status_code, status)
        self.login("storekeeper")
        self.assertNotIn("Работа с отчётами", self.client.get("/").get_data(as_text=True))

    @patch("app.reports_bp.model_route.select_list")
    def test_all_reports_share_handler_and_templates(self, select):
        selected = []
        select.return_value = [{"label": "Поставщик", "value": 7}]

        def record(sender, template, context, **extra):
            selected.append((request.endpoint, template.name))

        endpoint = "reports_bp.report_handler"
        with template_rendered.connected_to(record, app):
            for report in ("workpieces", "supplier", "materials"):
                path = f"/reports/{report}"
                response = self.client.get(path)
                self.assertIn(f'action="{path}"', response.get_data(as_text=True))
                self.assertEqual(selected[-1], (endpoint, "report_form.html"))
                response = self.post(report, action="view")
                self.assertEqual(response.status_code, 200)
                self.assertEqual(selected[-1], (endpoint, "report_result.html"))

    @patch("app.reports_bp.model_route.create_report")
    def test_creation_outcomes_and_validation(self, create):
        for result, status, message in (
            ("created", 200, "Отчёт создан."),
            ("exists", 200, "Отчёт за этот месяц уже создан."),
            ("no_data", 200, "За этот месяц нет поставок."),
            ("invalid_period", 400, "Отчёт можно создать только за завершённый месяц."),
        ):
            with self.subTest(result=result):
                create.return_value = result
                response = self.post(action="create")
                self.assertEqual(response.status_code, status)
                self.assertIn(message, response.get_data(as_text=True))
        self.assertIn("CALL create_monthly_workpiece_report", create.call_args.args[0])
        self.assertEqual(create.call_args.args[1], {"year": 2026, "month": 3})

        create.reset_mock()
        for values in ({"month": "13"}, {"year": "10000"}, {"year": ""}, {"action": "change"}):
            self.assertEqual(self.post(**{"action": "create", **values}).status_code, 400)
        create.assert_not_called()

    @patch("app.reports_bp.model_route.select_list")
    def test_supplier_report_shows_all_saved_suppliers(self, select):
        select.return_value = [
            {"supplier_id": 7, "supplier_name": "Поставщик <7>", "delivery_count": 2,
             "quantity": 10, "total": "9000.00"},
            {"supplier_id": 8, "supplier_name": "Поставщик 8", "delivery_count": 1,
             "quantity": 5, "total": "500.00"},
        ]
        form = self.client.get("/reports/supplier").get_data(as_text=True)
        for value in ('name="year"', 'name="month"', "Просмотреть"):
            self.assertIn(value, form)
        self.assertNotIn("<select", form)
        select.assert_not_called()

        response = self.post("supplier", action="view")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        for value in ("Поставщик &lt;7&gt;", "Поставщик 8", "03.2026", "Количество поставок", "Количество заготовок", "9000.00"):
            self.assertIn(value, html)
        self.assertIn("Код поставщика", html)
        select.assert_called_once()
        self.assertEqual(select.call_args.args[1], {"year": 2026, "month": 3})

    @patch("app.reports_bp.model_route.select_list")
    def test_tables_use_catalog_columns(self, select):
        examples = (
            ("workpieces", {"workpiece_id": 1, "workpiece_name": "Заготовка", "price": "12.00",
                           "quantity": 2, "total": "24.00"}, "Цена за штуку", "Заготовка"),
            ("materials", {"material": "Сталь", "quantity": 2, "weight": "3.500",
                           "total": "24.00"}, "Общий вес", "3.500"),
        )
        for report, row, column, value in examples:
            with self.subTest(report=report):
                select.return_value = [row]
                response = self.post(report, action="view")
                self.assertEqual(response.status_code, 200)
                html = response.get_data(as_text=True)
                self.assertIn(column, html)
                self.assertIn(value, html)
                self.assertIn("03.2026", html)

    @patch("app.reports_bp.model_route.select_list")
    def test_missing_report_and_database_failure(self, select):
        select.return_value = []
        for report in ("workpieces", "supplier", "materials"):
            response = self.post(report, action="view")
            self.assertEqual(response.status_code, 200)
            self.assertIn("Отчёт за этот месяц ещё не создан.", response.get_data(as_text=True))

        select.side_effect = OperationalError("private message")
        with self.assertLogs(app.logger, level="ERROR"):
            response = self.post("materials", action="view")
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("private message", response.get_data(as_text=True))
        app.config.pop("db_config")
        with self.assertLogs(app.logger, level="ERROR"):
            self.assertEqual(self.post(action="create").status_code, 503)
