/*
 * An engine about which nothing is known: every output is free on every clock. It stands in
 * for src/lyre_engine.v in formal/fv_fifo_read.v, where what is proved has to hold whatever
 * the engine does. The ports are the engine's; Yosys refuses the bench if they differ.
 * Its debug wires say when it pushes, so that the bench can count the bytes.
 * SPDX-License-Identifier: Apache-2.0
 */
`default_nettype none

module lyre_engine (
    input  wire        clk, rst_n, erst, run, step, hmem, clr_late,
    input  wire [8:0]  entry,
    input  wire [7:0]  presc, frac,
    input  wire [3:0]  oinit,
    input  wire        p_we,
    input  wire [15:0] p_wd, ir,
    output wire [8:0]  m_addr,
    output wire        m_we,
    output wire [15:0] m_wd,
    input  wire [3:0]  in,
    input  wire [7:0]  tx_data,
    input  wire        tx_ne,
    output wire        tx_pop,
    input  wire [7:0]  up_data,
    input  wire        up_ne,
    output wire        up_pop,
    input  wire        rx_nf,
    output wire        rx_push, rx_drop,
    output wire [7:0]  rx_data, f_clr, f_set, f_tgl,
    output wire        halt,
    output wire [8:0]  pc, link,
    output wire [3:0]  out, oe,
    output wire [15:0] p, t,
    output wire [63:0] regs,
    output wire        c, late,
    output wire [30:0] dbg
);
  (* anyseq *) wire [186:0] any;
  assign {m_addr, m_we, m_wd, tx_pop, up_pop, rx_push, rx_drop, rx_data, f_clr, f_set, f_tgl, halt,
          pc, link, out, oe, p, t, regs, c, late} = any;
  assign dbg = {30'd0, rx_push};
endmodule
