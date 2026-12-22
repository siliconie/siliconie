# siliconie-authority

The Siliconie Framework authority package. It answers the kernel's question "may this actor use this permission
here, on this record?" and decides which features a container is entitled to.

- **Roles.** Platform roles are built from the roles every installed package suggests; containers can define
  their own. A role lists permissions, or covers every container permission (`owner`).
- **Assignments.** A person holds a role in a container, for good or for a time. Roles reach down the container
  tree to the next isolation boundary; only platform staff roles cross boundaries, and each crossing is audited.
- **Membership.** Roles follow container membership: joining grants the container's default roles, leaving or
  removal revokes them. A container always keeps an owner.
- **Roles given by other packages.** `api.give_role(ctx, person, container, code, origin=...)` gives a member a role
  as the caller, with the same checks as by hand (nobody gives a role above their own), and returns the assignment;
  `api.end_role(ctx, assignment)` revokes it. Employment uses them so a position's roles follow whoever holds it.
- **Ownership as a relationship.** Packages declare, with the kernel's `Relation`, what owning or collaborating
  on a record grants. Authority records who owns what.
- **Entitlements.** Feature keys per container, checked only where `authority.entitlements.enforced` is on.

Install it after `siliconie-container`, then run:

    manage.py migrate
    manage.py siliconie_authority_install
    manage.py siliconie_authority_grant <person id> super_admin

Licensed under Apache-2.0.
