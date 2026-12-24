"""English texts for leagues' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_league": _("There is no such league here."),
    "no_such_league_entry": _("There is no such league entry here."),
    "no_such_match": _("There is no such match here."),
    "league_is_over": _("That league is settled or called off."),
    "league_has_entries": _("People have entered that league, so this can't change."),
    "league_not_a_draft": _("Only a draft league can be opened."),
    "league_needs_dates": _("Set when the league starts and ends first."),
    "league_needs_a_game": _("Choose the game this league is played on first."),
    "league_not_open": _("That league isn't open."),
    "league_not_ended": _("That league hasn't ended yet."),
    "league_started": _("That league has started."),
    "league_full": _("That league is full."),
    "entries_closed": _("Entries closed when the league started."),
    "paid_entry_unavailable": _("Paid entry isn't available here."),
    "ask_the_league_organiser": _("Ask the organiser to cancel a paid place."),
    "not_a_match_league": _("Matches are only for match leagues."),
    "no_such_league_member": _("That person is not a member here."),
}

FIELD_MESSAGES = {
    "invalid_league_kind": _("Choose game or matches."),
    "games_not_installed": _("Games are not available here."),
    "no_such_game_here": _("There is no such game here."),
    "ends_before_it_starts": _("It ends before it starts."),
    "needs_time_zone": _("Give the time with its time zone, such as 2026-12-22T09:00:00+03:00."),
    "prize_place_twice": _("Each place can have one prize."),
    "no_such_entrant": _("That entrant isn't in this league."),
    "same_entrant_twice": _("An entrant can't play themselves."),
}
