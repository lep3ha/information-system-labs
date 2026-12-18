SELECT supplier_id, supplier_name, delivery_count, quantity, total
FROM monthly_supplier_report
WHERE report_year = %s AND report_month = %s
ORDER BY supplier_name, supplier_id;
