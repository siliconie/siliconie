# siliconie-marking

Paper exams marked question by question: for schools, colleges, exam boards and professional bodies.

- **An exam** is its examiner's own: nobody else in the place sees it, admins included. It has its questions, each
  numbered as the exam numbers them ("1", "2(b)", "IV") with its most marks, how it's marked (criteria with marks),
  the expected answer and guidance. It may have instructions for the whole scheme, and the school's pattern of
  registration numbers. `marking.scheme.read` reads a scheme from pictures or a Word file, for the examiner to check.
- **A scheme file without AI** (`marking.scheme.sort`): a PDF, Word, Excel, CSV or text file is put under the exam's
  questions from its own table or "Question 2(b)" headings. Nothing is guessed: `notes` say what didn't fit. A PDF needs
  `pdftotext` (poppler) on the server.
- **Candidates** are listed by the exam number the school gives them, kept exactly as given, and can be corrected. A
  list may be given `again`: whoever is there stays, and a missing name or registration number is filled in.
- **Handwritten exam numbers:** a number a reader got a little wrong ("CA-8ZS-002") finds its candidate ("CA-BCS-002")
  when the beginning is close enough and the candidate's own part agrees. If two could be meant, a person settles it. A
  number a person types must be somebody's. The reader is told how the exam's numbers look.
- **Scripts:** each booklet's marks per question, typed by hand or read from a scan by a reader another package
  plugs in (an OCR service, an AI vision model), which says how sure it is. A reader only reads; it never decides.
  Where `ai` is installed, **Read by AI** (`ai.read`) sends the scan, a JPEG or PNG under 5 MB kept by `storage`, to
  the place's AI provider, with the same switches, agreement and limits as any AI help.
- **Marks proposed:** a script may have up to 20 pages, and a marker (`marking.marker`; **Marked by AI**, `ai.mark`) proposes
  marks for the answers on them from the scheme, each with its reason. Nothing counts until the examiner agrees,
  with changes if any (`marking.script.decide`). Their own marks and comments are kept as they go
  (`marking.script.draft`), which also starts marking by hand, without AI.
- **An allowance:** a platform may plug in `marking.allowance`, asked before each script AI reads or marks and told
  after, such as to count them on a plan. Without one nothing is counted.
- **Review:** anything doubtful goes to the exam's review queue: a mark the reader was less sure of than the place
  allows (`marking.sure_enough`, 90 % by default), a mark above the question's most or missing, a total written on
  the script that doesn't add up, an exam number nobody has. A person settles each; then the marks can be made
  final, and don't change after.
- **Results:** marks per candidate, once the script is final or every mark was approved, with a percentage, each question's mean, who has no final script yet, and
  how many scripts wait for review. `marking.exam.finalise` makes every ready script final at once, and
  `marking.results.export` gives them as an Excel file, or with `short` as a
  register of registration number, name, exam number and total.
- **The bin:** an exam, a candidate or a script removed stays in the bin for 7 days, restorable, then is gone for good; `marking.forget` does not wait.
- **Oversight:** whoever oversees marking sees how many exams, scripts and final scripts each examiner has, never the
  marks.
- **Sending marks on** (`marking.send`): final scripts' totals go to a destination another package plugs in, such
  as a `gradebook` assessment, scaled to what it's out of. Candidates match students by registration number (or
  exam number); anyone who matches nobody is listed, not guessed. The examiner must teach that subject in that
  class, and the assessment mustn't be published yet.

Roles: **Examiner**, **Oversees marking**; owners and managers do both.
