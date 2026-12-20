"""English texts for proposals' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_proposal": _("There is no such proposal."),
    "proposals_not_yours": _("Only the person who wrote this proposal can do that."),
    "proposals_finished": _("This proposal is already finished."),
    "proposals_not_sent": _("This proposal has not been sent yet."),
    "proposals_returned": _("Changes were asked for. The author sends it again first."),
    "proposals_already_sent": _("This was already sent, and nothing changed since."),
    "proposals_moved_on": _("The proposal changed since you opened it. Look again first."),
    "proposals_own_work": _("You worked on this proposal, so somebody else reviews it."),
    "proposals_not_signed_off": _("The people who must agree have not all agreed yet."),
    "proposals_not_your_branch": _("Propose from a branch you started."),
    "proposals_branch_taken": _("This branch already has a proposal in progress."),
}

FIELD_MESSAGES = {
    "proposals_same_branch": _("Choose two different branches."),
    "proposals_from_main": _("The main branch cannot be proposed. Start a branch from it."),
    "proposals_cannot_replace": _("Choose another proposal of this repository that was sent."),
}
