import io
import re
from datetime import datetime
from flask import (
    Blueprint,
    current_app,
    flash,
    jsonify,
    make_response,
    redirect,
    render_template,
    request,
    send_file,
    session,
    url_for,
)
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet
from models import get_db
from routes import login_required

billing_bp = Blueprint("billing", __name__)


@billing_bp.route("/billing")
@login_required
def pos():
    db = get_db()
    products = db.execute(
        """
        SELECT p.id, p.name, p.selling_price, p.quantity, p.barcode, c.name AS category_name
        FROM products p
        LEFT JOIN categories c ON p.category_id = c.id
        WHERE p.is_active = 1
        ORDER BY p.name ASC
        """
    ).fetchall()
    customers = db.execute("SELECT id, name, phone FROM customers ORDER BY id ASC").fetchall()
    resp = make_response(
        render_template(
            "billing.html",
            products=products,
            customers=customers,
            default_tax_rate=current_app.config["DEFAULT_TAX_RATE"],
        )
    )
    resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    resp.headers["Pragma"] = "no-cache"
    return resp


@billing_bp.route("/api/products/search")
@login_required
def search_products_api():
    q = request.args.get("q", "").strip()
    db = get_db()
    if not q:
        rows = db.execute(
            "SELECT id, name, selling_price, quantity, barcode FROM products WHERE is_active = 1 ORDER BY name LIMIT 20"
        ).fetchall()
    else:
        rows = db.execute(
            """
            SELECT id, name, selling_price, quantity, barcode
            FROM products
            WHERE is_active = 1 AND (barcode = ? OR name LIKE ? OR barcode LIKE ?)
            ORDER BY CASE WHEN barcode = ? THEN 0 ELSE 1 END, name
            LIMIT 20
            """,
            (q, f"%{q}%", f"%{q}%", q),
        ).fetchall()

    return jsonify([dict(r) for r in rows])


@billing_bp.route("/billing/checkout", methods=["POST"])
@login_required
def checkout():
    payload = request.get_json(silent=True) or {}
    items = payload.get("items", [])
    customer_id = payload.get("customer_id") or None
    customer_name = (payload.get("customer_name") or "").strip()
    customer_phone = (payload.get("customer_phone") or "").strip()
    payment_mode = payload.get("payment_mode", "Cash")

    try:
        discount = float(payload.get("discount", 0) or 0)
        tax_rate = float(payload.get("tax_rate", 0) or 0)
    except (TypeError, ValueError):
        return jsonify({"success": False, "error": "Invalid discount or tax rate."}), 400

    if discount < 0 or tax_rate < 0:
        return jsonify({"success": False, "error": "Discount and tax rate cannot be negative."}), 400

    if customer_name and any(ch.isdigit() for ch in customer_name):
        return jsonify({"success": False, "error": "Customer name cannot contain numbers."}), 400

    if customer_phone and not re.fullmatch(r"\d{10}", customer_phone):
        return jsonify({"success": False, "error": "Phone number must be exactly 10 digits."}), 400

    if not items or not isinstance(items, list):
        return jsonify({"success": False, "error": "Cart is empty."}), 400

    if payment_mode not in ("Cash", "UPI", "Card", "Credit"):
        payment_mode = "Cash"

    # Merge duplicate product_ids if any
    merged_items = {}
    for entry in items:
        try:
            pid = int(entry.get("product_id"))
            qty = int(entry.get("quantity"))
        except (TypeError, ValueError):
            return jsonify({"success": False, "error": "Invalid product or quantity."}), 400
        if qty <= 0:
            return jsonify({"success": False, "error": "Quantity must be greater than zero."}), 400
        merged_items[pid] = merged_items.get(pid, 0) + qty

    db = get_db()
    try:
        db.execute("BEGIN IMMEDIATE")

        resolved_items = []
        subtotal = 0.0

        for pid, req_qty in merged_items.items():
            product = db.execute(
                """
                SELECT id, name, purchase_price, selling_price, quantity
                FROM products
                WHERE id = ? AND is_active = 1
                """,
                (pid,),
            ).fetchone()

            if product is None:
                db.rollback()
                return jsonify({"success": False, "error": f"Product #{pid} not found."}), 400

            if product["quantity"] < req_qty:
                db.rollback()
                return (
                    jsonify(
                        {
                            "success": False,
                            "error": f"Insufficient stock for '{product['name']}'. Available: {product['quantity']}, Requested: {req_qty}.",
                        }
                    ),
                    400,
                )

            line_total = round(float(product["selling_price"]) * req_qty, 2)
            subtotal += line_total
            resolved_items.append(
                {
                    "product_id": product["id"],
                    "product_name": product["name"],
                    "quantity": req_qty,
                    "purchase_price": float(product["purchase_price"]),
                    "price": float(product["selling_price"]),
                    "line_total": line_total,
                }
            )

        subtotal = round(subtotal, 2)
        if discount > subtotal:
            discount = subtotal
        taxable = round(subtotal - discount, 2)
        tax = round(taxable * tax_rate / 100.0, 2)
        total = round(taxable + tax, 2)

        now = datetime.now()
        date_prefix = now.strftime("%Y%m%d")
        count_today = db.execute(
            "SELECT COUNT(*) FROM bills WHERE bill_number LIKE ?",
            (f"INV-{date_prefix}-%",),
        ).fetchone()[0]
        bill_number = f"INV-{date_prefix}-{count_today + 1:04d}"

        if not customer_id and (customer_name or customer_phone):
            existing_customer = None
            if customer_phone:
                existing_customer = db.execute(
                    "SELECT id FROM customers WHERE phone = ?", (customer_phone,)
                ).fetchone()
            if existing_customer is None and customer_name:
                existing_customer = db.execute(
                    "SELECT id FROM customers WHERE lower(name) = lower(?)", (customer_name,)
                ).fetchone()

            if existing_customer:
                customer_id = existing_customer["id"]
            else:
                cur_cust = db.execute(
                    "INSERT INTO customers (name, phone) VALUES (?, ?)",
                    (customer_name or "Walk-in Customer", customer_phone or None),
                )
                customer_id = cur_cust.lastrowid

        cur = db.execute(
            """
            INSERT INTO bills
            (bill_number, customer_id, date_time, subtotal, discount, tax_rate, tax, total, payment_mode, user_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                bill_number,
                int(customer_id) if customer_id else None,
                now.strftime("%Y-%m-%d %H:%M:%S"),
                subtotal,
                round(discount, 2),
                round(tax_rate, 2),
                tax,
                total,
                payment_mode,
                session.get("user_id"),
            ),
        )
        bill_id = cur.lastrowid

        for item in resolved_items:
            db.execute(
                """
                INSERT INTO bill_items
                (bill_id, product_id, product_name, quantity, purchase_price, price, line_total)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    bill_id,
                    item["product_id"],
                    item["product_name"],
                    item["quantity"],
                    item["purchase_price"],
                    item["price"],
                    item["line_total"],
                ),
            )
            res = db.execute(
                "UPDATE products SET quantity = quantity - ? WHERE id = ? AND quantity >= ?",
                (item["quantity"], item["product_id"], item["quantity"]),
            )
            if res.rowcount != 1:
                raise RuntimeError("Concurrent stock modification detected.")

        db.commit()
        return jsonify(
            {
                "success": True,
                "bill_id": bill_id,
                "bill_number": bill_number,
                "redirect_url": url_for("billing.bill_preview", bill_id=bill_id, completed=1),
            }
        )

    except Exception as exc:
        db.rollback()
        return jsonify({"success": False, "error": f"Checkout failed: {exc}"}), 500


