from datetime import datetime, timedelta
from flask import Blueprint, render_template
from models import get_db
from routes import login_required

dashboard_bp = Blueprint("dashboard", __name__)


@dashboard_bp.route("/")
@login_required
def index():
    db = get_db()
    today_str = datetime.now().strftime("%Y-%m-%d")

    today_sales_row = db.execute(
        """
        SELECT COALESCE(SUM(total), 0) AS total_sales, COUNT(*) AS bill_count
        FROM bills
        WHERE date(date_time) = ?
        """,
        (today_str,),
    ).fetchone()

    total_products = db.execute(
        "SELECT COUNT(*) FROM products WHERE is_active = 1"
    ).fetchone()[0]

    low_stock_items = db.execute(
        """
        SELECT p.*, c.name AS category_name
        FROM products p
        LEFT JOIN categories c ON p.category_id = c.id
        WHERE p.is_active = 1 AND p.quantity <= p.min_stock
        ORDER BY p.quantity ASC, p.name ASC
        """
    ).fetchall()

    expiring_soon_limit = (datetime.now() + timedelta(days=30)).strftime("%Y-%m-%d")
    expiring_items = db.execute(
        """
        SELECT id, name, expiry_date, quantity
        FROM products
        WHERE is_active = 1 AND expiry_date IS NOT NULL AND expiry_date != ''
          AND expiry_date <= ?
        ORDER BY expiry_date ASC
        LIMIT 8
        """,
        (expiring_soon_limit,),
    ).fetchall()

    recent_bills = db.execute(
        """
        SELECT b.*, COALESCE(c.name, 'Walk-in Customer') AS customer_name
        FROM bills b
        LEFT JOIN customers c ON b.customer_id = c.id
        ORDER BY b.date_time DESC, b.id DESC
        LIMIT 8
        """
    ).fetchall()

    # Last 7 days sales for Chart.js
    chart_labels = []
    chart_values = []
    for i in range(6, -1, -1):
        d = (datetime.now() - timedelta(days=i)).strftime("%Y-%m-%d")
        row = db.execute(
            "SELECT COALESCE(SUM(total), 0) AS s FROM bills WHERE date(date_time) = ?",
            (d,),
        ).fetchone()
        chart_labels.append(d[5:])  # MM-DD
        chart_values.append(round(float(row["s"]), 2))

    return render_template(
        "dashboard.html",
        today_sales=round(float(today_sales_row["total_sales"]), 2),
        today_bills=today_sales_row["bill_count"],
        total_products=total_products,
        low_stock_items=low_stock_items,
        low_stock_count=len(low_stock_items),
        expiring_items=expiring_items,
        recent_bills=recent_bills,
        chart_labels=chart_labels,
        chart_values=chart_values,
    )

