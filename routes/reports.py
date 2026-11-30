import csv
import io
from datetime import datetime
from flask import Blueprint, Response, render_template, request
from models import get_db
from routes import login_required

reports_bp = Blueprint("reports", __name__)


@reports_bp.route("/reports")
@login_required
def index():
    db = get_db()
    month = request.args.get("month", datetime.now().strftime("%Y-%m"))

    daily_sales = db.execute(
        """
        SELECT date(date_time) AS sale_date,
               COUNT(*) AS bill_count,
               COALESCE(SUM(total), 0) AS revenue
        FROM bills
        WHERE strftime('%Y-%m', date_time) = ?
        GROUP BY date(date_time)
        ORDER BY sale_date DESC
        """,
        (month,),
    ).fetchall()

    monthly_sales = db.execute(
        """
        SELECT strftime('%Y-%m', date_time) AS sale_month,
               COUNT(*) AS bill_count,
               COALESCE(SUM(total), 0) AS revenue
        FROM bills
        GROUP BY strftime('%Y-%m', date_time)
        ORDER BY sale_month DESC
        LIMIT 12
        """
    ).fetchall()

    top_products = db.execute(
        """
        SELECT bi.product_name,
               SUM(bi.quantity) AS total_qty,
               COALESCE(SUM(bi.line_total), 0) AS total_revenue,
               COALESCE(SUM((bi.price - bi.purchase_price) * bi.quantity), 0) AS est_profit
        FROM bill_items bi
        JOIN bills b ON bi.bill_id = b.id
        WHERE strftime('%Y-%m', b.date_time) = ?
        GROUP BY bi.product_id, bi.product_name
        ORDER BY total_qty DESC
        LIMIT 10
        """,
        (month,),
    ).fetchall()

    profit_summary = db.execute(
        """
        SELECT COALESCE(SUM(bi.line_total), 0) AS gross_sales,
               COALESCE(SUM(bi.purchase_price * bi.quantity), 0) AS total_cost,
               COALESCE(SUM((bi.price - bi.purchase_price) * bi.quantity), 0) AS net_profit
        FROM bill_items bi
        JOIN bills b ON bi.bill_id = b.id
        WHERE strftime('%Y-%m', b.date_time) = ?
        """,
        (month,),
    ).fetchone()

    chart_labels = [r["sale_date"][5:] for r in reversed(daily_sales)]
    chart_values = [round(float(r["revenue"]), 2) for r in reversed(daily_sales)]

    return render_template(
        "reports.html",
        month=month,
        daily_sales=daily_sales,
        monthly_sales=monthly_sales,
        top_products=top_products,
        profit_summary=profit_summary,
        chart_labels=chart_labels,
        chart_values=chart_values,
    )


@reports_bp.route("/reports/export")
@login_required
def export_csv():
    db = get_db()
    month = request.args.get("month", datetime.now().strftime("%Y-%m"))

    rows = db.execute(
        """
        SELECT b.bill_number, b.date_time,
               COALESCE(c.name, 'Walk-in Customer') AS customer_name,
               b.subtotal, b.discount, b.tax, b.total, b.payment_mode
        FROM bills b
        LEFT JOIN customers c ON b.customer_id = c.id
        WHERE strftime('%Y-%m', b.date_time) = ?
        ORDER BY b.date_time DESC
        """,
        (month,),
    ).fetchall()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Bill Number", "Date & Time", "Customer", "Subtotal", "Discount", "Tax", "Total", "Payment Mode"])
    for r in rows:
        writer.writerow([
            r["bill_number"],
            r["date_time"],
            r["customer_name"],
            f"{r['subtotal']:.2f}",
            f"{r['discount']:.2f}",
            f"{r['tax']:.2f}",
            f"{r['total']:.2f}",
            r["payment_mode"],
        ])

    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename=sales_report_{month}.csv"},
    )

