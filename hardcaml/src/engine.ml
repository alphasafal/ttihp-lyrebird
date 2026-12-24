(* Lyrebird engine in Hardcaml: one time-triggered protocol processor.

   The same circuit as src/lyre_engine.v, translated by hand into Jane Street's hardware
   language. formal/equiv.sh proves the two equal: same outputs on every clock, for every
   input sequence, forever (k-induction). An instruction with bit 15 set ("@") waits for the
   bit timer T to reach zero, executes on that clock and reloads T with the period P. The
   engine's program and data are in a synchronous memory with one port: the engine gives it
   the address of the next instruction on every clock, and sits out the clock after a load
   or store, or after the host used the port. docs/isa.md describes the instruction set. *)

open! Base
open Hardcaml
open Signal

let aw = 9 (* address width: 512 words of memory per engine *)

module I = struct
  type 'a t =
    { clk : 'a
    ; rst_n : 'a (* asynchronous reset, active low *)
    ; erst : 'a (* engine reset (level, synchronous) *)
    ; run : 'a
    ; step : 'a (* execute one engine clock while halted *)
    ; hmem : 'a (* the host is using this engine's memory port on this clock *)
    ; clr_late : 'a
    ; entry : 'a [@bits aw]
    ; presc : 'a [@bits 8] (* engine clock = clk / (presc + 1) *)
    ; frac : 'a [@bits 8] (* fractional part of the period, in 1/256 clocks *)
    ; oinit : 'a [@bits 4] (* reset level of the four outputs *)
    ; p_we : 'a (* host write to the period register *)
    ; p_wd : 'a [@bits 16]
    ; ir : 'a [@bits 16] (* memory output: the instruction at pc, or the word a load asked for *)
    ; in_ : 'a [@bits 4] [@rtlname "in"] (* the four input slots (synchronised) *)
    ; tx_data : 'a [@bits 8] (* host -> engine FIFO *)
    ; tx_ne : 'a
    ; up_data : 'a [@bits 8] (* the previous engine's output FIFO (take) *)
    ; up_ne : 'a
    ; rx_nf : 'a (* engine -> host FIFO *)
    }
  [@@deriving hardcaml]
end

module O = struct
  type 'a t =
    { m_addr : 'a [@bits aw] (* memory port: the next instruction, or the address of a load / store *)
    ; m_we : 'a
    ; m_wd : 'a [@bits 16]
    ; tx_pop : 'a
    ; up_pop : 'a
    ; rx_push : 'a
    ; rx_drop : 'a (* a non-blocking push found the FIFO full *)
    ; rx_data : 'a [@bits 8]
    ; f_clr : 'a [@bits 8] (* shared flags *)
    ; f_set : 'a [@bits 8]
    ; f_tgl : 'a [@bits 8]
    ; halt : 'a
    ; pc : 'a [@bits aw]
    ; link : 'a [@bits aw] (* return address of the last call *)
    ; out : 'a [@bits 4]
    ; oe : 'a [@bits 4]
    ; p : 'a [@bits 16]
    ; t : 'a [@bits 16]
    ; regs : 'a [@bits 64]
    ; c : 'a
    ; late : 'a
    ; dbg : 'a [@bits 31] (* {ldd, ldp, bub, acc, step_pend, cnt, prev, chain, stale} *)
    }
  [@@deriving hardcaml]
end

(* [case sel ~default [k, v; ...]]: v for the first k equal to sel, else default *)
let case sel ~default cases =
  List.fold_right cases ~init:default ~f:(fun (k, v) acc -> mux2 (sel ==:. k) v acc)

(* x with bit [idx] replaced by [b] *)
let set_bit x idx b =
  concat_lsb (List.mapi (bits_lsb x) ~f:(fun j xj -> mux2 (idx ==:. j) b xj))

