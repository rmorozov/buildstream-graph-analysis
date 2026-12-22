# UX-2503: four wide elements of unequal length, all ready at once. Four share the host at first and one has it alone at
# the end, so no single `max-jobs` is right for the whole build.
kind: stack
depends:
- uneven-256.bst
- uneven-128.bst
- uneven-64.bst
- uneven-32.bst