def _load_bill(db, bill_id):
    bill = db.execute(
        """
        SELECT b.*,
               COALESCE(c.name, 'Walk-in Customer') AS customer_name,
               c.phone AS customer_phone,
               c.address AS customer_address,
               COALESCE(u.name, 'Staff') AS cashier_name
        FROM bills b
        LEFT JOIN customers c ON b.customer_id = c.id
        LEFT JOIN users u ON b.user_id = u.id
        WHERE b.id = ?
        """,
        (bill_id,),
    ).fetchone()
    if not bill:
        return None, []
    items = db.execute(
        "SELECT * FROM bill_items WHERE bill_id = ? ORDER BY id ASC", (bill_id,)
    ).fetchall()
    return bill, items


@billing_bp.route("/bills/<int:bill_id>")
@login_required
def bill_preview(bill_id):
    db = get_db()
    bill, items = _load_bill(db, bill_id)
    if not bill:
        flash("Bill not found.", "danger")
        return redirect(url_for("billing.sales_history"))
    return render_template("bill_preview.html", bill=bill, items=items)


@billing_bp.route("/bills/<int:bill_id>/pdf")
@login_required
def bill_pdf(bill_id):
    db = get_db()
    bill, items = _load_bill(db, bill_id)
    if not bill:
        flash("Bill not found.", "danger")
        return redirect(url_for("billing.sales_history"))

    buffer = io.BytesIO()
    # Compact 80mm thermal / mall receipt page size
    receipt_width = 80 * mm
    receipt_height = max(130, 95 + len(items) * 8) * mm
    doc = SimpleDocTemplate(
        buffer,
        pagesize=(receipt_width, receipt_height),
        rightMargin=4 * mm,
        leftMargin=4 * mm,
        topMargin=5 * mm,
        bottomMargin=5 * mm,
    )
    styles = getSampleStyleSheet()
    center_style = styles["Normal"].clone("CenterReceipt")
    center_style.alignment = 1
    center_style.fontName = "Courier"
    center_style.fontSize = 8
    center_style.leading = 10

    title_style = center_style.clone("TitleReceipt")
    title_style.fontName = "Courier-Bold"
    title_style.fontSize = 10
    title_style.leading = 12

    left_style = center_style.clone("LeftReceipt")
    left_style.alignment = 0

    elements = []

    shop_name = current_app.config["SHOP_NAME"]
    shop_addr = current_app.config["SHOP_ADDRESS"]
    shop_phone = current_app.config["SHOP_PHONE"]
    shop_gst = current_app.config["SHOP_GSTIN"]

    elements.append(Paragraph(shop_name, title_style))
    elements.append(Paragraph(shop_addr, center_style))
    elements.append(Paragraph(f"Ph: {shop_phone} | GSTIN: {shop_gst}", center_style))
    elements.append(Paragraph("-" * 42, center_style))

    elements.append(Paragraph(f"Bill: {bill['bill_number']}", left_style))
    elements.append(Paragraph(f"Date: {bill['date_time']}", left_style))
    cust_line = f"Cust: {bill['customer_name']}"
    if bill["customer_phone"]:
        cust_line += f" ({bill['customer_phone']})"
    elements.append(Paragraph(cust_line, left_style))
    elements.append(
        Paragraph(f"Pay: {bill['payment_mode']} | Staff: {bill['cashier_name']}", left_style)
    )
    elements.append(Spacer(1, 4))

    table_data = [["ITEM", "QTY", "RATE", "AMT"]]
    for item in items:
        name = item["product_name"][:22]
        table_data.append(
            [
                name,
                str(item["quantity"]),
                f"{item['price']:.2f}",
                f"{item['line_total']:.2f}",
            ]
        )

    table_data.append(["Subtotal", "", "", f"{bill['subtotal']:.2f}"])
    if bill["discount"] > 0:
        table_data.append(["Discount", "", "", f"-{bill['discount']:.2f}"])
    table_data.append([f"GST ({bill['tax_rate']:.1f}%)", "", "", f"{bill['tax']:.2f}"])
    table_data.append(["TOTAL", "", "", f"Rs.{bill['total']:.2f}"])

    items_table = Table(table_data, colWidths=[34 * mm, 9 * mm, 14 * mm, 15 * mm])
    items_table.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (-1, -1), "Courier"),
                ("FONTNAME", (0, 0), (-1, 0), "Courier-Bold"),
                ("FONTNAME", (0, -1), (-1, -1), "Courier-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 7.5),
                ("FONTSIZE", (0, -1), (-1, -1), 8.5),
                ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
                ("LINEABOVE", (0, 0), (-1, 0), 0.5, colors.black),
                ("LINEBELOW", (0, 0), (-1, 0), 0.5, colors.black),
                ("LINEABOVE", (0, len(items) + 1), (-1, len(items) + 1), 0.5, colors.black),
                ("LINEABOVE", (0, -1), (-1, -1), 0.75, colors.black),
                ("TOPPADDING", (0, 0), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
                ("LEFTPADDING", (0, 0), (-1, -1), 1),
                ("RIGHTPADDING", (0, 0), (-1, -1), 1),
            ]
        )
    )
    elements.append(items_table)
    elements.append(Spacer(1, 6))
    elements.append(Paragraph("*** THANK YOU! VISIT AGAIN ***", center_style))

    doc.build(elements)
    buffer.seek(0)
    return send_file(
        buffer,
        mimetype="application/pdf",
        as_attachment=True,
        download_name=f"{bill['bill_number']}.pdf",
    )


