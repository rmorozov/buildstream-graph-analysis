# UX-2183: a dropped TLS handshake to the nix cache fails the test that staged it

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** backlog overview 2026-12-14, main's push cells | **Serves:** R8 | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Flake:** tests/unit/test_a_samu_under_an_inherited_auth_is_an_escape_of_its_own.py

**Guard:** `tests/unit/test_a_dropped_handshake_is_read_again.py`

## Motivation

Two of main's push cells red on one `URLError: [SSL: UNEXPECTED_EOF_WHILE_READING]` from cache.nixos.org:
`17ddc049` test (3.12) in `test_a_samu_under_an_inherited_auth_is_an_escape_of_its_own.py`, and `b3e95b03` test (3.11)
at collection of `test_a_row_names_a_token_of_the_injected_pool.py`, which also failed xdist's collection check. Both go
through `tools/nix_closure.py:_read`, which reads once.

## Required Fix

`_read` tries a transient failure (URLError, connection, timeout, TLS, short read, 5xx) again, up to three attempts;
a 4xx and a `file:` URL are answers and read once.

## Out of Scope

Caching the staged closures across CI runs.

## Acceptance Test

Two dropped handshakes then an answer read the answer; three raise after three attempts; a 404 is read once (container).

## Outcome (round 220, 2026-12-14) — 🟢 Done

**Premise:** held — both reds are one TLS EOF at `nix_closure.py:174`, read once, under two different test files.

### The gap, measured

```text
17ddc049 test (3.12)  FAILED test_a_samu_..._of_its_own.py::test_a_samu_under_a_plain_make_is_the_one_escape
                      URLError [SSL: UNEXPECTED_EOF_WHILE_READING]  <- nix_closure.py:174 _read <- :188 narinfo
b3e95b03 test (3.11)  ERROR test_a_row_names_a_token_of_the_injected_pool.py (collection) <- nix_closure.py:174 _read
```

### After

```text
$ python3 -m pytest tests/unit/test_a_dropped_handshake_is_read_again.py
3 passed in 0.20s
```

`_read` takes `ATTEMPTS` 3 with a 1 s then 2 s pause, retrying URLError, ConnectionError, TimeoutError, `ssl.SSLError`
and `IncompleteRead`; an `HTTPError` under 500 and a `file:` URL raise at once.

### Mutations verified red and reverted (2)

| # | mutation | reddened |
|---|---|---|
| A1 | `ATTEMPTS = 1` (read once) | `test_a_dropped_handshake_then_an_answer_reads_the_answer` |
| A2 | a 4xx retried like a 5xx | `test_a_404_is_an_answer_and_read_once` |

### Deviation from the Required Fix

None.
