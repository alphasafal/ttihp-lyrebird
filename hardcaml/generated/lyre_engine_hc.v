module lyre_engine_hc (
    clr_late,
    oinit,
    entry,
    p_wd,
    rx_nf,
    in,
    tx_data,
    tx_ne,
    p_we,
    ir,
    hold,
    step,
    run,
    rst_n,
    clk,
    presc,
    erst,
    tx_pop,
    rx_push,
    rx_data,
    f_clr,
    f_set,
    f_tgl,
    halt,
    pc,
    out,
    oe,
    p,
    t,
    regs,
    c,
    late,
    dbg
);

    input clr_late;
    input [3:0] oinit;
    input [6:0] entry;
    input [15:0] p_wd;
    input rx_nf;
    input [3:0] in;
    input [7:0] tx_data;
    input tx_ne;
    input p_we;
    input [15:0] ir;
    input hold;
    input step;
    input run;
    input rst_n;
    input clk;
    input [7:0] presc;
    input erst;
    output tx_pop;
    output rx_push;
    output [7:0] rx_data;
    output [7:0] f_clr;
    output [7:0] f_set;
    output [7:0] f_tgl;
    output halt;
    output [6:0] pc;
    output [3:0] out;
    output [3:0] oe;
    output [15:0] p;
    output [15:0] t;
    output [63:0] regs;
    output c;
    output late;
    output [18:0] dbg;

    wire [18:0] _84;
    wire _216;
    wire _193;
    wire [2:0] _187;
    wire _188;
    wire [2:0] _185;
    wire _186;
    wire _189;
    wire _190;
    wire _178;
    wire _179;
    wire _180;
    wire _181;
    wire _191;
    wire _192;
    wire _194;
    wire _195;
    wire _196;
    wire _198;
    wire _2;
    reg _80;
    wire _211;
    wire _208;
    wire _207;
    wire _209;
    wire _210;
    wire _212;
    wire _213;
    wire _214;
    wire _3;
    reg _83;
    wire _219;
    wire _220;
    wire _221;
    wire _222;
    wire _5;
    wire _218;
    wire _223;
    wire _224;
    wire _6;
    reg _217;
    wire [63:0] _237;
    wire [3:0] _242;
    wire [3:0] _253;
    wire [3:0] _254;
    wire [3:0] _251;
    wire [3:0] _252;
    wire [3:0] _255;
    wire [1:0] _247;
    wire [1:0] _246;
    wire _248;
    wire [3:0] _244;
    wire _245;
    wire _249;
    wire [3:0] _256;
    wire [3:0] _257;
    wire [3:0] _258;
    wire [3:0] _260;
    wire [3:0] _12;
    reg [3:0] _243;
    wire [3:0] _15;
    wire [3:0] _394;
    wire [3:0] _395;
    wire [3:0] _392;
    wire [3:0] _393;
    wire [3:0] _396;
    wire [3:0] _390;
    wire [3:0] _386;
    wire [3:0] _387;
    wire [3:0] _250;
    wire [3:0] _383;
    wire [3:0] _384;
    wire [3:0] _388;
    wire [1:0] _381;
    wire _382;
    wire [3:0] _389;
    wire [1:0] _379;
    wire _380;
    wire [3:0] _391;
    wire [1:0] _377;
    wire [1:0] _376;
    wire _378;
    wire [3:0] _397;
    wire _370;
    wire _369;
    wire _371;
    wire _366;
    wire _365;
    wire _367;
    wire _362;
    wire _361;
    wire _363;
    wire _358;
    wire _357;
    wire _359;
    wire [3:0] _372;
    wire _352;
    wire _351;
    wire _353;
    wire _348;
    wire _347;
    wire _349;
    wire _344;
    wire _343;
    wire _345;
    wire _340;
    wire _339;
    wire _341;
    wire [3:0] _354;
    wire _334;
    wire _333;
    wire _335;
    wire _330;
    wire _329;
    wire _331;
    wire _326;
    wire _325;
    wire _327;
    wire _320;
    wire _319;
    wire _318;
    wire _317;
    reg _321;
    wire _322;
    wire _316;
    wire _315;
    wire _323;
    wire [3:0] _336;
    wire _309;
    wire _308;
    wire _310;
    wire _305;
    wire _304;
    wire _306;
    wire _301;
    wire _300;
    wire _302;
    wire _282;
    wire _281;
    wire _298;
    wire [3:0] _311;
    wire [3:0] _312;
    wire _276;
    wire [3:0] _337;
    wire _274;
    wire [3:0] _355;
    wire [1:0] _270;
    wire _272;
    wire [3:0] _373;
    wire [3:0] _268;
    wire _269;
    wire [3:0] _374;
    wire [3:0] _266;
    wire _267;
    wire [3:0] _375;
    wire _265;
    wire [3:0] _398;
    wire [3:0] _399;
    wire [3:0] _400;
    wire [3:0] _401;
    wire [3:0] _16;
    reg [3:0] _263;
    wire [6:0] _403;
    wire [6:0] _19;
    wire [6:0] _447;
    wire [6:0] _445;
    wire [6:0] _446;
    wire [15:0] _440;
    wire _441;
    wire _442;
    wire [15:0] _436;
    wire _437;
    wire _438;
    wire _433;
    wire _432;
    wire _431;
    wire _430;
    wire _429;
    wire _428;
    wire _427;
    wire _426;
    reg _434;
    wire _422;
    wire _421;
    wire _420;
    wire _419;
    wire _418;
    wire _417;
    wire _416;
    wire _415;
    reg _423;
    wire _424;
    wire [3:0] _413;
    wire _414;
    wire _425;
    wire [3:0] _411;
    wire _412;
    wire _435;
    wire [3:0] _409;
    wire _410;
    wire _439;
    wire [3:0] _407;
    wire _408;
    wire _443;
    wire [3:0] _405;
    wire _406;
    wire _444;
    wire [6:0] _448;
    wire [6:0] _449;
    wire [6:0] _450;
    wire [6:0] _451;
    wire [6:0] _20;
    reg [6:0] _404;
    wire [2:0] _453;
    wire _454;
    wire _452;
    wire _455;
    wire [7:0] _463;
    wire [1:0] _459;
    wire _461;
    wire _462;
    wire [7:0] _484;
    wire [1:0] _485;
    wire _487;
    wire _488;
    wire [7:0] _490;
    wire _482;
    wire _481;
    wire _480;
    wire _478;
    wire _479;
    wire _476;
    wire _477;
    wire _473;
    wire _474;
    wire _475;
    wire _470;
    wire _471;
    wire _472;
    wire _467;
    wire _466;
    wire _468;
    wire [2:0] _464;
    wire _465;
    wire _469;
    wire [7:0] _483;
    wire [1:0] _491;
    wire _493;
    wire [3:0] _456;
    wire _457;
    wire _458;
    wire _494;
    wire [7:0] _496;
    wire [7:0] _497;
    wire _498;
    wire _499;
    wire _500;
    wire _787;
    wire _171;
    wire [3:0] _168;
    wire _169;
    wire _170;
    wire _172;
    wire _175;
    wire [3:0] _102;
    wire _103;
    wire _104;
    wire _137;
    wire _166;
    wire [14:0] _769;
    wire [15:0] _770;
    wire [15:0] _29;
    wire [11:0] _722;
    wire [15:0] _723;
    wire [2:0] _720;
    wire _721;
    wire [15:0] _724;
    wire [15:0] _718;
    wire [7:0] _713;
    wire [15:0] _714;
    wire [15:0] _712;
    wire [15:0] _715;
    wire _704;
    wire [1:0] _705;
    wire [3:0] _706;
    wire [7:0] _707;
    wire [15:0] _708;
    wire [15:0] _709;
    wire [15:0] _700;
    wire [15:0] _698;
    wire [15:0] _696;
    wire [15:0] _694;
    wire [15:0] _692;
    wire [14:0] _689;
    wire [15:0] _690;
    wire [14:0] _686;
    wire [15:0] _687;
    wire _563;
    wire [2:0] _561;
    wire _562;
    wire _564;
    wire [7:0] _556;
    wire [15:0] _557;
    wire _558;
    wire _559;
    wire [16:0] _550;
    wire [16:0] _549;
    wire [16:0] _551;
    wire _552;
    wire [16:0] _545;
    wire [16:0] _544;
    wire [16:0] _546;
    wire _547;
    wire _542;
    wire _540;
    wire _538;
    wire _536;
    wire _535;
    wire _537;
    wire _533;
    wire _539;
    wire [3:0] _530;
    wire _531;
    wire _541;
    wire [3:0] _528;
    wire _529;
    wire _543;
    wire _527;
    wire _548;
    wire _525;
    wire _553;
    wire _134;
    wire _135;
    wire _132;
    wire _130;
    wire _129;
    wire _128;
    wire _127;
    wire _126;
    wire _125;
    wire _124;
    wire _123;
    wire [2:0] _122;
    reg _131;
    wire _133;
    wire _119;
    wire _118;
    wire _117;
    wire _116;
    wire _115;
    wire _114;
    wire _113;
    wire _112;
    wire [2:0] _107;
    reg _120;
    wire _121;
    wire [4:0] _105;
    wire [1:0] _106;
    reg _136;
    wire _520;
    wire _163;
    wire _164;
    wire _161;
    wire _159;
    wire _158;
    wire _157;
    wire _156;
    wire _155;
    wire _154;
    wire _153;
    wire [7:0] _501;
    wire [7:0] _502;
    wire [7:0] _30;
    reg [7:0] _77;
    wire _152;
    wire [2:0] _151;
    reg _160;
    wire _162;
    wire _148;
    wire _147;
    wire _146;
    wire _145;
    wire _144;
    wire _143;
    wire _142;
    wire [7:0] _111;
    wire _141;
    wire [2:0] _140;
    reg _149;
    wire _150;
    wire [4:0] _138;
    wire [1:0] _139;
    reg _165;
    wire _521;
    wire _32;
    wire _174;
    wire _516;
    wire _517;
    wire _514;
    wire _518;
    wire _512;
    wire _519;
    wire _510;
    wire _522;
    wire [3:0] _507;
    wire _508;
    wire _554;
    wire _506;
    wire _560;
    wire _504;
    wire _565;
    wire _566;
    wire _567;
    wire _568;
    wire _33;
    reg _110;
    wire _680;
    wire _681;
    wire [15:0] _683;
    wire [14:0] _678;
    wire [15:0] _679;
    wire [15:0] _684;
    wire [7:0] _675;
    wire [7:0] _674;
    wire [15:0] _676;
    wire [15:0] _672;
    wire _670;
    wire [15:0] _673;
    wire _668;
    wire [15:0] _677;
    wire _666;
    wire [15:0] _685;
    wire _664;
    wire [15:0] _688;
    wire _662;
    wire [15:0] _691;
    wire _660;
    wire [15:0] _693;
    wire _658;
    wire [15:0] _695;
    wire _656;
    wire [15:0] _697;
    wire _654;
    wire [15:0] _699;
    wire _652;
    wire [15:0] _701;
    wire _650;
    wire [15:0] _702;
    wire [14:0] _643;
    wire [15:0] _644;
    wire [14:0] _641;
    wire [15:0] _642;
    wire [15:0] _645;
    wire [14:0] _638;
    wire [15:0] _639;
    wire [14:0] _635;
    wire [15:0] _636;
    wire [6:0] _632;
    wire _294;
    wire _293;
    wire _292;
    wire _295;
    wire _291;
    wire _296;
    wire _286;
    wire _285;
    wire _284;
    wire [3:0] _35;
    wire _283;
    wire [1:0] _279;
    reg _287;
    wire _297;
    wire [7:0] _633;
    wire _609;
    wire [15:0] _726;
    wire [15:0] _727;
    wire [15:0] _728;
    wire [15:0] _729;
    wire [15:0] _731;
    wire [15:0] _36;
    reg [15:0] _227;
    wire _733;
    wire [15:0] _734;
    wire [15:0] _735;
    wire [15:0] _736;
    wire [15:0] _737;
    wire [15:0] _739;
    wire [15:0] _37;
    reg [15:0] _230;
    wire _741;
    wire [15:0] _742;
    wire [15:0] _743;
    wire [15:0] _744;
    wire [15:0] _745;
    wire [15:0] _747;
    wire [15:0] _38;
    reg [15:0] _233;
    reg [15:0] _290;
    wire [7:0] _631;
    wire [15:0] _634;
    wire _630;
    wire [15:0] _637;
    wire [15:0] _640;
    wire _278;
    wire [15:0] _646;
    wire [7:0] _40;
    wire [15:0] _628;
    wire _625;
    wire [15:0] _629;
    wire _623;
    wire [15:0] _647;
    wire _621;
    wire [15:0] _648;
    wire _619;
    wire [15:0] _703;
    wire _617;
    wire [15:0] _710;
    wire _615;
    wire [15:0] _716;
    wire _613;
    wire [15:0] _719;
    wire _611;
    wire [15:0] _725;
    wire [1:0] _289;
    wire [1:0] _607;
    wire _749;
    wire [15:0] _750;
    wire [2:0] _603;
    wire _604;
    wire _602;
    wire _605;
    wire _288;
    wire _597;
    wire [3:0] _523;
    wire _595;
    wire _591;
    wire _592;
    wire _588;
    wire _589;
    wire _42;
    wire _173;
    wire _585;
    wire _586;
    wire _584;
    wire _587;
    wire _582;
    wire _590;
    wire _580;
    wire _593;
    wire _578;
    wire _596;
    wire _576;
    wire _598;
    wire _574;
    wire _599;
    wire _572;
    wire _600;
    wire _570;
    wire _606;
    wire [15:0] _751;
    wire [15:0] _752;
    wire [15:0] _753;
    wire [15:0] _755;
    wire [15:0] _43;
    reg [15:0] _236;
    wire [1:0] _313;
    reg [15:0] _385;
    wire [2:0] _757;
    wire _758;
    wire _756;
    wire _759;
    wire [15:0] _760;
    wire _45;
    wire [15:0] _761;
    wire [15:0] _46;
    reg [15:0] _240;
    wire [15:0] _764;
    wire [15:0] _766;
    wire _762;
    wire [15:0] _767;
    wire _205;
    wire _203;
    wire _206;
    wire [15:0] _768;
    wire [2:0] _184;
    wire _201;
    wire [3:0] _101;
    wire _183;
    wire _199;
    wire _202;
    wire [15:0] _771;
    wire [15:0] _772;
    wire [15:0] _774;
    wire [15:0] _47;
    reg [15:0] _97;
    wire _99;
    wire [15:0] _49;
    wire _93;
    wire _94;
    wire _100;
    wire _167;
    wire _176;
    wire _91;
    wire _89;
    wire gnd;
    wire _51;
    wire _775;
    wire _776;
    wire _777;
    wire _778;
    wire _53;
    wire _779;
    wire _780;
    wire _54;
    reg _71;
    wire _56;
    wire _87;
    wire vdd;
    wire _58;
    wire _67;
    wire _60;
    wire [7:0] _62;
    wire [7:0] _781;
    wire [7:0] _782;
    wire [7:0] _783;
    wire _64;
    wire [7:0] _785;
    wire [7:0] _65;
    reg [7:0] _74;
    wire _86;
    wire _88;
    wire _90;
    wire _92;
    wire _177;
    wire _786;
    wire _788;
    wire _789;
    assign _84 = { _71,
                   _74,
                   _77,
                   _80,
                   _83 };
    assign _216 = 1'b0;
    assign _193 = _93 | _80;
    assign _187 = 3'b011;
    assign _188 = _184 == _187;
    assign _185 = 3'b010;
    assign _186 = _184 == _185;
    assign _189 = _186 | _188;
    assign _190 = _183 & _189;
    assign _178 = _49[0:0];
    assign _179 = ~ _178;
    assign _180 = _169 & _179;
    assign _181 = _103 | _180;
    assign _191 = _181 | _190;
    assign _192 = ~ _191;
    assign _194 = _192 & _193;
    assign _195 = _177 ? _194 : _80;
    assign _196 = _92 ? _195 : _80;
    assign _198 = _64 ? gnd : _196;
    assign _2 = _198;
    always @(posedge _60 or posedge _67) begin
        if (_67)
            _80 <= _216;
        else
            _80 <= _2;
    end
    assign _211 = _83 | _99;
    assign _208 = _177 & _93;
    assign _207 = _202 | _206;
    assign _209 = _207 | _208;
    assign _210 = ~ _209;
    assign _212 = _210 & _211;
    assign _213 = _92 ? _212 : _83;
    assign _214 = _64 ? gnd : _213;
    assign _3 = _214;
    always @(posedge _60 or posedge _67) begin
        if (_67)
            _83 <= _216;
        else
            _83 <= _3;
    end
    assign _219 = _93 & _83;
    assign _220 = _219 & _80;
    assign _221 = _220 ? vdd : _218;
    assign _222 = _177 ? _221 : _218;
    assign _5 = clr_late;
    assign _218 = _5 ? gnd : _217;
    assign _223 = _92 ? _222 : _218;
    assign _224 = _64 ? gnd : _223;
    assign _6 = _224;
    always @(posedge _60 or posedge _67) begin
        if (_67)
            _217 <= _216;
        else
            _217 <= _6;
    end
    assign _237 = { _227,
                    _230,
                    _233,
                    _236 };
    assign _242 = 4'b0000;
    assign _253 = _49[3:0];
    assign _254 = _253 & _250;
    assign _251 = ~ _250;
    assign _252 = _243 & _251;
    assign _255 = _252 | _254;
    assign _247 = 2'b01;
    assign _246 = _49[9:8];
    assign _248 = _246 == _247;
    assign _244 = 4'b1010;
    assign _245 = _101 == _244;
    assign _249 = _245 & _248;
    assign _256 = _249 ? _255 : _243;
    assign _257 = _177 ? _256 : _243;
    assign _258 = _92 ? _257 : _243;
    assign _260 = _64 ? _242 : _258;
    assign _12 = _260;
    always @(posedge _60 or posedge _67) begin
        if (_67)
            _243 <= _242;
        else
            _243 <= _12;
    end
    assign _15 = oinit;
    assign _394 = _49[3:0];
    assign _395 = _394 & _250;
    assign _392 = ~ _250;
    assign _393 = _263 & _392;
    assign _396 = _393 | _395;
    assign _390 = _263 ^ _250;
    assign _386 = _385[3:0];
    assign _387 = _386 & _250;
    assign _250 = _49[7:4];
    assign _383 = ~ _250;
    assign _384 = _263 & _383;
    assign _388 = _384 | _387;
    assign _381 = 2'b11;
    assign _382 = _376 == _381;
    assign _389 = _382 ? _388 : _263;
    assign _379 = 2'b10;
    assign _380 = _376 == _379;
    assign _391 = _380 ? _390 : _389;
    assign _377 = 2'b00;
    assign _376 = _49[9:8];
    assign _378 = _376 == _377;
    assign _397 = _378 ? _396 : _391;
    assign _370 = _312[0:0];
    assign _369 = _313 == _377;
    assign _371 = _369 ? gnd : _370;
    assign _366 = _312[1:1];
    assign _365 = _313 == _247;
    assign _367 = _365 ? gnd : _366;
    assign _362 = _312[2:2];
    assign _361 = _313 == _379;
    assign _363 = _361 ? gnd : _362;
    assign _358 = _312[3:3];
    assign _357 = _313 == _381;
    assign _359 = _357 ? gnd : _358;
    assign _372 = { _359,
                    _363,
                    _367,
                    _371 };
    assign _352 = _312[0:0];
    assign _351 = _313 == _377;
    assign _353 = _351 ? vdd : _352;
    assign _348 = _312[1:1];
    assign _347 = _313 == _247;
    assign _349 = _347 ? vdd : _348;
    assign _344 = _312[2:2];
    assign _343 = _313 == _379;
    assign _345 = _343 ? vdd : _344;
    assign _340 = _312[3:3];
    assign _339 = _313 == _381;
    assign _341 = _339 ? vdd : _340;
    assign _354 = { _341,
                    _345,
                    _349,
                    _353 };
    assign _334 = _312[0:0];
    assign _333 = _313 == _377;
    assign _335 = _333 ? _322 : _334;
    assign _330 = _312[1:1];
    assign _329 = _313 == _247;
    assign _331 = _329 ? _322 : _330;
    assign _326 = _312[2:2];
    assign _325 = _313 == _379;
    assign _327 = _325 ? _322 : _326;
    assign _320 = _263[3:3];
    assign _319 = _263[2:2];
    assign _318 = _263[1:1];
    assign _317 = _263[0:0];
    always @* begin
        case (_313)
        0:
            _321 <= _317;
        1:
            _321 <= _318;
        2:
            _321 <= _319;
        default:
            _321 <= _320;
        endcase
    end
    assign _322 = ~ _321;
    assign _316 = _312[3:3];
    assign _315 = _313 == _381;
    assign _323 = _315 ? _322 : _316;
    assign _336 = { _323,
                    _327,
                    _331,
                    _335 };
    assign _309 = _263[0:0];
    assign _308 = _279 == _377;
    assign _310 = _308 ? _297 : _309;
    assign _305 = _263[1:1];
    assign _304 = _279 == _247;
    assign _306 = _304 ? _297 : _305;
    assign _301 = _263[2:2];
    assign _300 = _279 == _379;
    assign _302 = _300 ? _297 : _301;
    assign _282 = _263[3:3];
    assign _281 = _279 == _381;
    assign _298 = _281 ? _297 : _282;
    assign _311 = { _298,
                    _302,
                    _306,
                    _310 };
    assign _312 = _278 ? _311 : _263;
    assign _276 = _270 == _381;
    assign _337 = _276 ? _336 : _312;
    assign _274 = _270 == _379;
    assign _355 = _274 ? _354 : _337;
    assign _270 = _49[3:2];
    assign _272 = _270 == _247;
    assign _373 = _272 ? _372 : _355;
    assign _268 = 4'b1100;
    assign _269 = _101 == _268;
    assign _374 = _269 ? _373 : _263;
    assign _266 = 4'b1011;
    assign _267 = _101 == _266;
    assign _375 = _267 ? _373 : _374;
    assign _265 = _101 == _244;
    assign _398 = _265 ? _397 : _375;
    assign _399 = _177 ? _398 : _263;
    assign _400 = _92 ? _399 : _263;
    assign _401 = _64 ? _15 : _400;
    assign _16 = _401;
    always @(posedge _60 or posedge _67) begin
        if (_67)
            _263 <= _242;
        else
            _263 <= _16;
    end
    assign _403 = 7'b0000000;
    assign _19 = entry;
    assign _447 = _49[6:0];
    assign _445 = 7'b0000001;
    assign _446 = _404 + _445;
    assign _440 = 16'b0000000000000001;
    assign _441 = _290 == _440;
    assign _442 = ~ _441;
    assign _436 = 16'b0000000000000000;
    assign _437 = _290 == _436;
    assign _438 = _437 ^ _288;
    assign _433 = _111[7:7];
    assign _432 = _111[6:6];
    assign _431 = _111[5:5];
    assign _430 = _111[4:4];
    assign _429 = _111[3:3];
    assign _428 = _111[2:2];
    assign _427 = _111[1:1];
    assign _426 = _111[0:0];
    always @* begin
        case (_184)
        0:
            _434 <= _426;
        1:
            _434 <= _427;
        2:
            _434 <= _428;
        3:
            _434 <= _429;
        4:
            _434 <= _430;
        5:
            _434 <= _431;
        6:
            _434 <= _432;
        default:
            _434 <= _433;
        endcase
    end
    assign _422 = _111[7:7];
    assign _421 = _111[6:6];
    assign _420 = _111[5:5];
    assign _419 = _111[4:4];
    assign _418 = _111[3:3];
    assign _417 = _111[2:2];
    assign _416 = _111[1:1];
    assign _415 = _111[0:0];
    always @* begin
        case (_184)
        0:
            _423 <= _415;
        1:
            _423 <= _416;
        2:
            _423 <= _417;
        3:
            _423 <= _418;
        4:
            _423 <= _419;
        5:
            _423 <= _420;
        6:
            _423 <= _421;
        default:
            _423 <= _422;
        endcase
    end
    assign _424 = ~ _423;
    assign _413 = 4'b0101;
    assign _414 = _101 == _413;
    assign _425 = _414 ? _424 : gnd;
    assign _411 = 4'b0100;
    assign _412 = _101 == _411;
    assign _435 = _412 ? _434 : _425;
    assign _409 = 4'b0011;
    assign _410 = _101 == _409;
    assign _439 = _410 ? _438 : _435;
    assign _407 = 4'b0010;
    assign _408 = _101 == _407;
    assign _443 = _408 ? _442 : _439;
    assign _405 = 4'b0001;
    assign _406 = _101 == _405;
    assign _444 = _406 ? vdd : _443;
    assign _448 = _444 ? _447 : _446;
    assign _449 = _177 ? _448 : _404;
    assign _450 = _92 ? _449 : _404;
    assign _451 = _64 ? _19 : _450;
    assign _20 = _451;
    always @(posedge _60 or posedge _67) begin
        if (_67)
            _404 <= _403;
        else
            _404 <= _20;
    end
    assign _453 = 3'b001;
    assign _454 = _184 == _453;
    assign _452 = _177 & _183;
    assign _455 = _452 & _454;
    assign _463 = 8'b00000000;
    assign _459 = _49[9:8];
    assign _461 = _459 == _379;
    assign _462 = _458 & _461;
    assign _484 = _462 ? _483 : _463;
    assign _485 = _49[9:8];
    assign _487 = _485 == _247;
    assign _488 = _458 & _487;
    assign _490 = _488 ? _483 : _463;
    assign _482 = _478 & _476;
    assign _481 = _478 & _474;
    assign _480 = _478 & _471;
    assign _478 = ~ _465;
    assign _479 = _478 & _468;
    assign _476 = _473 & _470;
    assign _477 = _465 & _476;
    assign _473 = ~ _466;
    assign _474 = _473 & _467;
    assign _475 = _465 & _474;
    assign _470 = ~ _467;
    assign _471 = _466 & _470;
    assign _472 = _465 & _471;
    assign _467 = _464[0:0];
    assign _466 = _464[1:1];
    assign _468 = _466 & _467;
    assign _464 = _49[2:0];
    assign _465 = _464[2:2];
    assign _469 = _465 & _468;
    assign _483 = { _469,
                    _472,
                    _475,
                    _477,
                    _479,
                    _480,
                    _481,
                    _482 };
    assign _491 = _49[9:8];
    assign _493 = _491 == _377;
    assign _456 = 4'b1110;
    assign _457 = _101 == _456;
    assign _458 = _177 & _457;
    assign _494 = _458 & _493;
    assign _496 = _494 ? _483 : _463;
    assign _497 = _290[7:0];
    assign _498 = _177 & _169;
    assign _499 = _498 & _173;
    assign _500 = _499 & _32;
    assign _787 = ~ _173;
    assign _171 = _49[0:0];
    assign _168 = 4'b1101;
    assign _169 = _101 == _168;
    assign _170 = ~ _169;
    assign _172 = _170 | _171;
    assign _175 = _172 | _174;
    assign _102 = 4'b1001;
    assign _103 = _101 == _102;
    assign _104 = ~ _103;
    assign _137 = _104 | _136;
    assign _166 = _137 | _165;
    assign _769 = _240[15:1];
    assign _770 = { gnd,
                    _769 };
    assign _29 = p_wd;
    assign _722 = 12'b000000000000;
    assign _723 = { _722,
                    _35 };
    assign _720 = 3'b101;
    assign _721 = _184 == _720;
    assign _724 = _721 ? _97 : _723;
    assign _718 = _290 - _440;
    assign _713 = _290[7:0];
    assign _714 = { _556,
                    _713 };
    assign _712 = { _463,
                    _556 };
    assign _715 = _288 ? _714 : _712;
    assign _704 = _556[7:7];
    assign _705 = { _704,
                    _704 };
    assign _706 = { _705,
                    _705 };
    assign _707 = { _706,
                    _706 };
    assign _708 = { _707,
                    _556 };
    assign _709 = _290 + _708;
    assign _700 = _551[15:0];
    assign _698 = _546[15:0];
    assign _696 = _290 & _385;
    assign _694 = _290 | _385;
    assign _692 = _290 ^ _385;
    assign _689 = _385[14:0];
    assign _690 = { _689,
                    gnd };
    assign _686 = _385[15:1];
    assign _687 = { gnd,
                    _686 };
    assign _563 = _49[0:0];
    assign _561 = 3'b111;
    assign _562 = _184 == _561;
    assign _564 = _562 ? _563 : _110;
    assign _556 = _49[7:0];
    assign _557 = { _463,
                    _556 };
    assign _558 = _290 == _557;
    assign _559 = _288 ? _558 : _110;
    assign _550 = { gnd,
                    _385 };
    assign _549 = { gnd,
                    _290 };
    assign _551 = _549 + _550;
    assign _552 = _551[16:16];
    assign _545 = { gnd,
                    _385 };
    assign _544 = { gnd,
                    _290 };
    assign _546 = _544 - _545;
    assign _547 = _546[16:16];
    assign _542 = _385[15:15];
    assign _540 = _385[0:0];
    assign _538 = _290 == _385;
    assign _536 = _290 < _385;
    assign _535 = _523 == _268;
    assign _537 = _535 ? _536 : _110;
    assign _533 = _523 == _266;
    assign _539 = _533 ? _538 : _537;
    assign _530 = 4'b0111;
    assign _531 = _523 == _530;
    assign _541 = _531 ? _540 : _539;
    assign _528 = 4'b0110;
    assign _529 = _523 == _528;
    assign _543 = _529 ? _542 : _541;
    assign _527 = _523 == _407;
    assign _548 = _527 ? _547 : _543;
    assign _525 = _523 == _405;
    assign _553 = _525 ? _552 : _548;
    assign _134 = ~ _131;
    assign _135 = _134 & _120;
    assign _132 = ~ _120;
    assign _130 = _77[7:7];
    assign _129 = _77[6:6];
    assign _128 = _77[5:5];
    assign _127 = _77[4:4];
    assign _126 = _77[3:3];
    assign _125 = _77[2:2];
    assign _124 = _77[1:1];
    assign _123 = _77[0:0];
    assign _122 = _105[4:2];
    always @* begin
        case (_122)
        0:
            _131 <= _123;
        1:
            _131 <= _124;
        2:
            _131 <= _125;
        3:
            _131 <= _126;
        4:
            _131 <= _127;
        5:
            _131 <= _128;
        6:
            _131 <= _129;
        default:
            _131 <= _130;
        endcase
    end
    assign _133 = _131 & _132;
    assign _119 = _111[7:7];
    assign _118 = _111[6:6];
    assign _117 = _111[5:5];
    assign _116 = _111[4:4];
    assign _115 = _111[3:3];
    assign _114 = _111[2:2];
    assign _113 = _111[1:1];
    assign _112 = _111[0:0];
    assign _107 = _105[4:2];
    always @* begin
        case (_107)
        0:
            _120 <= _112;
        1:
            _120 <= _113;
        2:
            _120 <= _114;
        3:
            _120 <= _115;
        4:
            _120 <= _116;
        5:
            _120 <= _117;
        6:
            _120 <= _118;
        default:
            _120 <= _119;
        endcase
    end
    assign _121 = ~ _120;
    assign _105 = _49[9:5];
    assign _106 = _105[1:0];
    always @* begin
        case (_106)
        0:
            _136 <= _121;
        1:
            _136 <= _120;
        2:
            _136 <= _133;
        default:
            _136 <= _135;
        endcase
    end
    assign _520 = ~ _136;
    assign _163 = ~ _160;
    assign _164 = _163 & _149;
    assign _161 = ~ _149;
    assign _159 = _77[7:7];
    assign _158 = _77[6:6];
    assign _157 = _77[5:5];
    assign _156 = _77[4:4];
    assign _155 = _77[3:3];
    assign _154 = _77[2:2];
    assign _153 = _77[1:1];
    assign _501 = _92 ? _111 : _77;
    assign _502 = _64 ? _111 : _501;
    assign _30 = _502;
    always @(posedge _60 or posedge _67) begin
        if (_67)
            _77 <= _463;
        else
            _77 <= _30;
    end
    assign _152 = _77[0:0];
    assign _151 = _138[4:2];
    always @* begin
        case (_151)
        0:
            _160 <= _152;
        1:
            _160 <= _153;
        2:
            _160 <= _154;
        3:
            _160 <= _155;
        4:
            _160 <= _156;
        5:
            _160 <= _157;
        6:
            _160 <= _158;
        default:
            _160 <= _159;
        endcase
    end
    assign _162 = _160 & _161;
    assign _148 = _111[7:7];
    assign _147 = _111[6:6];
    assign _146 = _111[5:5];
    assign _145 = _111[4:4];
    assign _144 = _111[3:3];
    assign _143 = _111[2:2];
    assign _142 = _111[1:1];
    assign _111 = { _110,
                    _32,
                    _42,
                    _99,
                    _35 };
    assign _141 = _111[0:0];
    assign _140 = _138[4:2];
    always @* begin
        case (_140)
        0:
            _149 <= _141;
        1:
            _149 <= _142;
        2:
            _149 <= _143;
        3:
            _149 <= _144;
        4:
            _149 <= _145;
        5:
            _149 <= _146;
        6:
            _149 <= _147;
        default:
            _149 <= _148;
        endcase
    end
    assign _150 = ~ _149;
    assign _138 = _49[4:0];
    assign _139 = _138[1:0];
    always @* begin
        case (_139)
        0:
            _165 <= _150;
        1:
            _165 <= _149;
        2:
            _165 <= _162;
        default:
            _165 <= _164;
        endcase
    end
    assign _521 = _165 & _520;
    assign _32 = rx_nf;
    assign _174 = _173 ? _32 : _42;
    assign _516 = _101 == _168;
    assign _517 = _516 ? _174 : _110;
    assign _514 = _101 == _268;
    assign _518 = _514 ? _297 : _517;
    assign _512 = _101 == _266;
    assign _519 = _512 ? _297 : _518;
    assign _510 = _101 == _102;
    assign _522 = _510 ? _521 : _519;
    assign _507 = 4'b1000;
    assign _508 = _101 == _507;
    assign _554 = _508 ? _553 : _522;
    assign _506 = _101 == _530;
    assign _560 = _506 ? _559 : _554;
    assign _504 = _101 == _242;
    assign _565 = _504 ? _564 : _560;
    assign _566 = _177 ? _565 : _110;
    assign _567 = _92 ? _566 : _110;
    assign _568 = _64 ? gnd : _567;
    assign _33 = _568;
    always @(posedge _60 or posedge _67) begin
        if (_67)
            _110 <= _216;
        else
            _110 <= _33;
    end
    assign _680 = _290[0:0];
    assign _681 = _680 ^ _110;
    assign _683 = _681 ? _385 : _436;
    assign _678 = _290[15:1];
    assign _679 = { gnd,
                    _678 };
    assign _684 = _679 ^ _683;
    assign _675 = _385[15:8];
    assign _674 = _385[7:0];
    assign _676 = { _674,
                    _675 };
    assign _672 = ~ _385;
    assign _670 = _523 == _244;
    assign _673 = _670 ? _672 : _436;
    assign _668 = _523 == _102;
    assign _677 = _668 ? _676 : _673;
    assign _666 = _523 == _507;
    assign _685 = _666 ? _684 : _677;
    assign _664 = _523 == _530;
    assign _688 = _664 ? _687 : _685;
    assign _662 = _523 == _528;
    assign _691 = _662 ? _690 : _688;
    assign _660 = _523 == _413;
    assign _693 = _660 ? _692 : _691;
    assign _658 = _523 == _411;
    assign _695 = _658 ? _694 : _693;
    assign _656 = _523 == _409;
    assign _697 = _656 ? _696 : _695;
    assign _654 = _523 == _407;
    assign _699 = _654 ? _698 : _697;
    assign _652 = _523 == _405;
    assign _701 = _652 ? _700 : _699;
    assign _650 = _523 == _242;
    assign _702 = _650 ? _385 : _701;
    assign _643 = _290[14:0];
    assign _644 = { _643,
                    gnd };
    assign _641 = _290[15:1];
    assign _642 = { gnd,
                    _641 };
    assign _645 = _288 ? _644 : _642;
    assign _638 = _290[14:0];
    assign _639 = { _638,
                    _297 };
    assign _635 = _290[15:1];
    assign _636 = { _297,
                    _635 };
    assign _632 = _290[7:1];
    assign _294 = _290[15:15];
    assign _293 = _290[7:7];
    assign _292 = _49[7:7];
    assign _295 = _292 ? _294 : _293;
    assign _291 = _290[0:0];
    assign _296 = _288 ? _295 : _291;
    assign _286 = _35[3:3];
    assign _285 = _35[2:2];
    assign _284 = _35[1:1];
    assign _35 = in;
    assign _283 = _35[0:0];
    assign _279 = _49[5:4];
    always @* begin
        case (_279)
        0:
            _287 <= _283;
        1:
            _287 <= _284;
        2:
            _287 <= _285;
        default:
            _287 <= _286;
        endcase
    end
    assign _297 = _278 ? _296 : _287;
    assign _633 = { _297,
                    _632 };
    assign _609 = _607 == _381;
    assign _726 = _609 ? _725 : _227;
    assign _727 = _606 ? _726 : _227;
    assign _728 = _177 ? _727 : _227;
    assign _729 = _92 ? _728 : _227;
    assign _731 = _64 ? _436 : _729;
    assign _36 = _731;
    always @(posedge _60 or posedge _67) begin
        if (_67)
            _227 <= _436;
        else
            _227 <= _36;
    end
    assign _733 = _607 == _379;
    assign _734 = _733 ? _725 : _230;
    assign _735 = _606 ? _734 : _230;
    assign _736 = _177 ? _735 : _230;
    assign _737 = _92 ? _736 : _230;
    assign _739 = _64 ? _436 : _737;
    assign _37 = _739;
    always @(posedge _60 or posedge _67) begin
        if (_67)
            _230 <= _436;
        else
            _230 <= _37;
    end
    assign _741 = _607 == _247;
    assign _742 = _741 ? _725 : _233;
    assign _743 = _606 ? _742 : _233;
    assign _744 = _177 ? _743 : _233;
    assign _745 = _92 ? _744 : _233;
    assign _747 = _64 ? _436 : _745;
    assign _38 = _747;
    always @(posedge _60 or posedge _67) begin
        if (_67)
            _233 <= _436;
        else
            _233 <= _38;
    end
    always @* begin
        case (_289)
        0:
            _290 <= _236;
        1:
            _290 <= _233;
        2:
            _290 <= _230;
        default:
            _290 <= _227;
        endcase
    end
    assign _631 = _290[15:8];
    assign _634 = { _631,
                    _633 };
    assign _630 = _49[7:7];
    assign _637 = _630 ? _636 : _634;
    assign _640 = _288 ? _639 : _637;
    assign _278 = _101 == _266;
    assign _646 = _278 ? _645 : _640;
    assign _40 = tx_data;
    assign _628 = { _463,
                    _40 };
    assign _625 = _101 == _168;
    assign _629 = _625 ? _628 : _436;
    assign _623 = _101 == _268;
    assign _647 = _623 ? _646 : _629;
    assign _621 = _101 == _266;
    assign _648 = _621 ? _646 : _647;
    assign _619 = _101 == _507;
    assign _703 = _619 ? _702 : _648;
    assign _617 = _101 == _530;
    assign _710 = _617 ? _709 : _703;
    assign _615 = _101 == _528;
    assign _716 = _615 ? _715 : _710;
    assign _613 = _101 == _407;
    assign _719 = _613 ? _718 : _716;
    assign _611 = _101 == _242;
    assign _725 = _611 ? _724 : _719;
    assign _289 = _49[9:8];
    assign _607 = _183 ? _313 : _289;
    assign _749 = _607 == _377;
    assign _750 = _749 ? _725 : _236;
    assign _603 = 3'b110;
    assign _604 = _184 == _603;
    assign _602 = _184 == _720;
    assign _605 = _602 | _604;
    assign _288 = _49[10:10];
    assign _597 = ~ _288;
    assign _523 = _49[7:4];
    assign _595 = _523 < _266;
    assign _591 = _49[6:6];
    assign _592 = ~ _591;
    assign _588 = _49[6:6];
    assign _589 = ~ _588;
    assign _42 = tx_ne;
    assign _173 = _49[10:10];
    assign _585 = ~ _173;
    assign _586 = _585 & _42;
    assign _584 = _101 == _168;
    assign _587 = _584 ? _586 : gnd;
    assign _582 = _101 == _268;
    assign _590 = _582 ? _589 : _587;
    assign _580 = _101 == _266;
    assign _593 = _580 ? _592 : _590;
    assign _578 = _101 == _507;
    assign _596 = _578 ? _595 : _593;
    assign _576 = _101 == _530;
    assign _598 = _576 ? _597 : _596;
    assign _574 = _101 == _528;
    assign _599 = _574 ? vdd : _598;
    assign _572 = _101 == _407;
    assign _600 = _572 ? vdd : _599;
    assign _570 = _101 == _242;
    assign _606 = _570 ? _605 : _600;
    assign _751 = _606 ? _750 : _236;
    assign _752 = _177 ? _751 : _236;
    assign _753 = _92 ? _752 : _236;
    assign _755 = _64 ? _436 : _753;
    assign _43 = _755;
    always @(posedge _60 or posedge _67) begin
        if (_67)
            _236 <= _436;
        else
            _236 <= _43;
    end
    assign _313 = _49[1:0];
    always @* begin
        case (_313)
        0:
            _385 <= _236;
        1:
            _385 <= _233;
        2:
            _385 <= _230;
        default:
            _385 <= _227;
        endcase
    end
    assign _757 = 3'b100;
    assign _758 = _184 == _757;
    assign _756 = _177 & _183;
    assign _759 = _756 & _758;
    assign _760 = _759 ? _385 : _240;
    assign _45 = p_we;
    assign _761 = _45 ? _29 : _760;
    assign _46 = _761;
    always @(posedge _60 or posedge _67) begin
        if (_67)
            _240 <= _436;
        else
            _240 <= _46;
    end
    assign _764 = _97 - _440;
    assign _766 = _99 ? _436 : _764;
    assign _762 = _177 & _93;
    assign _767 = _762 ? _240 : _766;
    assign _205 = _184 == _187;
    assign _203 = _177 & _183;
    assign _206 = _203 & _205;
    assign _768 = _206 ? _385 : _767;
    assign _184 = _49[10:8];
    assign _201 = _184 == _185;
    assign _101 = _49[14:11];
    assign _183 = _101 == _242;
    assign _199 = _177 & _183;
    assign _202 = _199 & _201;
    assign _771 = _202 ? _770 : _768;
    assign _772 = _92 ? _771 : _97;
    assign _774 = _64 ? _436 : _772;
    assign _47 = _774;
    always @(posedge _60 or posedge _67) begin
        if (_67)
            _97 <= _436;
        else
            _97 <= _47;
    end
    assign _99 = _97 == _436;
    assign _49 = ir;
    assign _93 = _49[15:15];
    assign _94 = ~ _93;
    assign _100 = _94 | _99;
    assign _167 = _100 & _166;
    assign _176 = _167 & _175;
    assign _91 = ~ _51;
    assign _89 = ~ _64;
    assign gnd = 1'b0;
    assign _51 = hold;
    assign _775 = ~ _51;
    assign _776 = _86 & _775;
    assign _777 = ~ _776;
    assign _778 = _71 & _777;
    assign _53 = step;
    assign _779 = _53 | _778;
    assign _780 = _64 ? gnd : _779;
    assign _54 = _780;
    always @(posedge _60 or posedge _67) begin
        if (_67)
            _71 <= _216;
        else
            _71 <= _54;
    end
    assign _56 = run;
    assign _87 = _56 | _71;
    assign vdd = 1'b1;
    assign _58 = rst_n;
    assign _67 = ~ _58;
    assign _60 = clk;
    assign _62 = presc;
    assign _781 = 8'b00000001;
    assign _782 = _74 - _781;
    assign _783 = _86 ? _62 : _782;
    assign _64 = erst;
    assign _785 = _64 ? _463 : _783;
    assign _65 = _785;
    always @(posedge _60 or posedge _67) begin
        if (_67)
            _74 <= _463;
        else
            _74 <= _65;
    end
    assign _86 = _74 == _463;
    assign _88 = _86 & _87;
    assign _90 = _88 & _89;
    assign _92 = _90 & _91;
    assign _177 = _92 & _176;
    assign _786 = _177 & _169;
    assign _788 = _786 & _787;
    assign _789 = _788 & _42;
    assign tx_pop = _789;
    assign rx_push = _500;
    assign rx_data = _497;
    assign f_clr = _496;
    assign f_set = _490;
    assign f_tgl = _484;
    assign halt = _455;
    assign pc = _404;
    assign out = _263;
    assign oe = _243;
    assign p = _240;
    assign t = _97;
    assign regs = _237;
    assign c = _110;
    assign late = _217;
    assign dbg = _84;

endmodule
