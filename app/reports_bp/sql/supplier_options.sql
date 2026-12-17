SELECT DISTINCT supplier_id AS value,
       supplier_name || ' (код ' || supplier_id || ')' AS label
FROM monthly_supplier_report
WHERE report_year = %s AND report_month = %s
ORDER BY label, value;
