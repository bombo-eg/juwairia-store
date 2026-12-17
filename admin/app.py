import os
from dotenv import load_dotenv
load_dotenv()

import socket
import csv
import io
import uuid
import urllib.request
import urllib.error
from datetime import datetime, date

from flask import Flask, render_template, request, redirect, url_for, flash, send_file, session

from db import init_db, get_conn, backup_db, get_list, DEFAULT_LISTS
from logic import product_costing, all_products_with_stock, order_totals, dashboard_kpis
from updater import get_update_status, pull_updates

app = Flask(__name__)
app.secret_key = os.getenv("APP_SECRET_KEY", "")
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")
APP_PASSWORD = os.getenv("APP_PASSWORD", "").strip()

@app.before_request
def require_local_manager_password():
    if request.endpoint in ("login", "static"):
        return None
    if not APP_PASSWORD or not app.secret_key:
        return render_template("setup_required.html"), 503
    if not session.get("manager_authenticated"):
        return redirect(url_for("login", next=request.path))
    return None

@app.route("/login", methods=["GET", "POST"])
def login():
    if not APP_PASSWORD or not app.secret_key:
        return render_template("setup_required.html"), 503
    if request.method == "POST":
        if request.form.get("password", "") == APP_PASSWORD and APP_PASSWORD:
            session["manager_authenticated"] = True
            session.permanent = True
            return redirect(request.args.get("next") or url_for("dashboard"))
        flash("Incorrect password.")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

DATE_PRESETS = ["Today", "This Week", "This Month", "This Year", "All Time"]


def today_str():
    return date.today().isoformat()


def preset_range(preset):
    today = date.today()
    if preset == "Today":
        return today.isoformat(), today.isoformat()
    if preset == "This Week":
        start = today.fromordinal(today.toordinal() - today.weekday())
        return start.isoformat(), today.isoformat()
    if preset == "This Month":
        return today.replace(day=1).isoformat(), today.isoformat()
    if preset == "This Year":
        return today.replace(month=1, day=1).isoformat(), today.isoformat()
    return None, None


# ---------------------------------------------------------------- Dashboard
@app.route("/")
def dashboard():
    preset = request.args.get("preset", "This Month")
    if preset == "Custom":
        start = request.args.get("start") or today_str()
        end = request.args.get("end") or today_str()
    else:
        start, end = preset_range(preset)
    kpis = dashboard_kpis(start, end)
    return render_template(
        "dashboard.html",
        kpis=kpis,
        preset=preset,
        presets=DATE_PRESETS,
        start=start,
        end=end,
    )


