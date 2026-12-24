# siliconie-achievements

XP, levels, streaks and badges for any place.

- **XP.** Any package gives XP for something done, once per key, so nothing counts twice. Where `quizzes` is
  installed, a finished quiz earns XP by its score (`achievements.quiz_xp`) and counts `quiz.passed`.
- **Levels** come from XP thresholds the place sets (`achievements.levels`).
- **Streaks** count days in a row with something done, in the place's time zone.
- **Badges** are given by hand or earned by a rule: enough XP, a level, a streak, or a number of some kind of thing
  done. People are told when they earn one or reach a new level.
- **Leaderboard** of the most XP, which members see if the place wants.

XP is never money or points; points to spend are in `rewards`.
