SELECT workpiece_id, workpiece_name, price, quantity, total
FROM monthly_supplier_report
WHERE report_year = %s AND report_month = %s AND supplier_id = %s
ORDER BY workpiece_id, price;
