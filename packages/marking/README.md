# siliconie-marking

Paper exams marked question by question: for schools, colleges, exam boards and professional bodies.

- **An exam** is its examiner's own: nobody else in the place sees it, admins included. It has its questions, each
  numbered as the exam numbers them ("1", "2(b)", "IV") with its most marks, how it's marked (criteria with marks),
  the expected answer and guidance.
- **Candidates** are listed by the exam number the school gives them, kept exactly as given.
- **Scripts:** each booklet's marks per question, typed by hand or read from a scan by a reader another package
  plugs in (an OCR service, an AI vision model), which says how sure it is. A reader only reads; it never decides.
  Where `ai` is installed, **Read by AI** (`ai.read`) sends the scan, a JPEG or PNG under 5 MB kept by `storage`, to
  the place's AI provider, with the same switches, agreement and limits as any AI help.
- **Review:** anything doubtful goes to the exam's review queue: a mark the reader was less sure of than the place
  allows (`marking.sure_enough`, 90 % by default), a mark above the question's most or missing, a total written on
  the script that doesn't add up, an exam number nobody has. A person settles each; then the marks can be made
  final, and don't change after.
- **Results:** final marks per candidate with a percentage, each question's mean, who has no final script yet, and
  how many scripts wait for review.
- **The bin:** an exam or a script removed stays in the bin for 7 days, restorable, then is gone for good.
- **Oversight:** whoever oversees marking sees how many exams, scripts and final scripts each examiner has, never the
  marks.
- **Sending marks on** (`marking.send`): final scripts' totals go to a destination another package plugs in, such
  as a `gradebook` assessment, scaled to what it's out of. Candidates match students by registration number (or
  exam number); anyone who matches nobody is listed, not guessed. The examiner must teach that subject in that
  class, and the assessment mustn't be published yet.

Roles: **Examiner**, **Oversees marking**; owners and managers do both.