@billing_bp.route("/sales")
@login_required
def sales_history():
    db = get_db()
    q = request.args.get("q", "").strip()
    start_date = request.args.get("start_date", "").strip()
    end_date = request.args.get("end_date", "").strip()
    customer_id = request.args.get("customer_id", "").strip()

    sql = """
        SELECT b.*, COALESCE(c.name, 'Walk-in Customer') AS customer_name,
               COALESCE(u.name, 'Staff') AS cashier_name
        FROM bills b
        LEFT JOIN customers c ON b.customer_id = c.id
        LEFT JOIN users u ON b.user_id = u.id
        WHERE 1=1
    """
    params = []

    if q:
        sql += " AND (b.bill_number LIKE ? OR c.name LIKE ? OR c.phone LIKE ?)"
        params.extend([f"%{q}%", f"%{q}%", f"%{q}%"])
    if start_date:
        sql += " AND date(b.date_time) >= ?"
        params.append(start_date)
    if end_date:
        sql += " AND date(b.date_time) <= ?"
        params.append(end_date)
    if customer_id.isdigit():
        sql += " AND b.customer_id = ?"
        params.append(int(customer_id))

    sql += " ORDER BY b.date_time DESC, b.id DESC"
    bills = db.execute(sql, params).fetchall()
    total_amount = round(sum(float(b["total"]) for b in bills), 2)

    return render_template(
        "sales_history.html",
        bills=bills,
        total_amount=total_amount,
        q=q,
        start_date=start_date,
        end_date=end_date,
    )

