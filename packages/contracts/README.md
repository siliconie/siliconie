# siliconie-contracts

Work agreed with a contractor, changes to it, certificates for what is done, and what was paid.

- **Staff** use `contracts.contract.*`, `contracts.change.*`, `contracts.certificate.*` and `contracts.payment.*`. An
  accepted award from `siliconie-tender` starts a contract by itself; tender need not be installed.
- **Contractors** use `contracts.work.*` for their place or `contracts.mine.*` for themself: they accept contracts,
  agree to changes, and claim for work done.

Nobody types in what is due. The work is measured in `siliconie-boq` at the agreed rates, and one calculation takes off
retention, the advance, damages and what was certified before. See `spec/plans/contracts.md`.

Staff record what they paid, or pay online: where `siliconie-billing` is installed and the contractor's place can be paid
through it, `contracts.payment.online` pays the contractor's place and records it. A certificate's `online.methods` says
how, if at all.
