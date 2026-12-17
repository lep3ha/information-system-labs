SELECT workpiece_id, workpiece_name, price, quantity, total
FROM monthly_workpiece_report
WHERE report_year = %s AND report_month = %s
ORDER BY workpiece_id, price;
