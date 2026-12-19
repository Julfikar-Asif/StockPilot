# StockPilot

StockPilot helps a small retailer manage products, stock, and orders while giving managers a clear view of items that need replenishment.

## Language

**Reorder level**:
The product-specific **Available stock** quantity at or below which replenishment is needed.

**Available stock**:
The quantity of a product that may be committed to new **Orders**; placing an order reduces it, and cancelling a placed order restores it.

**Low-stock product**:
A product whose **Available stock** is less than or equal to its **Reorder level**.

**Inventory summary**:
A manager-facing overview of current **Low-stock products** and their **Available stock**.

## Catalog

**Product**:
A catalog entry for a retail item, identified by SKU and name and associated with a price and **Reorder level**.

**Active product**:
A **Product** available for new **Orders**.

## People

**Manager**:
A user who maintains the product catalog and available stock, reviews stock movements, and fulfills or cancels orders.

**Staff**:
A user who reads the active catalog and available stock and creates and views their own orders.

## Stock movements

**Stock movement**:
An immutable record of a change to **Available stock**, including its quantity change, reason, time, and responsible user.

**Stock receipt**:
An increase in **Available stock** when a manager records newly received products.

**Stock adjustment**:
A manager-recorded signed correction to **Available stock**, with a reason.

**Reservation**:
A decrease in **Available stock** when a **Placed order** commits quantities before fulfillment.

**Release**:
An increase in **Available stock** when a **Cancelled order** returns its reserved quantities.

## Orders

**Order**:
A staff-created request for one or more products and quantities, with each product's price captured at placement.

**Order item**:
A product and quantity in an **Order**, preserving the product's SKU, name, and price as they were at placement.

**Placed order**:
An **Order** accepted for processing whose quantities have been committed against **Available stock**, but which is not yet fulfilled or cancelled.

**Fulfilled order**:
A **Placed order** completed by a manager without a further change to **Available stock**.

**Cancelled order**:
A **Placed order** cancelled in full before fulfillment, restoring its committed quantities through a **Release** once.
