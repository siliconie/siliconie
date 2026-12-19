# siliconie-scoring

Several people score several entries on weighted criteria; the server ranks them.

- A **sheet** has criteria whose weights add up to 100: scored by people, or measured (the lowest price is best, say).
- **Scorers** work apart: an open sheet shows nobody anyone else's scores, or the measured values.
- **Closing** needs every score. It keeps the result, with averages, spreads, pass marks and shared ranks.

Staff use `scoring.sheet.*`, `scoring.entry.*` and `scoring.scorer.*`; scorers use `scoring.mine.*`. Other packages use
`siliconie.scoring.interface.api`, and only they can change the sheets they made.
