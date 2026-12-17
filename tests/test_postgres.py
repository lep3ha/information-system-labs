import json
import os
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path
from threading import Barrier
import unittest
from uuid import uuid4
from unittest.mock import patch

import psycopg2
from psycopg2 import sql

from app.db.context_manager import DBContextManager
from app.main_menu import app


@unittest.skipUnless(os.environ.get("LAB1_TEST_DB_CONFIG"), "Не задан LAB1_TEST_DB_CONFIG для PostgreSQL")
class PostgreSQLTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        config = json.loads(Path(os.environ["LAB1_TEST_DB_CONFIG"]).read_text(encoding="utf-8"))
        cls.connection = psycopg2.connect(**config)
        cls.addClassCleanup(cls.connection.close)
        cls.connection.autocommit = True
        cls.schema = "lab1_test_" + uuid4().hex
        with cls.connection.cursor() as cursor:
            cursor.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(cls.schema)))
        cls.addClassCleanup(cls.drop_schema)
        cls.db_config = dict(config)
        cls.db_config["options"] = config.get("options", "") + f" -c search_path={cls.schema}"
        root = Path(__file__).resolve().parents[1]
        with cls.connection.cursor() as cursor:
            cursor.execute(sql.SQL("SET search_path TO {}").format(sql.Identifier(cls.schema)))
            for filename in ("tables.sql", "input_data.sql", "auth.sql", "reports.sql"):
                cursor.execute((root / "app/db/db_data" / filename).read_text(encoding="utf-8"))

    @classmethod
    def drop_schema(cls):
        with cls.connection.cursor() as cursor:
            cursor.execute("ROLLBACK")
            cursor.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(cls.schema)))

    def setUp(self):
        self.previous_config = app.config.copy()
        app.config.update(TESTING=True, db_config=self.db_config)
        self.client = app.test_client()
        with self.client.session_transaction() as session:
            session["user_id"] = 1
            session["user_group"] = "admin"

    def tearDown(self):
        app.config.clear()
        app.config.update(self.previous_config)

    def test_workpieces_and_empty_type(self):
        response = self.client.post("/query/workpieces", data={"type_id": "1"})
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Круг стальной Ø20 мм", html)
        self.assertIn("Лист стальной 2 мм", html)
        self.assertNotIn("Поковка вала", html)
        self.assertEqual(html.count("Круг стальной Ø20 мм"), 3)
        for expected in ("Сталь 45", "2.500", "900.00", "950.00", "1000.00"):
            self.assertIn(expected, html)
        response = self.client.post("/query/workpieces", data={"type_id": "4"})
        self.assertEqual(response.status_code, 200)
        self.assertIn("Ничего не найдено", response.get_data(as_text=True))

    def test_stock_prices_and_initial_accounting(self):
        with DBContextManager(self.db_config) as cursor:
            cursor.execute(
                "SELECT price, quantity FROM stock_balance WHERE workpiece_id = %s ORDER BY price",
                (1,),
            )
            self.assertEqual(cursor.fetchall(), [
                (Decimal("900.00"), 10), (Decimal("950.00"), 8),
                (Decimal("1000.00"), 7),
            ])
            cursor.execute("""
                SELECT i.id FROM invoice AS i
                LEFT JOIN invoice_item AS item ON item.invoice_id = i.id
                GROUP BY i.id, i.total
                HAVING i.total <> COALESCE(SUM(item.price * item.quantity), 0)
            """)
            self.assertEqual(cursor.fetchall(), [])
            cursor.execute("""
                WITH expected AS (
                    SELECT item.workpiece_id, item.price,
                           SUM(item.quantity) AS quantity,
                           MAX(i.delivered_at) AS updated_at
                    FROM invoice_item AS item
                    JOIN invoice AS i ON i.id = item.invoice_id
                    GROUP BY item.workpiece_id, item.price
                )
                SELECT b.workpiece_id, e.workpiece_id
                FROM stock_balance AS b FULL JOIN expected AS e
                  ON b.workpiece_id = e.workpiece_id AND b.price = e.price
                WHERE b.quantity IS DISTINCT FROM e.quantity
                   OR b.updated_at IS DISTINCT FROM e.updated_at
            """)
            self.assertEqual(cursor.fetchall(), [])

    def test_admin_login_and_idempotent_auth_setup(self):
        self.client.get("/exit")
        response = self.client.post("/auth/", data={"login": "admin", "password": "wrong"})
        self.assertEqual(response.status_code, 401)
        response = self.client.post("/auth/", data={"login": "admin", "password": "admin"})
        self.assertEqual(response.status_code, 302)
        with self.client.session_transaction() as session:
            self.assertEqual(session["user_group"], "admin")
            self.assertIsInstance(session["user_id"], int)
        self.assertEqual(self.client.get("/query/").status_code, 200)
        script = Path(__file__).resolve().parents[1] / "app/db/db_data/auth.sql"
        with DBContextManager(self.db_config) as cursor:
            cursor.execute(script.read_text(encoding="utf-8"))
        with DBContextManager(self.db_config) as cursor:
            cursor.execute("SELECT login, count(*) FROM internal_user GROUP BY login ORDER BY login")
            self.assertEqual(cursor.fetchall(), [("admin", 1), ("storekeeper", 1)])

    def test_storekeeper_login_and_query_restrictions(self):
        self.client.get("/exit")
        response = self.client.post("/auth/", data={
            "login": "storekeeper", "password": "storekeeper",
        })
        self.assertEqual(response.status_code, 302)
        with self.client.session_transaction() as session:
            self.assertEqual(session["user_group"], "storekeeper")
        self.assertEqual(self.client.get("/").status_code, 200)
        for path in ("/query/", "/query/workpieces", "/query/suppliers", "/query/invoices"):
            self.assertEqual(self.client.get(path).status_code, 403)
        self.client.get("/exit")
        self.assertEqual(self.client.get("/").location, "/auth/")

    def test_auth_login_does_not_allow_sql_injection(self):
        self.client.get("/exit")
        response = self.client.post("/auth/", data={"login": "admin' OR 1=1 --", "password": "admin"})
        self.assertEqual(response.status_code, 401)
        with self.client.session_transaction() as session:
            self.assertNotIn("user_group", session)

    def test_suppliers_and_sql_parameter_binding(self):
        response = self.client.post("/query/suppliers", data={"city": "Москва"})
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("МеталлСнаб", html)
        self.assertIn("Литейный двор", html)
        self.assertIn("2020-02-10", html)
        self.assertIn("2020-02-20", html)
        self.assertNotIn("Невский кузнечный завод", html)
        response = self.client.post("/query/suppliers", data={"city": "Москва' OR 1=1 --"})
        self.assertEqual(response.status_code, 200)
        self.assertIn("Ничего не найдено", response.get_data(as_text=True))

    def test_invoice_totals_and_inclusive_moscow_period(self):
        response = self.client.post("/query/invoices", data={
            "supplier_id": "1", "start_date": "2026-03-01", "end_date": "2026-03-31",
        })
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        for expected in ("17000.00", "18100.00", "6000.00", "2026-03-01 00:00:00", "2026-03-31 23:59:59.999999"):
            self.assertIn(expected, html)
        self.assertNotIn("2026-04-01", html)
        self.assertNotIn("Невский кузнечный завод", html)
        response = self.client.post("/query/invoices", data={
            "supplier_id": "1", "start_date": "2026-03-31", "end_date": "2026-03-31",
        })
        html = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn("6000.00", html)
        self.assertNotIn("17000.00", html)

    def test_database_constraints(self):
        cases = (
            ("INSERT INTO workpiece_type (name) VALUES (%s)", ("Прокат",)),
            ("INSERT INTO workpiece (type_id, name, weight, material) VALUES (%s, %s, %s, %s)", (999999, "Нет типа", 1, "Сталь")),
            ("INSERT INTO workpiece (type_id, name, weight, material) VALUES (%s, %s, %s, %s)", (1, "Нулевой вес", 0, "Сталь")),
            ("INSERT INTO invoice_item (invoice_id, workpiece_id, price, quantity) VALUES (%s, %s, %s, %s)", (1, 1, -1, 1)),
            ("INSERT INTO invoice_item (invoice_id, workpiece_id, price, quantity) VALUES (%s, %s, %s, %s)", (1, 1, 1, 0)),
            ("INSERT INTO invoice_item (invoice_id, workpiece_id, price, quantity) VALUES (%s, %s, %s, %s)", (999999, 1, 1, 1)),
            ("INSERT INTO stock_balance (workpiece_id, price, quantity, updated_at) VALUES (%s, %s, %s, CURRENT_TIMESTAMP)", (1, 900, 1)),
            ("INSERT INTO stock_balance (workpiece_id, price, quantity, updated_at) VALUES (%s, %s, %s, CURRENT_TIMESTAMP)", (1, 2, -1)),
            ("INSERT INTO supplier (company_name, city) VALUES (%s, %s)", ("Нет договора", "Москва")),
            ("INSERT INTO invoice (supplier_id, delivered_at, total) VALUES (%s, CURRENT_TIMESTAMP, %s)", (1, -1)),
            ("DELETE FROM invoice WHERE id = %s", (1,)),
            ("DELETE FROM workpiece WHERE id = %s", (1,)),
            ("DELETE FROM supplier WHERE id = %s", (1,)),
        )
        for statement, params in cases:
            with self.subTest(statement=statement, params=params):
                with self.assertRaises(psycopg2.IntegrityError):
                    with DBContextManager(self.db_config) as cursor:
                        cursor.execute(statement, params)

    def test_commit_rollback_and_connection_release(self):
        committed = DBContextManager(self.db_config)
        with committed as cursor:
            cursor.execute("INSERT INTO workpiece_type (name) VALUES (%s)", ("Проверка фиксации",))
        self.assertTrue(committed.connection.closed)
        self.assertTrue(committed.cursor.closed)

        rolled_back = DBContextManager(self.db_config)
        with self.assertRaises(RuntimeError):
            with rolled_back as cursor:
                cursor.execute("INSERT INTO workpiece_type (name) VALUES (%s)", ("Проверка отката",))
                raise RuntimeError("Проверка отката")
        self.assertTrue(rolled_back.connection.closed)
        self.assertTrue(rolled_back.cursor.closed)
        with DBContextManager(self.db_config) as cursor:
            cursor.execute("SELECT name FROM workpiece_type WHERE name IN (%s, %s)", ("Проверка фиксации", "Проверка отката"))
            self.assertEqual(cursor.fetchall(), [("Проверка фиксации",)])

    def test_report_aggregates_and_month_boundaries(self):
        def request_report(report, action, **values):
            return self.client.post(f"/reports/{report}", data={
                "year": "2026", "month": "3", "action": action, **values,
            })

        for report in ("workpieces", "supplier", "materials"):
            with self.subTest(report=report):
                self.assertIn("ещё не создан", request_report(report, "view").get_data(as_text=True))
                self.assertIn("Отчёт создан", request_report(report, "create").get_data(as_text=True))
                self.assertIn("уже создан", request_report(report, "create").get_data(as_text=True))

        html = request_report("supplier", "view").get_data(as_text=True)
        self.assertIn("МеталлСнаб", html)
        self.assertIn("Невский кузнечный завод", html)
        self.assertNotIn("Литейный двор", html)
        for supplier_id, supplier, other_workpiece in (
            ("1", "МеталлСнаб", "Поковка вала"),
            ("2", "Невский кузнечный завод", "Круг стальной"),
        ):
            response = request_report("supplier", "view", filter_value=supplier_id)
            self.assertEqual(response.status_code, 200)
            self.assertIn(supplier, response.get_data(as_text=True))
            self.assertNotIn(other_workpiece, response.get_data(as_text=True))

        with DBContextManager(self.db_config) as cursor:
            cursor.execute("""
                SELECT count(*), count(DISTINCT workpiece_id), sum(quantity), sum(total)
                FROM monthly_workpiece_report WHERE report_year = 2026 AND report_month = 3
            """)
            self.assertEqual(cursor.fetchone(), (7, 4, 63, Decimal("54100.00")))
            cursor.execute("""
                SELECT supplier_id, sum(total) FROM monthly_supplier_report
                WHERE report_year = 2026 AND report_month = 3
                GROUP BY supplier_id ORDER BY supplier_id
            """)
            self.assertEqual(cursor.fetchall(), [(1, Decimal("41100.00")), (2, Decimal("13000.00"))])
            cursor.execute("""
                SELECT material, quantity, weight, total FROM monthly_material_report
                WHERE report_year = 2026 AND report_month = 3
            """)
            self.assertEqual(set(cursor.fetchall()), {
                ("Сталь 45", 24, Decimal("60.000"), Decimal("22600.00")),
                ("Сталь Ст3", 9, Decimal("70.650"), Decimal("18500.00")),
                ("Сталь 40Х", 20, Decimal("84.000"), Decimal("10000.00")),
                ("Сталь 20", 10, Decimal("18.000"), Decimal("3000.00")),
            })

        response = self.client.post("/reports/workpieces", data={
            "year": "2026", "month": "4", "action": "create",
        })
        self.assertIn("Отчёт создан", response.get_data(as_text=True))
        with DBContextManager(self.db_config) as cursor:
            cursor.execute("SELECT quantity, total FROM monthly_workpiece_report WHERE report_month = 4")
            self.assertEqual(cursor.fetchall(), [(1, Decimal("1000.00"))])

    def test_report_concurrent_creation(self):
        from app.reports_bp.model_route import provider

        start = Barrier(2, timeout=10)

        def create_report():
            with DBContextManager(self.db_config) as cursor:
                start.wait()
                cursor.execute(provider.get("create_supplier.sql"), (2026, 2))
                return cursor.fetchone()[0]

        with ThreadPoolExecutor(max_workers=2) as executor:
            first = executor.submit(create_report)
            second = executor.submit(create_report)
            self.assertCountEqual([first.result(), second.result()], ["created", "exists"])
        with DBContextManager(self.db_config) as cursor:
            cursor.execute("SELECT count(*) FROM monthly_supplier_report WHERE report_month = 2")
            self.assertEqual(cursor.fetchone()[0], 2)

    def test_report_rollback_and_retry(self):
        from app.reports_bp.model_route import provider

        statement = provider.get("create_workpieces.sql")
        with self.assertRaises(psycopg2.errors.CheckViolation):
            with DBContextManager(self.db_config) as cursor:
                cursor.execute("""
                    ALTER TABLE monthly_workpiece_report ADD CHECK (workpiece_id <> 6)
                """)
                cursor.execute(statement, (2026, 2))
        with DBContextManager(self.db_config) as cursor:
            cursor.execute("SELECT count(*) FROM monthly_workpiece_report WHERE report_month = 2")
            self.assertEqual(cursor.fetchone()[0], 0)
            cursor.execute(statement, (2026, 2))
            self.assertEqual(cursor.fetchone()[0], "created")

    def test_report_empty_period_and_saved_snapshot(self):
        from app.reports_bp.model_route import provider

        statement = provider.get("create_materials.sql")
        with DBContextManager(self.db_config) as cursor:
            cursor.execute(statement, (2026, 1))
            self.assertEqual(cursor.fetchone()[0], "no_data")
            cursor.execute(statement, (9999, 1))
            self.assertEqual(cursor.fetchone()[0], "invalid_period")

        # Roll back the January deliveries and report to keep the fixtures intact.
        with self.assertRaisesRegex(RuntimeError, "rollback fixture"):
            with DBContextManager(self.db_config) as cursor:
                cursor.execute("""
                    INSERT INTO invoice (supplier_id, delivered_at, total)
                    VALUES (1, '2026-01-31 23:59:59+03', 1000.00)
                    RETURNING id
                """)
                invoice_id = cursor.fetchone()[0]
                cursor.execute("""
                    INSERT INTO invoice_item (invoice_id, workpiece_id, price, quantity)
                    VALUES (%s, 1, 1000.00, 1)
                """, (invoice_id,))
                cursor.execute(statement, (2026, 1))
                self.assertEqual(cursor.fetchone()[0], "created")
                cursor.execute("""
                    INSERT INTO invoice (supplier_id, delivered_at, total)
                    VALUES (1, '2026-01-15 12:00:00+03', 2000.00)
                    RETURNING id
                """)
                late_invoice_id = cursor.fetchone()[0]
                cursor.execute("""
                    INSERT INTO invoice_item (invoice_id, workpiece_id, price, quantity)
                    VALUES (%s, 1, 1000.00, 2)
                """, (late_invoice_id,))
                cursor.execute("UPDATE workpiece SET material = 'Другой материал' WHERE id = 1")
                cursor.execute(statement, (2026, 1))
                self.assertEqual(cursor.fetchone()[0], "exists")
                cursor.execute(provider.get("view_materials.sql"), (2026, 1))
                self.assertEqual(cursor.fetchall(), [
                    ("Сталь 45", 1, Decimal("2.500"), Decimal("1000.00")),
                ])
                raise RuntimeError("rollback fixture")

    def test_receiving_invoice_stock_and_atomic_rollback(self):
        from app.invoice_bp.route import provider

        with DBContextManager(self.db_config) as cursor:
            cursor.execute("INSERT INTO workpiece_type (name) VALUES ('Приёмка тест') RETURNING id")
            type_id = cursor.fetchone()[0]
            cursor.execute("INSERT INTO workpiece (type_id, name, weight, material) VALUES (%s, 'Тест приёмки', 1, 'Сталь') RETURNING id", (type_id,))
            workpiece_id = cursor.fetchone()[0]

        def cleanup_receiving():
            with DBContextManager(self.db_config) as cursor:
                cursor.execute("SELECT DISTINCT invoice_id FROM invoice_item WHERE workpiece_id = %s", (workpiece_id,))
                invoice_ids = [row[0] for row in cursor.fetchall()]
                cursor.execute("DELETE FROM invoice_item WHERE workpiece_id = %s", (workpiece_id,))
                cursor.execute("DELETE FROM invoice WHERE id = ANY(%s)", (invoice_ids,))
                cursor.execute("DELETE FROM stock_balance WHERE workpiece_id = %s", (workpiece_id,))
                cursor.execute("DELETE FROM workpiece WHERE id = %s", (workpiece_id,))
                cursor.execute("DELETE FROM workpiece_type WHERE id = %s", (type_id,))

        self.addCleanup(cleanup_receiving)

        self.client.get("/exit")
        response = self.client.post("/auth/", data={"login": "storekeeper", "password": "storekeeper"})
        self.assertEqual(response.status_code, 302)
        header = {"supplier_id": "1", "delivered_at": "2026-11-19"}
        for price, quantity in (("12.50", "2"), ("12.50", "3"), ("20.00", "4")):
            response = self.client.post("/invoice/", data={
                **header, "workpiece_id": str(workpiece_id),
                f"price_{workpiece_id}": price, f"quantity_{workpiece_id}": quantity,
            })
            self.assertEqual(response.status_code, 302)
        response = self.client.post("/invoice/", data={**header, "action": "accept"})
        self.assertEqual(response.status_code, 200)
        self.assertIn("Поставка принята", response.get_data(as_text=True))
        with self.client.session_transaction() as session:
            self.assertNotIn("invoice_draft", session)
        with DBContextManager(self.db_config) as cursor:
            cursor.execute("SELECT price, quantity, (updated_at AT TIME ZONE 'Europe/Moscow')::date::text FROM stock_balance WHERE workpiece_id = %s ORDER BY price", (workpiece_id,))
            self.assertEqual(cursor.fetchall(), [(Decimal("12.50"), 5, "2026-11-19"), (Decimal("20.00"), 4, "2026-11-19")])
            cursor.execute("SELECT i.total, count(*) FROM invoice i JOIN invoice_item item ON item.invoice_id = i.id WHERE item.workpiece_id = %s GROUP BY i.id", (workpiece_id,))
            self.assertEqual(cursor.fetchall(), [(Decimal("142.50"), 3)])

        # An earlier delivery replaces the balance date as agreed, while adding quantity.
        earlier = {**header, "delivered_at": "2026-11-18"}
        self.client.post("/invoice/", data={**earlier, "workpiece_id": str(workpiece_id), f"price_{workpiece_id}": "12.50", f"quantity_{workpiece_id}": "1"})
        self.assertEqual(self.client.post("/invoice/", data={**earlier, "action": "accept"}).status_code, 200)
        with DBContextManager(self.db_config) as cursor:
            cursor.execute("SELECT quantity, (updated_at AT TIME ZONE 'Europe/Moscow')::date::text FROM stock_balance WHERE workpiece_id = %s AND price = 12.50", (workpiece_id,))
            self.assertEqual(cursor.fetchone(), (6, "2026-11-18"))
            cursor.execute("SELECT (SELECT count(*) FROM invoice), (SELECT count(*) FROM invoice_item)")
            before = cursor.fetchone()

        # Fail on the second line after the first line and its balance were written.
        for price in ("12.50", "33.00"):
            self.client.post("/invoice/", data={**header, "workpiece_id": str(workpiece_id), f"price_{workpiece_id}": price, f"quantity_{workpiece_id}": "1"})
        original_get = provider.get
        calls = 0

        def fail_second_line(filename):
            nonlocal calls
            if filename == "create_item.sql":
                calls += 1
                if calls == 2:
                    return original_get(filename) + " SELECT 1 / 0;"
            return original_get(filename)

        with patch.object(provider, "get", side_effect=fail_second_line):
            self.assertEqual(self.client.post("/invoice/", data={**header, "action": "accept"}).status_code, 503)
        with self.client.session_transaction() as session:
            self.assertEqual(len(session["invoice_draft"]["lines"]), 2)
        with DBContextManager(self.db_config) as cursor:
            cursor.execute("SELECT (SELECT count(*) FROM invoice), (SELECT count(*) FROM invoice_item)")
            self.assertEqual(cursor.fetchone(), before)
            cursor.execute("SELECT price, quantity, (updated_at AT TIME ZONE 'Europe/Moscow')::date::text FROM stock_balance WHERE workpiece_id = %s ORDER BY price", (workpiece_id,))
            self.assertEqual(cursor.fetchall(), [(Decimal("12.50"), 6, "2026-11-18"), (Decimal("20.00"), 4, "2026-11-19")])


if __name__ == "__main__":
    unittest.main()
