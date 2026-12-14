"""All the automatic calculations: weighted-average cost, stock levels,
order profit, dashboard KPIs. Nothing here needs to be typed by hand —
it is recalculated live from the tables every time a page loads."""

from db import get_conn


def product_costing(product_id, conn=None):
    """Weighted-average unit cost + current stock for one product."""
    own = conn is None
    conn = conn or get_conn()
    p = conn.execute("SELECT * FROM products WHERE id=?", (product_id,)).fetchone()
    if not p:
        if own:
            conn.close()
        return None

    total_purchased = conn.execute(
        "SELECT COALESCE(SUM(quantity),0) q, COALESCE(SUM(quantity*unit_cost),0) c FROM purchases WHERE product_id=?",
        (product_id,),
    ).fetchone()
    purch_qty, purch_cost = total_purchased["q"], total_purchased["c"]

    denom = (p["opening_stock"] or 0) + purch_qty
    numer = (p["opening_stock"] or 0) * (p["opening_stock_cost"] or 0) + purch_cost
    wtd_avg_cost = (numer / denom) if denom else (p["opening_stock_cost"] or 0)

    total_sold = conn.execute(
        """SELECT COALESCE(SUM(oi.quantity),0) q FROM order_items oi
           JOIN orders o ON o.id = oi.order_id
           WHERE oi.product_id=? AND o.status='Delivered'""",
        (product_id,),
    ).fetchone()["q"]

    total_returned = conn.execute(
        "SELECT COALESCE(SUM(quantity),0) q FROM returns WHERE product_id=? AND restocked='Yes'",
        (product_id,),
    ).fetchone()["q"]

    adj = conn.execute(
        "SELECT COALESCE(SUM(qty_in),0) qi, COALESCE(SUM(qty_out),0) qo FROM stock_adjustments WHERE product_id=?",
        (product_id,),
    ).fetchone()

    # public.products.stock is the single live stock source shared with storefront checkout.
    current_stock = p["stock"] if p["stock"] is not None else 0

    if own:
        conn.close()
    return {
        "product": p,
        "wtd_avg_cost": round(wtd_avg_cost, 2),
        "current_stock": current_stock,
        "total_purchased": purch_qty,
        "total_sold": total_sold,
        "inventory_value": round(current_stock * wtd_avg_cost, 2),
    }


def all_products_with_stock():
    conn = get_conn()
    products = conn.execute("SELECT * FROM products ORDER BY name").fetchall()
    out = []
    for p in products:
        info = product_costing(p["id"], conn=conn)
        margin = 0
        if p["selling_price"]:
            margin = round((p["selling_price"] - info["wtd_avg_cost"]) / p["selling_price"] * 100, 1)
        stock_status = "OUT OF STOCK" if info["current_stock"] <= 0 else (
            "LOW STOCK" if info["current_stock"] <= (p["reorder_level"] or 0) else "In Stock"
        )
        out.append({**dict(p), **info, "margin_pct": margin, "stock_status": stock_status})
    conn.close()
    return out


def order_totals(order_id, conn=None):
    own = conn is None
    conn = conn or get_conn()
    o = conn.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
    items = conn.execute("SELECT * FROM order_items WHERE order_id=?", (order_id,)).fetchall()

    product_revenue = sum((i["quantity"] or 0) * (i["selling_price"] or 0) for i in items)
    total_cogs = sum((i["quantity"] or 0) * (i["unit_cost"] or 0) for i in items)
    net_revenue = product_revenue - (o["discount"] or 0)
    gross_profit = net_revenue - total_cogs
    net_profit = (
        gross_profit
        + ((o["customer_shipping_charge"] or 0) - (o["shipping_cost"] or 0))
        - (o["gift_cost"] or 0)
        - (o["packaging_cost"] or 0)
    )
    total_order_revenue = net_revenue + (o["customer_shipping_charge"] or 0)
    amount_pending = 0
    if o["payment_method"] == "COD":
        amount_pending = total_order_revenue - (o["amount_collected"] or 0)

    if own:
        conn.close()
    return {
        "product_revenue": round(product_revenue, 2),
        "total_cogs": round(total_cogs, 2),
        "gross_profit": round(gross_profit, 2),
        "net_profit": round(net_profit, 2),
        "total_order_revenue": round(total_order_revenue, 2),
        "amount_pending": round(amount_pending, 2),
        "item_count": len(items),
    }