# ---------------------------------------------------------------- Product image storage
def upload_product_image(upload):
    if not upload or not upload.filename:
        return None
    filename = upload.filename.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    ext = os.path.splitext(filename)[1].lower()
    allowed = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}
    if ext not in allowed:
        raise ValueError("Use a JPG, PNG, or WEBP image.")
    data = upload.read()
    if not data or len(data) > 5 * 1024 * 1024:
        raise ValueError("Image must be smaller than 5 MB.")
    project_url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    service_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    if not project_url or not service_key:
        raise ValueError("Image upload is not configured. Add SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY to the local .env file.")
    object_name = uuid.uuid4().hex + ext
    endpoint = project_url + "/storage/v1/object/product-images/" + object_name
    req = urllib.request.Request(
        endpoint, data=data, method="POST",
        headers={
            "Authorization": "Bearer " + service_key,
            "apikey": service_key,
            "Content-Type": allowed[ext],
            "x-upsert": "false",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            if response.status not in (200, 201):
                raise ValueError("Supabase Storage rejected the image.")
    except urllib.error.HTTPError as exc:
        detail = exc.read(500).decode("utf-8", "replace")
        raise ValueError("Supabase image upload failed: " + detail)
    return project_url + "/storage/v1/object/public/product-images/" + object_name


# ---------------------------------------------------------------- Products
@app.route("/products")
def products_list():
    return render_template("products.html", products=all_products_with_stock())


@app.route("/products/add", methods=["GET", "POST"])
@app.route("/products/<int:pid>/edit", methods=["GET", "POST"])
def product_form(pid=None):
    conn = get_conn()
    product = conn.execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone() if pid else None
    if request.method == "POST":
        try:
            uploaded_image_url = upload_product_image(request.files.get("image_file"))
        except ValueError as exc:
            conn.close()
            flash(str(exc))
            return redirect(url_for("product_form", pid=pid) if pid else url_for("product_form"))
        data = (
            request.form["name"].strip(),
            request.form.get("category"),
            request.form.get("supplier_id") or None,
            float(request.form.get("selling_price") or 0),
            float(request.form.get("opening_stock") or 0),
            float(request.form.get("opening_stock_cost") or 0),
            float(request.form.get("reorder_level") or 0),
            request.form.get("status", "Active"),
            request.form.get("website_category") or None,
            uploaded_image_url or request.form.get("image_url", "").strip() or None,
            request.form.get("website_description", "").strip(),
            request.form.get("is_new_arrival") == "on",
            request.form.get("is_featured") == "on",
            request.form.get("website_visible") == "on",
        )
        if pid:
            conn.execute(
                """UPDATE products SET name=?,category=?,supplier_id=?,selling_price=?,
                   opening_stock=?,opening_stock_cost=?,reorder_level=?,status=?,
                   website_category=?,image_url=?,website_description=?,is_new_arrival=?,
                   is_featured=?,website_visible=? WHERE id=?""",
                data + (pid,),
            )
        else:
            conn.execute(
                """INSERT INTO products (name,category,supplier_id,selling_price,opening_stock,
                   opening_stock_cost,reorder_level,status,website_category,image_url,
                   website_description,is_new_arrival,is_featured,website_visible)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                data,
            )
        conn.commit()
        conn.close()
        flash("Product saved. Website visibility and sections updated.")
        return redirect(url_for("products_list"))
    suppliers = conn.execute("SELECT * FROM suppliers ORDER BY name").fetchall()
    conn.close()
    return render_template(
        "product_form.html",
        product=product,
        suppliers=suppliers,
        categories=get_list("categories"),
        website_categories=["Necklaces", "Earrings", "Rings", "Bracelets", "Sets"],
    )


@app.route("/products/<int:pid>/delete", methods=["POST"])
def product_delete(pid):
    conn = get_conn()
    conn.execute("DELETE FROM products WHERE id=?", (pid,))
    conn.commit()
    conn.close()
    flash("Product deleted.")
    return redirect(url_for("products_list"))


# ---------------------------------------------------------------- Suppliers
@app.route("/suppliers")
def suppliers_list():
    conn = get_conn()
    suppliers = conn.execute("SELECT * FROM suppliers ORDER BY name").fetchall()
    out = []
    for s in suppliers:
        totals = conn.execute(
            "SELECT COALESCE(SUM(quantity*unit_cost),0) total, COALESCE(SUM(amount_paid),0) paid, COUNT(*) n FROM purchases WHERE supplier_id=?",
            (s["id"],),
        ).fetchone()
        out.append({
            **dict(s),
            "total_purchases": round(totals["total"], 2),
            "amount_paid": round(totals["paid"], 2),
            "amount_due": round(totals["total"] - totals["paid"], 2),
            "num_purchases": totals["n"],
        })
    conn.close()
    return render_template("suppliers.html", suppliers=out)


@app.route("/suppliers/add", methods=["GET", "POST"])
@app.route("/suppliers/<int:sid>/edit", methods=["GET", "POST"])
def supplier_form(sid=None):
    conn = get_conn()
    supplier = conn.execute("SELECT * FROM suppliers WHERE id=?", (sid,)).fetchone() if sid else None
    if request.method == "POST":
        data = (request.form["name"], request.form.get("phone"), request.form.get("address"), request.form.get("notes"))
        if sid:
            conn.execute("UPDATE suppliers SET name=?,phone=?,address=?,notes=? WHERE id=?", data + (sid,))
        else:
            conn.execute("INSERT INTO suppliers (name,phone,address,notes) VALUES (?,?,?,?)", data)
        conn.commit()
        conn.close()
        flash("Supplier saved.")
        return redirect(url_for("suppliers_list"))
    conn.close()
    return render_template("supplier_form.html", supplier=supplier)


@app.route("/suppliers/<int:sid>/delete", methods=["POST"])
def supplier_delete(sid):
    conn = get_conn()
    conn.execute("DELETE FROM suppliers WHERE id=?", (sid,))
    conn.commit()
    conn.close()
    return redirect(url_for("suppliers_list"))


# ---------------------------------------------------------------- Purchases
@app.route("/purchases")
def purchases_list():
    conn = get_conn()
    rows = conn.execute(
        """SELECT p.*, pr.name as product_name, s.name as supplier_name
           FROM purchases p LEFT JOIN products pr ON pr.id=p.product_id
           LEFT JOIN suppliers s ON s.id=p.supplier_id ORDER BY date DESC, p.id DESC"""
    ).fetchall()
    conn.close()
    return render_template("purchases.html", purchases=rows)


@app.route("/purchases/add", methods=["GET", "POST"])
def purchase_form():
    conn = get_conn()
    if request.method == "POST":
        qty = float(request.form.get("quantity") or 0)
        cost = float(request.form.get("unit_cost") or 0)
        conn.execute(
            """INSERT INTO purchases (date,supplier_id,product_id,quantity,unit_cost,payment_status,amount_paid,notes)
               VALUES (?,?,?,?,?,?,?,?)""",
            (
                request.form["date"], request.form.get("supplier_id") or None,
                request.form.get("product_id") or None, qty, cost,
                request.form.get("payment_status"), float(request.form.get("amount_paid") or 0),
                request.form.get("notes"),
            ),
        )
        conn.commit()
        conn.close()
        flash("Purchase recorded — stock and cost updated automatically.")
        return redirect(url_for("purchases_list"))
    suppliers = conn.execute("SELECT * FROM suppliers ORDER BY name").fetchall()
    products = conn.execute("SELECT * FROM products ORDER BY name").fetchall()
    conn.close()
    return render_template(
        "purchase_form.html", suppliers=suppliers, products=products,
        payment_statuses=get_list("payment_status"), today=today_str(),
    )


@app.route("/purchases/<int:pid>/delete", methods=["POST"])
def purchase_delete(pid):
    conn = get_conn()
    conn.execute("DELETE FROM purchases WHERE id=?", (pid,))
    conn.commit()
    conn.close()
    return redirect(url_for("purchases_list"))


# ---------------------------------------------------------------- Orders
@app.route("/orders")
def orders_list():
    conn = get_conn()
    orders = conn.execute("SELECT * FROM orders ORDER BY date DESC, id DESC").fetchall()
    out = []
    for o in orders:
        t = order_totals(o["id"], conn=conn)
        out.append({**dict(o), **t})
    conn.close()
    return render_template("orders.html", orders=out)


@app.route("/orders/add", methods=["GET", "POST"])
@app.route("/orders/<int:oid>/edit", methods=["GET", "POST"])
def order_form(oid=None):
    conn = get_conn()
    order = conn.execute("SELECT * FROM orders WHERE id=?", (oid,)).fetchone() if oid else None
    if request.method == "POST":
        data = (
            request.form["date"], request.form.get("customer_name"), request.form.get("customer_phone"),
            request.form.get("address"), request.form.get("payment_method"), request.form.get("status"),
            request.form.get("shipping_company"), float(request.form.get("shipping_cost") or 0),
            float(request.form.get("customer_shipping_charge") or 0), float(request.form.get("discount") or 0),
            float(request.form.get("gift_cost") or 0), float(request.form.get("packaging_cost") or 0),
            float(request.form.get("amount_collected") or 0), request.form.get("settlement_date") or None,
            request.form.get("settlement_status"), request.form.get("notes"),
        )
        if oid:
            conn.execute(
                """UPDATE orders SET date=?,customer_name=?,customer_phone=?,address=?,payment_method=?,
                   status=?,shipping_company=?,shipping_cost=?,customer_shipping_charge=?,discount=?,
                   gift_cost=?,packaging_cost=?,amount_collected=?,settlement_date=?,settlement_status=?,notes=?
                   WHERE id=?""",
                data + (oid,),
            )
            new_id = oid
        else:
            cur = conn.execute(
                """INSERT INTO orders (date,customer_name,customer_phone,address,payment_method,status,
                   shipping_company,shipping_cost,customer_shipping_charge,discount,gift_cost,packaging_cost,
                   amount_collected,settlement_date,settlement_status,notes)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) RETURNING id""",
                data,
            )
            new_id = cur.fetchone()[0]
        conn.commit()
        conn.close()
        flash("Order saved. Now add the products sold below.")
        return redirect(url_for("order_view", oid=new_id))
    products = conn.execute("SELECT * FROM products ORDER BY name").fetchall()
    conn.close()
    return render_template(
        "order_form.html", order=order,
        payment_methods=get_list("payment_methods"), statuses=get_list("order_statuses"),
        shipping_companies=get_list("shipping_companies"), settlement_statuses=get_list("settlement_status"),
        today=today_str(),
    )


@app.route("/orders/<int:oid>")
def order_view(oid):
    conn = get_conn()
    order = conn.execute("SELECT * FROM orders WHERE id=?", (oid,)).fetchone()
    items = conn.execute(
        """SELECT oi.*, p.name as product_name FROM order_items oi
           LEFT JOIN products p ON p.id=oi.product_id WHERE order_id=?""",
        (oid,),
    ).fetchall()
    products = conn.execute("SELECT * FROM products ORDER BY name").fetchall()
    totals = order_totals(oid, conn=conn)
    conn.close()
    return render_template("order_view.html", order=order, items=items, products=products, totals=totals)


@app.route("/orders/<int:oid>/items/add", methods=["POST"])
def order_item_add(oid):
    conn = get_conn()
    product_id = int(request.form["product_id"])
    qty = float(request.form.get("quantity") or 0)
    info = product_costing(product_id, conn=conn)
    prod = info["product"]
    conn.execute(
        "INSERT INTO order_items (order_id,product_id,quantity,selling_price,unit_cost) VALUES (?,?,?,?,?)",
        (oid, product_id, qty, prod["selling_price"], info["wtd_avg_cost"]),
    )
    conn.commit()
    conn.close()
    return redirect(url_for("order_view", oid=oid))


@app.route("/orders/<int:oid>/items/<int:iid>/delete", methods=["POST"])
def order_item_delete(oid, iid):
    conn = get_conn()
    conn.execute("DELETE FROM order_items WHERE id=?", (iid,))
    conn.commit()
    conn.close()
    return redirect(url_for("order_view", oid=oid))


@app.route("/orders/<int:oid>/delete", methods=["POST"])
def order_delete(oid):
    conn = get_conn()
    conn.execute("DELETE FROM orders WHERE id=?", (oid,))
    conn.commit()
    conn.close()
    return redirect(url_for("orders_list"))


# ---------------------------------------------------------------- COD Tracking
@app.route("/cod")
def cod_tracking():
    conn = get_conn()
    orders = conn.execute("SELECT * FROM orders WHERE payment_method='COD' ORDER BY date DESC").fetchall()
    out = []
    for o in orders:
        t = order_totals(o["id"], conn=conn)
        out.append({**dict(o), **t})
    conn.close()
    return render_template("cod.html", orders=out)


# ---------------------------------------------------------------- Expenses
@app.route("/expenses")
def expenses_list():
    conn = get_conn()
    rows = conn.execute("SELECT * FROM expenses ORDER BY date DESC, id DESC").fetchall()
    conn.close()
    return render_template("expenses.html", expenses=rows)


@app.route("/expenses/add", methods=["GET", "POST"])
def expense_form():
    conn = get_conn()
    if request.method == "POST":
        conn.execute(
            """INSERT INTO expenses (date,category,description,amount,payment_method,related_order_id,notes)
               VALUES (?,?,?,?,?,?,?)""",
            (
                request.form["date"], request.form.get("category"), request.form.get("description"),
                float(request.form.get("amount") or 0), request.form.get("payment_method"),
                request.form.get("related_order_id") or None, request.form.get("notes"),
            ),
        )
        conn.commit()
        conn.close()
        flash("Expense recorded.")
        return redirect(url_for("expenses_list"))
    conn.close()
    return render_template(
        "expense_form.html", categories=get_list("expense_categories"),
        payment_methods=get_list("payment_methods"), today=today_str(),
    )


@app.route("/expenses/<int:eid>/delete", methods=["POST"])
def expense_delete(eid):
    conn = get_conn()
    conn.execute("DELETE FROM expenses WHERE id=?", (eid,))
    conn.commit()
    conn.close()
    return redirect(url_for("expenses_list"))


# ---------------------------------------------------------------- Returns
@app.route("/returns")
def returns_list():
    conn = get_conn()
    rows = conn.execute(
        """SELECT r.*, p.name as product_name FROM returns r
           LEFT JOIN products p ON p.id=r.product_id ORDER BY date DESC, r.id DESC"""
    ).fetchall()
    conn.close()
    return render_template("returns.html", returns=rows)


@app.route("/returns/add", methods=["GET", "POST"])
def return_form():
    conn = get_conn()
    if request.method == "POST":
        conn.execute(
            """INSERT INTO returns (date,order_id,product_id,quantity,reason,refund_amount,restocked,condition,notes)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            (
                request.form["date"], request.form.get("order_id") or None, request.form.get("product_id"),
                float(request.form.get("quantity") or 0), request.form.get("reason"),
                float(request.form.get("refund_amount") or 0), request.form.get("restocked", "No"),
                request.form.get("condition"), request.form.get("notes"),
            ),
        )
        conn.commit()
        conn.close()
        flash("Return recorded.")
        return redirect(url_for("returns_list"))
    products = conn.execute("SELECT * FROM products ORDER BY name").fetchall()
    conn.close()
    return render_template(
        "return_form.html", products=products, reasons=get_list("return_reasons"), today=today_str(),
    )


# ---------------------------------------------------------------- Stock Adjustments
@app.route("/adjustments", methods=["GET", "POST"])
def adjustments():
    conn = get_conn()
    if request.method == "POST":
        atype = request.form["type"]
        qty = float(request.form.get("quantity") or 0)
        qty_in = qty if atype in ("Adjustment", "Gift Return") else 0
        qty_out = qty if atype in ("Damage", "Gift") else 0
        conn.execute(
            "INSERT INTO stock_adjustments (date,product_id,type,qty_in,qty_out,notes) VALUES (?,?,?,?,?,?)",
            (request.form["date"], request.form["product_id"], atype, qty_in, qty_out, request.form.get("notes")),
        )
        conn.commit()
        flash("Stock adjustment recorded.")
    rows = conn.execute(
        """SELECT sa.*, p.name as product_name FROM stock_adjustments sa
           LEFT JOIN products p ON p.id=sa.product_id ORDER BY date DESC, sa.id DESC"""
    ).fetchall()
    products = conn.execute("SELECT * FROM products ORDER BY name").fetchall()
    conn.close()
    return render_template(
        "adjustments.html", rows=rows, products=products,
        types=get_list("adjustment_types"), today=today_str(),
    )


# ---------------------------------------------------------------- Capital
@app.route("/capital", methods=["GET", "POST"])
def capital():
    conn = get_conn()
    if request.method == "POST":
        conn.execute(
            "INSERT INTO capital (date,type,amount,notes) VALUES (?,?,?,?)",
            (request.form["date"], request.form["type"], float(request.form.get("amount") or 0), request.form.get("notes")),
        )
        conn.commit()
        flash("Capital transaction recorded.")
    rows = conn.execute("SELECT * FROM capital ORDER BY date DESC, id DESC").fetchall()
    conn.close()
    return render_template("capital.html", rows=rows, today=today_str())


# ---------------------------------------------------------------- Reports
@app.route("/reports")
def reports():
    conn = get_conn()
    orders = conn.execute("SELECT * FROM orders").fetchall()
    monthly = {}
    for o in orders:
        month = (o["date"] or "")[:7]
        if not month:
            continue
        m = monthly.setdefault(month, {"revenue": 0, "cogs": 0, "gross_profit": 0, "net_profit": 0, "orders": 0})
        if o["status"] == "Delivered":
            t = order_totals(o["id"], conn=conn)
            m["revenue"] += t["total_order_revenue"]
            m["cogs"] += t["total_cogs"]
            m["gross_profit"] += t["gross_profit"]
            m["net_profit"] += t["net_profit"]
            m["orders"] += 1
    expenses = conn.execute("SELECT date, amount FROM expenses").fetchall()
    for e in expenses:
        month = (e["date"] or "")[:7]
        if month in monthly:
            monthly[month]["net_profit"] -= e["amount"] or 0
    conn.close()
    rows = [{"month": k, **v} for k, v in sorted(monthly.items(), reverse=True)]
    for r in rows:
        for k in ("revenue", "cogs", "gross_profit", "net_profit"):
            r[k] = round(r[k], 2)
    return render_template("reports.html", rows=rows)


# ---------------------------------------------------------------- Settings
@app.route("/settings", methods=["GET", "POST"])
def settings():
    conn = get_conn()
    if request.method == "POST":
        list_name = request.form["list_name"]
        value = request.form["value"].strip()
        if value:
            conn.execute("INSERT INTO settings_lists (list_name, value) VALUES (?,?) ON CONFLICT (list_name, value) DO NOTHING", (list_name, value))
            conn.commit()
    lists = {name: get_list(name) for name in DEFAULT_LISTS}
    conn.close()
    return render_template("settings.html", lists=lists)


@app.route("/settings/<list_name>/<value>/delete", methods=["POST"])
def settings_delete(list_name, value):
    conn = get_conn()
    conn.execute("DELETE FROM settings_lists WHERE list_name=? AND value=?", (list_name, value))
    conn.commit()
    conn.close()
    return redirect(url_for("settings"))



# ---------------------------------------------------------------- Local GitHub Updates
@app.route("/updates", methods=["GET", "POST"])
def updates():
    if request.method == "POST":
        try:
            result = pull_updates()
            if result.get("updated"):
                flash("Updates pulled successfully. Restart JUWAIRIA Accessories Manager to load the new Python code.")
            else:
                flash("Your local app is already up to date.")
        except Exception as exc:
            flash("Update failed: " + str(exc))
        return redirect(url_for("updates"))
    status = get_update_status()
    return render_template("updates.html", status=status)


# ---------------------------------------------------------------- Backup / Export
@app.route("/backup/now", methods=["POST"])
def backup_now():
    backup_db()
    flash("Backup created in the /backups folder.")
    return redirect(request.referrer or url_for("dashboard"))


@app.route("/export/<table>")
def export_csv(table):
    allowed = {
        "products": "SELECT * FROM products",
        "suppliers": "SELECT * FROM suppliers",
        "purchases": "SELECT * FROM purchases",
        "orders": "SELECT * FROM orders",
        "order_items": "SELECT * FROM order_items",
        "expenses": "SELECT * FROM expenses",
        "returns": "SELECT * FROM returns",
    }
    if table not in allowed:
        return "Unknown table", 404
    conn = get_conn()
    rows = conn.execute(allowed[table]).fetchall()
    conn.close()
    output = io.StringIO()
    if rows:
        writer = csv.DictWriter(output, fieldnames=rows[0].keys())
        writer.writeheader()
        for r in rows:
            writer.writerow(dict(r))
    mem = io.BytesIO(output.getvalue().encode("utf-8"))
    return send_file(mem, mimetype="text/csv", as_attachment=True, download_name=f"{table}.csv")


def get_local_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
    except Exception:
        ip = "127.0.0.1"
    finally:
        s.close()
    return ip


@app.context_processor
def inject_globals():
    return {"local_ip": get_local_ip}


if __name__ == "__main__":
    init_db()
    backup_db()
    print("=" * 60)
    print(" JUWAIRIA Accessories Manager is running locally")
    print(" Open: http://127.0.0.1:5000")
    print(" This server is restricted to this PC.")
    print("=" * 60)
    app.run(host="127.0.0.1", port=5000, debug=False)