let create (i : _ I.t) =
  let open Always in
  let spec = Reg_spec.create ~clock:i.clk ~reset:(~:(i.rst_n)) () in
  let reg w = Variable.reg spec ~width:w in
  let pc = reg aw and link = reg aw and c = reg 1 and t = reg 16 and p = reg 16 in
  let out = reg 4 and oe = reg 4 and prev = reg 8 and cnt = reg 8 and acc = reg 8 in
  let stale = reg 1 and chain = reg 1 and late = reg 1 and step_pend = reg 1 in
  let bub = reg 1 and ldp = reg 1 and ldd = reg 2 in
  let r = Array.init 4 ~f:(fun _ -> reg 16) in
  let rv = Array.to_list (Array.map r ~f:(fun v -> v.value)) in
  (* ---------------------------------------------------------------- decode *)
  let ir = i.ir in
  let sync = ir.:(15) and op = ir.:[14, 11] and sub = ir.:[10, 8] in
  let rdi = ir.:[9, 8] and rsi = ir.:[1, 0] in
  let a = mux rdi rv and b = mux rsi rv in
  let tz = t.value ==:. 0 in
  let src = concat_msb [ c.value; i.rx_nf; i.tx_ne; tz; i.in_ ] in
  (* condition / event sources *)
  let ev e =
    let now = mux e.:[4, 2] (bits_lsb src) and old = mux e.:[4, 2] (bits_lsb prev.value) in
    mux e.:[1, 0] [ ~:now; now; old &: ~:now; ~:old &: now ]
  in
  let ev_a = ev ir.:[9, 5] and ev_b = ev ir.:[4, 0] in
  let is_misc = op ==:. 0 and is_jmp = op ==:. 1 and is_wait = op ==:. 9 in
  let is_fifo = op ==:. 13 and is_mem = op ==:. 15 in
  let f_push = ir.:(10) in
  let f_up = ir.:(1) &: ~:f_push in
  (* take: the byte comes from the previous engine *)
  let f_ok = mux2 f_push i.rx_nf (mux2 f_up i.up_ne i.tx_ne) in
  let ready =
    (~:sync |: tz) &: (~:is_wait |: ev_a |: ev_b) &: (~:is_fifo |: ir.:(0) |: f_ok)
  in
  let hold = i.hmem |: bub.value in
  (* the memory is not showing an instruction *)
  let ce = cnt.value ==:. 0 in
  (* a single step waits for the memory with time standing still: one step, one engine clock *)
  let eclk = ce &: (i.run |: (step_pend.value &: ~:hold)) &: ~:(i.erst) in
  (* an engine clock: time passes *)
  let exec = eclk &: ~:hold &: ready in
  (* --------------------------------------------------------------- execute *)
  let sum = uresize a 17 +: uresize b 17 and dif = uresize a 17 -: uresize b 17 in
  let m = ir.:[7, 4] and slot = ir.:[5, 4] and fn = ir.:[7, 4] and imm = ir.:[7, 0] in
  let x10 = ir.:(10) in
  let shift_out = op ==:. 11 in
  let sbit =
    mux2 shift_out
      (mux2 x10 (mux2 ir.:(7) a.:(15) a.:(7)) a.:(0))
      (mux slot (bits_lsb i.in_))
  in
  let shifted =
    mux2 shift_out
      (mux2 x10 (a.:[14, 0] @: gnd) (gnd @: a.:[15, 1]))
      (mux2 x10 (a.:[14, 0] @: sbit)
         (mux2 ir.:(7) (sbit @: a.:[15, 1]) (a.:[15, 8] @: sbit @: a.:[7, 1])))
  in
  let alu =
    case fn ~default:(zero 16)
      [ 0, b; 1, sum.:[15, 0]; 2, dif.:[15, 0]; 3, a &: b; 4, a |: b; 5, a ^: b
      ; 6, b.:[14, 0] @: gnd; 7, gnd @: b.:[15, 1]
      ; 8, (gnd @: a.:[15, 1]) ^: mux2 (a.:(0) ^: c.value) b (zero 16)
      ; 9, b.:[7, 0] @: b.:[15, 8]; 10, ~:b ]
  in
  let wen =
    case op ~default:gnd
      [ 0, (sub ==:. 5) |: (sub ==:. 6); 2, vdd; 6, vdd; 7, ~:x10; 8, fn <:. 11
      ; 11, ~:(ir.:(6)); 12, ~:(ir.:(6)); 13, ~:f_push &: f_ok; 15, ir.:(4) ]
  in
  let wdst = mux2 (is_misc |: is_mem) rsi rdi in
  let wval =
    case op ~default:(zero 16)
      [ 0, mux2 (sub ==:. 5) t.value (uresize i.in_ 16)
      ; 2, a -:. 1
      ; 6, mux2 x10 (imm @: a.:[7, 0]) (uresize imm 16)
      ; 7, a +: sresize imm 16
      ; 8, alu; 11, shifted; 12, shifted
      ; 13, uresize (mux2 f_up i.up_data i.tx_data) 16
      ; 15, b +:. 1 (* [r]+: the address moves on *) ]
  in
  let c_n =
    case op ~default:c.value
      [ 0, mux2 (sub ==:. 7) ir.:(0) c.value
      ; 7, mux2 x10 (a ==: uresize imm 16) c.value
      ; 8, case fn ~default:c.value
             [ 1, sum.:(16); 2, dif.:(16); 6, b.:(15); 7, b.:(0); 11, a ==: b; 12, a <: b ]
      ; 9, ev_b &: ~:ev_a; 11, sbit; 12, sbit; 13, f_ok ]
  in
  let taken =
    case op ~default:gnd
      [ 1, vdd; 2, a <>:. 1; 3, (a ==:. 0) ^: x10
      ; 4, mux sub (bits_lsb src); 5, ~:(mux sub (bits_lsb src)) ]
  in
  let pc1 = pc.value +:. 1 in
  (* conditional branches stay in their 256-word page; jmp, call and djnz reach everywhere *)
  let tgt =
    case op ~default:(pc.value.:(8) @: imm)
      [ 1, mux2 x10 (mux2 ir.:(9) b.:[8, 0] link.value) ir.:[8, 0]; 2, x10 @: imm ]
  in
  let masked v = (v &: ~:m) |: (ir.:[3, 0] &: m) in
  let out_shift =
    let o = mux2 shift_out (set_bit out.value slot sbit) out.value in
    case ir.:[3, 2] ~default:o
      [ 1, set_bit o rsi gnd; 2, set_bit o rsi vdd
      ; 3, set_bit o rsi ~:(mux rsi (bits_lsb out.value)) ]
  in
  let out_n =
    case op ~default:out.value
      [ 10, case ir.:[9, 8] ~default:out.value
              [ 0, masked out.value; 2, out.value ^: m
              ; 3, (out.value &: ~:m) |: (b.:[3, 0] &: m) ]
      ; 11, out_shift; 12, out_shift ]
  in
  let oe_n = mux2 ((op ==:. 10) &: (ir.:[9, 8] ==:. 1)) (masked oe.value) oe.value in
  let is_flag = exec &: (op ==:. 14) in
  let fbit = binary_to_onehot ir.:[2, 0] in
  let flag k = mux2 (is_flag &: (ir.:[9, 8] ==:. k)) fbit (zero 8) in
  (* ---------------------------------------------------------- memory port *)
  let mem_x = exec &: is_mem in
  (* a load or store uses the port on this clock *)
  let pc_n = mux2 i.erst i.entry (mux2 exec (mux2 taken tgt pc1) pc.value) in
  (* ------------------------------------------------------- timer and state *)
  let t_half = exec &: is_misc &: (sub ==:. 2) in
  let t_ld = exec &: is_misc &: (sub ==:. 3) in
  let p_ld = exec &: is_misc &: (sub ==:. 4) in
  let t_p = exec &: sync &: ~:t_half &: ~:t_ld in
  (* a pinned instruction reloads T with the period *)
  let reload = t_half |: t_ld |: (exec &: sync) in
  let acc_n = uresize acc.value 9 +: uresize i.frac 9 in
  (* the period's fraction: one more clock on carry *)
  (* instructions that re-phase the timer or block on the outside world end a timing chain *)
  let brk =
    is_wait |: (is_fifo &: ~:(ir.:(0))) |: (is_misc &: ((sub ==:. 2) |: (sub ==:. 3)))
  in
  compile
    [ if_ i.p_we [ p <-- i.p_wd ] [ when_ p_ld [ p <-- b ] ]
    ; bub <-- (i.hmem |: mem_x)
    ; pc <-- pc_n
    ; if_ i.erst
        ([ link <-- zero aw; c <-- gnd; t <-- zero 16; out <-- i.oinit; oe <-- zero 4
         ; acc <-- zero 8; prev <-- src; stale <-- gnd; chain <-- gnd; late <-- gnd
         ; cnt <-- zero 8; step_pend <-- gnd; ldp <-- gnd; ldd <-- zero 2 ]
         @ Array.to_list (Array.map r ~f:(fun v -> v <-- zero 16)))
        [ cnt <-- mux2 ce i.presc (cnt.value -:. 1)
        ; step_pend <-- (i.step |: (step_pend.value &: ~:(ce &: ~:hold)))
        ; when_ i.clr_late [ late <-- gnd ]
        ; ldp <-- (mem_x &: ~:x10)
        ; when_ (mem_x &: ~:x10) [ ldd <-- rdi ]
        ; when_ ldp.value
            (* second clock of a load: the word has arrived *)
            [ switch ldd.value (List.init 4 ~f:(fun k -> of_int ~width:2 k, [ r.(k) <-- ir ])) ]
        ; when_ eclk
            [ t <-- mux2 t_half (gnd @: p.value.:[15, 1])
                      (mux2 t_ld b
                         (mux2 t_p (p.value +: uresize (acc_n.:(8) &: ~:(reduce ~f:( &: ) (bits_msb p.value))) 16)
                            (mux2 tz (zero 16) (t.value -:. 1))))
            ; stale <-- (~:reload &: (stale.value |: tz))
            ; when_ t_p [ acc <-- acc_n.:[7, 0] ]
            ; when_ ~:hold [ prev <-- src ]
            ; when_ exec
                [ when_ (sync &: stale.value &: chain.value) [ late <-- vdd ]
                  (* an "@" instruction missed its tick *)
                ; chain <-- (~:brk &: (sync |: chain.value))
                ; when_ (is_jmp &: (ir.:[10, 9] ==:. 1)) [ link <-- pc1 ]
                ; c <-- c_n; out <-- out_n; oe <-- oe_n
                ; when_ wen
                    [ switch wdst (List.init 4 ~f:(fun k -> of_int ~width:2 k, [ r.(k) <-- wval ])) ]
                ]
            ]
        ]
    ];
  { O.m_addr = mux2 mem_x b.:[8, 0] pc_n
  ; m_we = mem_x &: x10
  ; m_wd = a
  ; tx_pop = exec &: is_fifo &: ~:f_push &: ~:f_up &: i.tx_ne
  ; up_pop = exec &: is_fifo &: f_up &: i.up_ne
  ; rx_push = exec &: is_fifo &: f_push &: i.rx_nf
  ; rx_drop = exec &: is_fifo &: f_push &: ~:(i.rx_nf)
  ; rx_data = a.:[7, 0]
  ; f_clr = flag 0; f_set = flag 1; f_tgl = flag 2
  ; halt = exec &: is_misc &: (sub ==:. 1)
  ; pc = pc.value; link = link.value; out = out.value; oe = oe.value; p = p.value; t = t.value
  ; regs = concat_msb (List.rev rv)
  ; c = c.value; late = late.value
  ; dbg =
      concat_msb
        [ ldd.value; ldp.value; bub.value; acc.value; step_pend.value; cnt.value; prev.value
        ; chain.value; stale.value ]
  }