def dashboard_kpis(start_date=None, end_date=None):
    conn = get_conn()
    date_filter = ""
    params = []
    if start_date and end_date:
        date_filter = " AND date(date) BETWEEN date(?) AND date(?) "
        params = [start_date, end_date]

    orders = conn.execute(
        f"SELECT * FROM orders WHERE 1=1 {date_filter}", params
    ).fetchall()

    total_sales = cogs = gross_profit = net_profit = 0
    delivered = pending = cancelled = returned = 0
    units_sold = 0
    for o in orders:
        t = order_totals(o["id"], conn=conn)
        if o["status"] == "Delivered":
            total_sales += t["total_order_revenue"]
            cogs += t["total_cogs"]
            gross_profit += t["gross_profit"]
            net_profit += t["net_profit"]
            units_sold += sum(
                (i["quantity"] or 0)
                for i in conn.execute("SELECT quantity FROM order_items WHERE order_id=?", (o["id"],))
            )
            delivered += 1
        elif o["status"] == "Cancelled":
            cancelled += 1
        elif o["status"] == "Returned":
            returned += 1
        else:
            pending += 1

    expenses_total = conn.execute(
        f"SELECT COALESCE(SUM(amount),0) s FROM expenses WHERE 1=1 {date_filter.replace('date', 'date')}",
        params,
    ).fetchone()["s"]
    net_profit_after_expenses = net_profit - expenses_total

    products = all_products_with_stock_conn(conn)
    inventory_value = sum(p["inventory_value"] for p in products)
    low_stock = [p for p in products if p["stock_status"] in ("LOW STOCK", "OUT OF STOCK")]

    pending_cod = conn.execute(
        "SELECT * FROM orders WHERE payment_method='COD' AND status='Delivered' AND settlement_status!='Collected'"
    ).fetchall()
    pending_cod_amount = sum(order_totals(o["id"], conn=conn)["amount_pending"] for o in pending_cod)

    cash_in = conn.execute(
        "SELECT COALESCE(SUM(amount_collected),0) s FROM orders WHERE payment_method!='COD' OR settlement_status='Collected'"
    ).fetchone()["s"]
    purchases_paid = conn.execute("SELECT COALESCE(SUM(amount_paid),0) s FROM purchases").fetchone()["s"]
    capital_in = conn.execute(
        "SELECT COALESCE(SUM(amount),0) s FROM capital WHERE type IN ('Initial Capital','Additional Capital')"
    ).fetchone()["s"]
    capital_out = conn.execute(
        "SELECT COALESCE(SUM(amount),0) s FROM capital WHERE type='Owner Withdrawal'"
    ).fetchone()["s"]
    all_expenses_paid = conn.execute("SELECT COALESCE(SUM(amount),0) s FROM expenses").fetchone()["s"]
    available_cash = capital_in - capital_out + cash_in - purchases_paid - all_expenses_paid

    total_capital = capital_in - capital_out

    conn.close()
    return {
        "total_sales": round(total_sales, 2),
        "cogs": round(cogs, 2),
        "gross_profit": round(gross_profit, 2),
        "expenses_total": round(expenses_total, 2),
        "net_profit": round(net_profit_after_expenses, 2),
        "inventory_value": round(inventory_value, 2),
        "available_cash": round(available_cash, 2),
        "pending_cod": round(pending_cod_amount, 2),
        "total_capital": round(total_capital, 2),
        "total_orders": len(orders),
        "delivered_orders": delivered,
        "pending_orders": pending,
        "cancelled_orders": cancelled,
        "returned_orders": returned,
        "units_sold": units_sold,
        "avg_order_value": round(total_sales / delivered, 2) if delivered else 0,
        "low_stock": low_stock,
        "pending_cod_orders": pending_cod,
    }


def all_products_with_stock_conn(conn):
    products = conn.execute("SELECT * FROM products ORDER BY name").fetchall()
    out = []
    for p in products:
        info = product_costing(p["id"], conn=conn)
        stock_status = "OUT OF STOCK" if info["current_stock"] <= 0 else (
            "LOW STOCK" if info["current_stock"] <= (p["reorder_level"] or 0) else "In Stock"
        )
        out.append({**dict(p), **info, "stock_status": stock_status})
    return out
