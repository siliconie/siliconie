"""English texts for games' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_game": _("There is no such game here."),
    "no_such_game_run": _("There is no such game run here."),
    "game_has_no_questions": _("Add questions or a pool to this game first."),
    "game_has_runs": _("People have played that game. Close it instead."),
    "no_plays_left": _("You have played this game as many times as it allows."),
    "run_over": _("This game run is over. Start a new one."),
    "not_the_current_question": _("Answer the question in play."),
}

FIELD_MESSAGES = {
    "no_such_question_here": _("Some of those questions are not here."),
    "written_not_in_games": _("Written answers can't be marked in a game; use them in a quiz."),
    "no_such_pool_here": _("There is no such question pool here."),
}
