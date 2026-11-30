# Local Shop Inventory & Billing System (DailyNeeds Mart)

A full-featured, lightweight web application for small retail shops (grocery, stationery, medical, hardware) to manage products, stock levels, customers, suppliers, GST billing, PDF invoices, and sales/profit reports.

## Features
- **Role-Based Authentication:** Owner (`admin`) and `cashier` roles with hashed passwords (`werkzeug.security`).
- **Product & Stock Management:** Add, edit, soft-delete, search by name/barcode, filter by category/low stock, quick stock-in, and expiry date tracking.
- **Transaction-Safe Billing (POS):** Searchable product grid + USB barcode scanner support, auto-calculated subtotal, discount, GST, and atomic stock deduction inside a SQLite `BEGIN IMMEDIATE` transaction (blocks overselling).
- **Print & PDF Invoices:** Clean print-ready invoice view and downloadable PDF invoices powered by ReportLab.
- **Sales History & Reports:** Filter bills by date range/customer/bill number, view daily & monthly sales, top-selling products, estimated profit reports, Chart.js visualizations, and CSV export.
- **Customers, Suppliers & Backup:** Track customer purchase history, record supplier stock purchases, and download SQLite database backups.

## Tech Stack
- **Backend:** Python 3, Flask, SQLite
- **Frontend:** HTML5, CSS3, Bootstrap 5, Chart.js
- **PDF Generation:** ReportLab
- **Testing:** pytest

## Setup & Run
1. Create and activate the virtual environment:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
2. Run the application:
   ```powershell
   python app.py
   ```
3. Open `http://127.0.0.1:5000` in your browser.
   - **Admin login:** `admin` / `admin123`
   - **Cashier login:** `cashier` / `cashier123`

## Running Tests
```powershell
.\.venv\Scripts\pytest
```

