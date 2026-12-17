BEGIN;

CREATE TABLE IF NOT EXISTS monthly_workpiece_report (
    report_year INTEGER NOT NULL,
    report_month INTEGER NOT NULL CHECK (report_month BETWEEN 1 AND 12),
    workpiece_id INTEGER NOT NULL,
    workpiece_name VARCHAR(200) NOT NULL,
    price NUMERIC(12, 2) NOT NULL,
    quantity BIGINT NOT NULL,
    total NUMERIC NOT NULL,
    PRIMARY KEY (report_year, report_month, workpiece_id, price)
);

CREATE TABLE IF NOT EXISTS monthly_supplier_report (
    report_year INTEGER NOT NULL,
    report_month INTEGER NOT NULL CHECK (report_month BETWEEN 1 AND 12),
    supplier_id INTEGER NOT NULL,
    supplier_name VARCHAR(100) NOT NULL,
    workpiece_id INTEGER NOT NULL,
    workpiece_name VARCHAR(200) NOT NULL,
    price NUMERIC(12, 2) NOT NULL,
    quantity BIGINT NOT NULL,
    total NUMERIC NOT NULL,
    PRIMARY KEY (report_year, report_month, supplier_id, workpiece_id, price)
);

CREATE TABLE IF NOT EXISTS monthly_material_report (
    report_year INTEGER NOT NULL,
    report_month INTEGER NOT NULL CHECK (report_month BETWEEN 1 AND 12),
    material VARCHAR(100) NOT NULL,
    quantity BIGINT NOT NULL,
    weight NUMERIC NOT NULL,
    total NUMERIC NOT NULL,
    PRIMARY KEY (report_year, report_month, material)
);

CREATE OR REPLACE PROCEDURE create_monthly_workpiece_report(
    IN p_year INTEGER, IN p_month INTEGER, OUT result TEXT
)
LANGUAGE plpgsql
AS $$
DECLARE
    month_start DATE;
BEGIN
    IF p_year IS NULL OR p_year NOT BETWEEN 1 AND 9999
        OR p_month IS NULL OR p_month NOT BETWEEN 1 AND 12 THEN
        result := 'invalid_period';
        RETURN;
    END IF;
    month_start := make_date(p_year, p_month, 1);
    IF month_start >= date_trunc('month', CURRENT_TIMESTAMP AT TIME ZONE 'Europe/Moscow') THEN
        result := 'invalid_period';
        RETURN;
    END IF;

    LOCK TABLE monthly_workpiece_report IN SHARE ROW EXCLUSIVE MODE;
    IF EXISTS (
        SELECT 1 FROM monthly_workpiece_report
        WHERE report_year = p_year AND report_month = p_month
    ) THEN
        result := 'exists';
        RETURN;
    END IF;

    INSERT INTO monthly_workpiece_report (
        report_year, report_month, workpiece_id, workpiece_name, price, quantity, total
    )
    SELECT p_year, p_month, w.id, w.name, item.price,
           SUM(item.quantity), SUM(item.price * item.quantity)
    FROM invoice AS i
    JOIN invoice_item AS item ON item.invoice_id = i.id
    JOIN workpiece AS w ON w.id = item.workpiece_id
    WHERE i.delivered_at >= (month_start::timestamp AT TIME ZONE 'Europe/Moscow')
      AND i.delivered_at < ((month_start + INTERVAL '1 month') AT TIME ZONE 'Europe/Moscow')
    GROUP BY w.id, w.name, item.price;

    IF FOUND THEN
        result := 'created';
    ELSE
        result := 'no_data';
    END IF;
END;
$$;

CREATE OR REPLACE PROCEDURE create_monthly_supplier_report(
    IN p_year INTEGER, IN p_month INTEGER, OUT result TEXT
)
LANGUAGE plpgsql
AS $$
DECLARE
    month_start DATE;
BEGIN
    IF p_year IS NULL OR p_year NOT BETWEEN 1 AND 9999
        OR p_month IS NULL OR p_month NOT BETWEEN 1 AND 12 THEN
        result := 'invalid_period';
        RETURN;
    END IF;
    month_start := make_date(p_year, p_month, 1);
    IF month_start >= date_trunc('month', CURRENT_TIMESTAMP AT TIME ZONE 'Europe/Moscow') THEN
        result := 'invalid_period';
        RETURN;
    END IF;

    LOCK TABLE monthly_supplier_report IN SHARE ROW EXCLUSIVE MODE;
    IF EXISTS (
        SELECT 1 FROM monthly_supplier_report
        WHERE report_year = p_year AND report_month = p_month
    ) THEN
        result := 'exists';
        RETURN;
    END IF;

    INSERT INTO monthly_supplier_report (
        report_year, report_month, supplier_id, supplier_name,
        workpiece_id, workpiece_name, price, quantity, total
    )
    SELECT p_year, p_month, s.id, s.company_name, w.id, w.name, item.price,
           SUM(item.quantity), SUM(item.price * item.quantity)
    FROM invoice AS i
    JOIN invoice_item AS item ON item.invoice_id = i.id
    JOIN workpiece AS w ON w.id = item.workpiece_id
    JOIN supplier AS s ON s.id = i.supplier_id
    WHERE i.delivered_at >= (month_start::timestamp AT TIME ZONE 'Europe/Moscow')
      AND i.delivered_at < ((month_start + INTERVAL '1 month') AT TIME ZONE 'Europe/Moscow')
    GROUP BY s.id, s.company_name, w.id, w.name, item.price;

    IF FOUND THEN
        result := 'created';
    ELSE
        result := 'no_data';
    END IF;
END;
$$;

CREATE OR REPLACE PROCEDURE create_monthly_material_report(
    IN p_year INTEGER, IN p_month INTEGER, OUT result TEXT
)
LANGUAGE plpgsql
AS $$
DECLARE
    month_start DATE;
BEGIN
    IF p_year IS NULL OR p_year NOT BETWEEN 1 AND 9999
        OR p_month IS NULL OR p_month NOT BETWEEN 1 AND 12 THEN
        result := 'invalid_period';
        RETURN;
    END IF;
    month_start := make_date(p_year, p_month, 1);
    IF month_start >= date_trunc('month', CURRENT_TIMESTAMP AT TIME ZONE 'Europe/Moscow') THEN
        result := 'invalid_period';
        RETURN;
    END IF;

    LOCK TABLE monthly_material_report IN SHARE ROW EXCLUSIVE MODE;
    IF EXISTS (
        SELECT 1 FROM monthly_material_report
        WHERE report_year = p_year AND report_month = p_month
    ) THEN
        result := 'exists';
        RETURN;
    END IF;

    INSERT INTO monthly_material_report (
        report_year, report_month, material, quantity, weight, total
    )
    SELECT p_year, p_month, w.material, SUM(item.quantity),
           SUM(w.weight * item.quantity), SUM(item.price * item.quantity)
    FROM invoice AS i
    JOIN invoice_item AS item ON item.invoice_id = i.id
    JOIN workpiece AS w ON w.id = item.workpiece_id
    WHERE i.delivered_at >= (month_start::timestamp AT TIME ZONE 'Europe/Moscow')
      AND i.delivered_at < ((month_start + INTERVAL '1 month') AT TIME ZONE 'Europe/Moscow')
    GROUP BY w.material;

    IF FOUND THEN
        result := 'created';
    ELSE
        result := 'no_data';
    END IF;
END;
$$;

COMMIT;
