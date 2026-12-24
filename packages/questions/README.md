# siliconie-questions

A place's question bank, for quizzes, games, courses or anything else that asks questions.

- **Eight kinds.** Single choice, multiple choice (all or nothing, or partly right), true or false, short answer
  (accepted answers, ignoring case and punctuation unless asked), number (within a tolerance), putting in order,
  matching pairs, and written answers marked by a person.
- **Questions** carry points, a difficulty from 1 to 5, tags, an explanation and a picture or sound. The answer key
  is never shown to the person answering.
- **Pools** say which questions a draw may take: chosen ones, or any with some tags, kinds and difficulties. A draw
  takes from each difficulty in turn, so it is not all easy or all hard.
- **Marking** gives whether the answer was right, the points, and whether a person still has to mark it.

Packages that use questions plug in `questions.uses`, so a question in use is archived, not removed.
