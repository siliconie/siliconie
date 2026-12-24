# siliconie-academics

The shape of a place that teaches: years and terms, programmes and their stages, subjects and the curriculum that
says which subjects each stage takes, classes, and who teaches what.

- **Years and terms.** A term lies inside its year, terms of a year never overlap, and nor do years. A year opens
  before its terms and closes after them; a closed one can be reopened. `academics.current(place, day)` gives the
  open year and term that hold a day.
- **Programmes and stages.** A programme (O-Level, Diploma in Nursing) runs over stages whose name the place picks:
  Form 1 to Form 4, Year 1 to Year 3.
- **Curriculum.** Each stage lists its subjects: required or optional, with credits and prerequisites if the place
  counts them.
- **Classes.** A class is a group of one stage in a year or term (Form 1 A), with a class teacher, a room and a
  capacity. It takes every subject its stage lists; a subject's teacher is set per class. Where the place does not
  keep to the curriculum (`academics.keep_to_curriculum`), a class may take any subject.
- **Teachers** see the classes they lead and the subjects they teach (`academics.mine`), and are told when they are
  given one, where notifications is installed.

Packages built on it (enrolment, registers, gradebook) read it through `siliconie.academics.interface.api`, and
say through the `academics.uses` contract which years, classes and subjects they still hold, so those are not
removed from under them.
