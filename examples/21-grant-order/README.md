# 21-grant-order

Does grant order ever cost a giant (`UX-2141`)? `UX-2016` found it cannot on `13-mixed-graph`: the giant is its only token
client. Here two are: `giant.bst` (256 units, the head of the critical path `giant -> tail`) and `wide.bst` (128 units,
nothing waits on it), both ready at once, both `make` joiners at bst's default `max-jobs`. At `--builders` above the cores
the two asks (2 x min(cpus, 8)) exceed the pool, so a released token goes to one or the other.

```bash
../stage_cpp_toolchain.sh
bst --builders 32 build all.bst
../11-serial-giant/graviton_arms.sh grant      # off / auto / auto-adm / patched x 3, interleaved
```

`grant` prints one line per build (`mixed`'s format): `wall`, `cpu`, `giant-peak`, and per element
`name:work_span_s/peak/mean_width`, so the giant's span, peak and effective (mean) width read off each arm.
`GRANT_LINES` (default 9800) resizes both, `GRANT_BUILDERS` (default 32) the builders.
Run it on a host with `bubblewrap` and BuildStream 2.8.2; `PROJ` resolves from the script.
