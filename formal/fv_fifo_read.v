/*
 * The host's read of a FIFO that the next engine also takes from: no byte is lost and none
 * is delivered twice, for EVERY sequence on the SPI pins and every program, forever.
 *
 * The bench is the host port and one unit (its registers and FIFOs) as they are in the
 * chip. The unit's engine is cut out: its outputs are free on every clock, so it pushes
 * whatever it likes whenever it likes (formal/cut_engine.v). The engine after it is a free
 * input too, held to the one thing formal/fv_engine.v proves of a take: it removes a byte
 * only when it sees one. CSn, SCK and MOSI are free on every clock: frames of any length,
 * frames given up half-way, SCK as fast as the clock.
 *
 * The monitor below is a second SPI decoder, written from the frame format in
 * docs/architecture.md ("Host port"). What it says is about the pins and the FIFO only:
 *
 *   1. The 16 bits the host receives for a FIFO word are {valid, 0000000, byte}, where valid
 *      and byte are the FIFO's state and head on the falling SCK edge before the word's
 *      first bit, and zero if it was empty.
 *   2. On the rising edge of the word's last bit the host removes a byte if and only if
 *      valid was set, and the byte it removes is the byte it received.
 *   3. From that falling edge to that rising edge the next engine gets nothing from this
 *      FIFO, the byte stays where it is, and a frame given up in between leaves it there.
 *   4. The host removes a byte at no other time: not in a write, not in a read of another
 *      register, not in a frame that ends before the word does. Counted: on every clock the
 *      FIFO holds what it held, plus a byte the engine pushed, minus a byte that went to the
 *      host by (2) or to the next engine.
 *   5. The next engine is refused only in (3): a read of another register, a write, or a
 *      frame that has ended holds nothing back.
 *
 * Until the review of December 24 the host removed, at (2), whatever was at the head by
 * then; an engine that took the byte in between got the same byte as the host, and the
 * next byte was thrown away. formal/run.sh requires this proof to fail on that hardware.
 *
 * Proved by induction, so for any number of clocks. For that the monitor also has to say
 * how its own view of a frame corresponds to the host port's registers (the "helper"
 * assertions at the end, which read the port's debug vector); they are part of what is
 * proved, not assumed.
 * SPDX-License-Identifier: Apache-2.0
 */
