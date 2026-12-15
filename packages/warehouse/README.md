# siliconie-warehouse

Storage for others. A warehouse keeps locations (rack, floor, cold, bonded), receives goods for client places
(`warehouse.lot.receive`, maybe with a handling charge the client owes through `settlement`), moves and counts
them, and dispatches releases clients ask for (`warehouse.release.request`), which reserve the goods until then.
Goods received with a customs declaration not yet cleared stay in a bonded location, held, until customs says
`customs.declaration.cleared`. Every receipt, move, count, clearance and release is kept as a movement.
