# Use a single available-stock balance

StockPilot models one product quantity as **Available stock**: the amount available for new orders, not physical on-hand stock. Placing an order decreases this quantity immediately; cancelling a placed order restores it, while fulfillment does not change it again. We choose this simpler model over tracking physical on-hand and reserved quantities separately to keep the capstone focused, accepting that physical counts and reservations are not represented independently.