`default_nettype none

module fv_fifo_read (
    input wire clk, rst_n,
    input wire csn, sck, mosi,                    // the host port's pins, after the synchronisers
    input wire dn_req,                            // the next engine wants a byte on this clock
    input wire hmem,
    input wire [15:0] ir,
    input wire [31:0] insrc,
    input wire [7:0]  up_data,
    input wire        up_ne
);
  // ---------------------------------------------------------------- as in src/lyre_top.v, for unit 0
  wire        h_wr, h_pop, h_claim, h_space, h_bcast, h_mrd, miso;
  wire [10:0] h_addr;
  wire [15:0] h_wdata, rd, m_wd;
  wire [8:0]  m_addr;
  wire [3:0]  out, oe, od;
  wire [7:0]  f_clr, f_set, f_tgl, dn_data;
  wire        m_we, up_pop, dn_ne;
  wire [175:0] dbg;
  wire [43:0]  h_dbg;                             // {sck_d, ph, bc, wmode, ld, vld, ahi, sin, sout}
  wire        sel = h_space & (h_addr[7:4] == 4'd0);
  lyre_host host (
      .clk(clk), .rst_n(rst_n), .csn(csn), .sck(sck), .mosi(mosi), .miso(miso),
      .wr(h_wr), .pop(h_pop), .claim(h_claim), .space(h_space), .bcast(h_bcast), .mrd(h_mrd),
      .addr(h_addr), .wdata(h_wdata), .rdata(sel ? rd : 16'd0), .dbg(h_dbg));
  wire dn_pop = dn_req & dn_ne;                   // a take removes a byte only when it sees one
  lyre_unit unit (
      .clk(clk), .rst_n(rst_n), .wr(h_wr & sel), .pop(h_pop & sel), .hclaim(h_claim & sel),
      .ra(h_addr[3:0]), .wd(h_wdata), .rd(rd), .hmem(hmem), .ir(ir),
      .m_addr(m_addr), .m_we(m_we), .m_wd(m_wd), .insrc(insrc), .out(out), .oe(oe), .od(od),
      .f_clr(f_clr), .f_set(f_set), .f_tgl(f_tgl),
      .up_data(up_data), .up_ne(up_ne), .up_pop(up_pop),
      .dn_data(dn_data), .dn_ne(dn_ne), .dn_pop(dn_pop), .dbg(dbg));
  wire [4:0] level = dbg[164:160];                // bytes in the FIFO to the host
  wire       erst  = dbg[166];                    // the unit is held in reset: its FIFOs are being emptied
  wire       push_ok = dbg[115] & ~level[4];      // the engine pushes (formal/cut_engine.v) and there is room
  wire       h_take = h_pop & sel & (h_addr[3:0] == 4'd6);   // the host removes a byte from it

  // ---------------------------------------------------------------- the monitor: a second SPI decoder
  reg        sck_q = 1'b0, f_valid = 1'b0;
  reg [5:0]  nb;                                  // bits clocked so far: 0..15 the header, 16..31 a word
  reg [15:0] hdr;                                 // command byte, address byte
  reg [14:0] w;                                   // the word's bits so far, as seen on MISO
  reg        shown, cap_ne;                       // the word's first bit is on MISO; what it was taken from
  reg [7:0]  cap_byte;
  reg [3:0]  sh;                                  // falling edges since then

  wire up   = ~csn & sck & ~sck_q;                // SCK rises inside a frame
  wire down = ~csn & ~sck & sck_q;
  wire body = nb >= 6'd16;                        // the header is in
  wire read   = body & ~hdr[15];
  wire fifo_read = read & hdr[8] & hdr[7:0] == 8'h06;   // a read, register space, unit 0's FIFO
  wire latch  = down & nb == 6'd16 & read;        // the falling edge before a word's first bit
  wire last   = up & nb == 6'd31;                 // the rising edge of a word's last bit
  wire [15:0] got  = {w, miso};                   // the word the host has received at `last`
  wire [15:0] want = {cap_ne, 7'd0, cap_ne ? cap_byte : 8'd0};

  always @(posedge clk) begin
    f_valid <= rst_n;
    sck_q <= rst_n & sck;
    if (!rst_n | csn) begin
      nb <= 6'd0; shown <= 1'b0;
    end else begin
      if (up) begin
        if (!body) hdr <= {hdr[14:0], mosi};
        w  <= {w[13:0], miso};
        nb <= nb == 6'd31 ? 6'd16 : nb + 6'd1;
        if (last) shown <= 1'b0;
      end
      if (latch) begin shown <= 1'b1; cap_ne <= level != 5'd0; cap_byte <= dn_data; sh <= 4'd0; end
      else if (down) sh <= sh + 4'd1;
    end
  end

  always @(posedge clk) begin
    if ($initstate) assume (!rst_n); else assume (rst_n);
    if (rst_n) begin
      // 1. what the host receives, bit by bit
      if (up & fifo_read) assert (shown && miso == want[4'd15 - nb[3:0]]);
      // 2. it removes that byte, on the last bit, if there was one
      if (last & fifo_read) begin
        assert (h_take == cap_ne);
        if (cap_ne) assert (level != 5'd0 && dn_data == cap_byte);
      end
      // 3. the byte is the host's from the first bit to the last
      if (latch & fifo_read) assert (!dn_pop);
      if (shown & fifo_read & cap_ne & ~csn) assert (!dn_pop);
      if (shown & fifo_read & cap_ne) assert (level != 5'd0 && dn_data == cap_byte);   // also in the clock CSn ends the frame
      if (dn_pop) assert (level != 5'd0);
      // 4. and at no other time
      if (h_take) assert (last && fifo_read);
      if (f_valid) assert (level == ($past(erst) ? 5'd0 : $past(level) + {4'd0, $past(push_ok)} - {4'd0, $past(dn_pop | (last & fifo_read & cap_ne))}));
      // 5. the next engine is refused at no other time
      if (dn_req & level != 5'd0 & ~(latch & fifo_read) & ~(shown & fifo_read & cap_ne & ~csn)) assert (dn_pop);
    end
    // ---------------------------------------------------------------- helpers: the monitor's frame is the port's
    if (rst_n) begin
      assert (hc_sck == sck_q && nb <= 6'd31);
      if (nb < 6'd8)       assert (hc_ph == 2'd0 && hc_bc == nb[3:0]);
      else if (nb < 6'd16) assert (hc_ph == 2'd1 && hc_bc == {1'b0, nb[2:0]});
      else                 assert (hc_ph == 2'd2 && hc_bc == nb[3:0]);
      if (!body) assert (((hc_sin ^ hdr[14:0]) & ((15'd1 << nb[3:0]) - 15'd1)) == 15'd0);   // the same bits came in
      if (nb >= 6'd8 & !body) assert (hc_wmode == hdr[nb[3:0] - 4'd1] && h_space == hdr[nb[2:0]]);
      if (body) assert (hc_wmode == hdr[15] && h_space == hdr[8]);
      if (body & hdr[8]) assert (h_addr[7:0] == hdr[7:0]);
      assert (hc_ld == (read & ~shown));
      if (shown) assert (read && {2'd0, sh} + {5'd0, sck_q} == nb - 6'd16);
      if (read & ~shown) assert (nb == 6'd16 && sck_q);
      if (shown & fifo_read) assert (hc_vld == cap_ne && hc_sout == (want << sh));
      if (erst & level != 5'd0) assert (body && hdr[15]);            // only in the clock after the write that reset the unit
    end
    // These things happen. A proof by induction says nothing about what can be reached, so
    // formal/run.sh has each of them found from reset: with -DFV_REACH=k, number k is
    // asserted not to happen, and that assertion has to fail.
`ifdef FV_REACH
    assert (!reach[`FV_REACH]);
`endif
  end
  reg was_shown = 1'b0;
  always @(posedge clk) was_shown <= rst_n & shown & fifo_read & cap_ne;
  wire [4:0] reach = {
      rst_n & was_shown & csn & level != 5'd0,                               // 4: a read given up: the byte stays
      rst_n & last & fifo_read & cap_ne & sawn,                              // 3: two bytes in one frame
      rst_n & shown & fifo_read & cap_ne & ~csn & dn_req & level >= 5'd2,    // 2: the next engine asks during the read, and has to wait
      rst_n & last & fifo_read & ~cap_ne & level != 5'd0,                    // 1: told "empty"; a byte came later and stays
      rst_n & last & fifo_read & cap_ne};                                    // 0: the host receives a byte
  reg sawn = 1'b0;                                                           // a byte was received earlier in this frame
  always @(posedge clk) sawn <= rst_n & ~csn & (sawn | (last & fifo_read & cap_ne));
  wire        hc_sck = h_dbg[43];
  wire [1:0]  hc_ph = h_dbg[42:41];
  wire [3:0]  hc_bc = h_dbg[40:37];
  wire        hc_wmode = h_dbg[36], hc_ld = h_dbg[35], hc_vld = h_dbg[34];
  wire [14:0] hc_sin = h_dbg[30:16];
  wire [15:0] hc_sout = h_dbg[15:0];
endmodule
