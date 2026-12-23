"""English texts for ballots' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_ballot": _("There is no such ballot here."),
    "ballot_not_draft": _("Only a draft ballot can be changed or opened."),
    "ballot_not_open": _("Voting is not open."),
    "ballot_closed": _("That ballot is closed."),
    "ballot_cancelled": _("That ballot was called off."),
    "not_a_voter": _("You may not vote in this ballot."),
    "already_voted": _("You voted already. A secret ballot paper cannot be changed."),
}

FIELD_MESSAGES = {
    "invalid_ballot_kind": _("Choose poll, vote or election."),
    "invalid_ballot_choice": _("Choose one or many."),
    "invalid_ballot_voters": _("Choose members or listed."),
    "invalid_ballot_status": _("Choose draft, scheduled, open, closed or cancelled."),
    "invalid_quorum": _("A quorum is a percentage from 0 to 100."),
    "two_options_at_least": _("Give at least two options."),
    "too_many_options": _("A ballot has at most 50 options."),
    "options_repeat": _("Two options have the same name."),
    "invalid_option": _("Each option needs a label."),
    "invalid_winners": _("Fewer options must win than there are."),
    "invalid_most": _("Voters can pick from one to as many options as there are."),
    "candidates_are_people": _("In an election each option is a person."),
    "candidate_not_a_member": _("A candidate must be a member here."),
    "voter_not_a_member": _("Everyone who votes must be a member here."),
    "too_many_voters": _("A ballot lists at most 10,000 voters."),
    "name_the_voters": _("Name who may vote."),
    "closes_before_it_opens": _("It closes before it opens."),
    "closing_passed": _("Its closing time has passed."),
    "no_such_option": _("That is not one of this ballot's options."),
    "choose_an_option": _("Choose an option."),
    "too_many_chosen": _("You chose more options than this ballot allows."),
}
