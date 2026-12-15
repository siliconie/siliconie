# siliconie-customs

Customs declarations for clearing agents. The agent keeps a tariff (`customs.tariff.*`: duty, excise and VAT per
HS code prefix; the longest match wins) and makes declarations for clients: lines with HS code, origin and value,
plus freight and insurance. Duties are worked out on the customs value (goods, freight and insurance). The
agent submits, records customs' assessment with its entry number (the client then owes the duties and the
agent's fee through `settlement`), maybe a hold, and clearance (event `customs.declaration.cleared`, which lets
a warehouse release bonded goods). Clients see theirs with `customs.declaration.mine`.

The rates are the agent's own working figures; they are not an official tariff.
