# The Lyrebird engine in Hardcaml

`src/engine.ml` is the engine, the core of the chip, written in
[Hardcaml](https://github.com/janestreet/hardcaml), Jane Street's hardware language. It is the
same circuit as `src/lyre_engine.v`, and that is proved, not just tested:
`formal/equiv.sh` gives both engines the same inputs and checks, with Yosys and Z3, that every
output is equal on every clock. The outputs include every register of the engine (program
counter, return address, registers, timer, period, flags and the debug bits for the prescaler,
the period's fraction, the event history, the timing chain and the memory port), so equal
outputs is an inductive invariant: k-induction proves it for every input sequence, forever,
not just for a bounded number of clocks. As a check on the check, the script also plants a
one-line difference in the Verilog and requires the proof to fail.

The chip is built from `src/lyre_engine.v`, which is what all the other tests, proofs and
layout runs cover; this proof extends all of that to the Hardcaml engine.

## Run it

```sh
opam install dune hardcaml ppx_hardcaml ppx_jane stdio
cd hardcaml
dune exec ./bin/generate.exe > generated/lyre_engine_hc.v   # the engine as Verilog
cd .. && sh formal/equiv.sh                                  # needs yosys and z3
```

CI (`.github/workflows/hardcaml.yaml`) does the same on every change, and checks that the
committed `generated/lyre_engine_hc.v` matches what the OCaml generates.

## Reading the code

The file follows the Verilog section by section (decode, execute, memory port, timer and
state), with the same signal names, so the two can be read side by side:

* `I` and `O` are the ports, declared once and turned into Verilog ports by `ppx_hardcaml`.
* Decode and execute are pure expressions: `case sel ~default [k, v; ...]` is a `case`
  statement, `mux2 s a b` is `s ? a : b`, and `a.:[15, 8]` is `a[15:8]`.
* The registers use Hardcaml's `Always` DSL, whose `if_`/`when_`/`switch` behave like a clocked
  Verilog `always` block: the last assignment wins.
