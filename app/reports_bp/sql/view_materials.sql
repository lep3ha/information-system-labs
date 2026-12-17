SELECT material, quantity, weight, total
FROM monthly_material_report
WHERE report_year = %s AND report_month = %s
ORDER BY material;
