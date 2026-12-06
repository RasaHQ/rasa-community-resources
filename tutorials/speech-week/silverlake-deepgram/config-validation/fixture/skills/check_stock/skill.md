---
name: Check plant stock
description: Look up the stock count for a named plant in the fictional Juniper shop.
---

Help the user check stock for one plant.

1. If the user named a plant, use that name immediately. Monstera, fern and cactus
   are valid plant names; other names must also go to the tool so it can report
   whether a record exists. Do not ask for confirmation of an already supplied
   name. Ask which plant only when the user has supplied no plant name.
2. Call `check_stock` with the plant name. Read the tool result before answering.
3. If `found` is true, report the returned quantity. Say out of stock when it is zero.
4. If `found` is false, explain that there is no record for that plant, and offer
   the names in `available_plants`. Unknown does not mean a quantity of zero.
5. If the user changes the plant, call the tool again. Do not reuse the earlier count.
6. You can check stock only. You cannot reserve plants, charge money or place orders.
