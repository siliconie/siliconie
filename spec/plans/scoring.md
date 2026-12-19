# Scoring

Several people score several entries on the same criteria, and the server ranks them. The third of the small packages
tenders will be built on; also for hiring, supplier reviews, grants and competitions.

## What the old code did, and what changes

- A criterion nobody had scored counted as 0, so a bid could lose because somebody forgot. Here a sheet cannot close
  while a score is missing.
- Equal totals were put in order by the bid's id, which is chance. Here they share the rank and say so, unless the
  sheet names a criterion that breaks ties.
- Scores could be changed after the ranking, and evaluators could see prices and each other's scores. Here an open
  sheet shows nobody anyone else's scores, or the measured values; once it is closed nothing changes. Staff see values
  put in while it is a draft, so a tender gives its prices last, just before closing.
- The lowest price was taken over all bids. Here it is taken over those that passed, so a bid that failed cannot pull
  everyone else's price points down.
- Sums used floating point. Here each part is rounded to 2 places and the total is the sum of the parts, so anyone can
  check a ranking with a calculator.

## What it keeps

- **Sheet**: a title, criteria and how many people must score. It is a draft, then open, then closed (or cancelled).
- **Criterion**: a weight; all weights add up to 100. It is `scored` by people out of a maximum, or measured: `lowest`
  (a price) or `highest` (years of experience) is best. A scored one may have a pass mark.
- **Entry**: what is scored, with its measured values. It can be excluded, saying why.
- **Scorer**: one person and their scores. They hand everything in at once, and may step aside, saying why (they know a
  bidder, say).
- **Result**: kept on the sheet when it closes.

## The sums

    scored     weight x (average of the scorers / maximum)
    lowest     weight x (lowest value of those that passed / value)
    highest    weight x (value / highest value of those that passed)
    total      the sum of the parts, each rounded to 2 places

An entry passes when every pass mark is met, and when its scored parts reach the sheet's own pass mark (a percentage of
the scored weights), if there is one. Entries that do not pass are listed without a rank.

## Who does what

`scoring.manage` writes sheets, `scoring.score` scores where one is named, `scoring.read` follows progress and sees
closed sheets. A sheet another package made (for a tender) is changed only by that package, through
`siliconie.scoring.interface.api`.

## Later

- Keeping sets of criteria to use again; reminders to scorers; a meeting to settle scores that are far apart (the
  result already shows the spread).
