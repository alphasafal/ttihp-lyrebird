(* Print the engine as Verilog: dune exec ./bin/generate.exe > generated/lyre_engine_hc.v *)
open Hardcaml
module C = Circuit.With_interface (Lyre_hc.Engine.I) (Lyre_hc.Engine.O)

let () = Rtl.print Verilog (C.create_exn ~name:"lyre_engine_hc" Lyre_hc.Engine.create)
