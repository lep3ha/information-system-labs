import unittest
from unittest.mock import patch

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

        for group, status in ((None, 302), ("storekeeper", 403), ("unknown", 403)):
            with self.subTest(group=group):
                self.login(group)
                self.assertEqual(self.client.get("/reports/").status_code, status)
                self.assertEqual(self.client.get("/reports/supplier").status_code, status)
                self.assertEqual(self.post(action="create").status_code, status)
                self.assertEqual(self.post("supplier", action="view", filter_value="1").status_code, status)
        self.login("storekeeper")
        self.assertNotIn("Работа с отчётами", self.client.get("/").get_data(as_text=True))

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
    def test_supplier_filter_uses_saved_options(self, select):
        options = [{"value": 7, "label": "Поставщик <7>"}]
        select.return_value = options
        response = self.post("supplier", action="view")
        self.assertIn("Поставщик &lt;7&gt;", response.get_data(as_text=True))
        self.assertEqual(select.call_count, 1)
        self.assertEqual(self.post("supplier", action="view", filter_value="8").status_code, 400)
        self.assertEqual(select.call_count, 2)

        select.side_effect = [
            options,
            [{"workpiece_id": 1, "workpiece_name": "Заготовка", "price": "900.00",
              "quantity": 10, "total": "9000.00"}],
        ]
        response = self.post("supplier", action="view", filter_value="7")
        html = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 200)
        for value in ("Поставщик &lt;7&gt;", "03.2026", "Заготовка", "9000.00"):
            self.assertIn(value, html)
        self.assertEqual(select.call_args.args[1], {"year": 2026, "month": 3, "filter_value": 7})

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
