module lyre_engine_hc (
    clr_late,
    oinit,
    entry,
    frac,
    p_wd,
    in,
    up_data,
    tx_data,
    rx_nf,
    up_ne,
    tx_ne,
    p_we,
    ir,
    hmem,
    step,
    run,
    rst_n,
    clk,
    presc,
    erst,
    m_addr,
    m_we,
    m_wd,
    tx_pop,
    up_pop,
    rx_push,
    rx_drop,
    rx_data,
    f_clr,
    f_set,
    f_tgl,
    halt,
    pc,
    link,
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
    input [8:0] entry;
    input [7:0] frac;
    input [15:0] p_wd;
    input [3:0] in;
    input [7:0] up_data;
    input [7:0] tx_data;
    input rx_nf;
    input up_ne;
    input tx_ne;
    input p_we;
    input [15:0] ir;
    input hmem;
    input step;
    input run;
    input rst_n;
    input clk;
    input [7:0] presc;
    input erst;
    output [8:0] m_addr;
    output m_we;
    output [15:0] m_wd;
    output tx_pop;
    output up_pop;
    output rx_push;
    output rx_drop;
    output [7:0] rx_data;
    output [7:0] f_clr;
    output [7:0] f_set;
    output [7:0] f_tgl;
    output halt;
    output [8:0] pc;
    output [8:0] link;
    output [3:0] out;
    output [3:0] oe;
    output [15:0] p;
    output [15:0] t;
    output [63:0] regs;
    output c;
    output late;
    output [30:0] dbg;

    wire [30:0] _113;
    wire _250;
    wire _227;
    wire [2:0] _221;
    wire _222;
    wire [2:0] _219;
    wire _220;
    wire _223;
    wire _224;
    wire _212;
    wire _213;
    wire _214;
    wire _215;
    wire _225;
    wire _226;
    wire _228;
    wire _229;
    wire _230;
    wire _232;
    wire _2;
    reg _109;
    wire _245;
    wire _242;
    wire _241;
    wire _243;
    wire _244;
    wire _246;
    wire _247;
    wire _248;
    wire _3;
    reg _112;
    wire _253;
    wire _254;
    wire _255;
    wire _256;
    wire _5;
    wire _252;
    wire _257;
    wire _258;
    wire _6;
    reg _251;
    wire [63:0] _271;
    wire [3:0] _276;
    wire [3:0] _287;
    wire [3:0] _288;
    wire [3:0] _285;
    wire [3:0] _286;
    wire [3:0] _289;
    wire [1:0] _281;
    wire [1:0] _280;
    wire _282;
    wire [3:0] _278;
    wire _279;
    wire _283;
    wire [3:0] _290;
    wire [3:0] _291;
    wire [3:0] _292;
    wire [3:0] _294;
    wire [3:0] _12;
    reg [3:0] _277;
    wire [3:0] _15;
    wire [3:0] _428;
    wire [3:0] _429;
    wire [3:0] _426;
    wire [3:0] _427;
    wire [3:0] _430;
    wire [3:0] _424;
    wire [3:0] _420;
    wire [3:0] _421;
    wire [3:0] _284;
    wire [3:0] _417;
    wire [3:0] _418;
    wire [3:0] _422;
    wire [1:0] _415;
    wire _416;
    wire [3:0] _423;
    wire [1:0] _413;
    wire _414;
    wire [3:0] _425;
    wire [1:0] _411;
    wire [1:0] _410;
    wire _412;
    wire [3:0] _431;
    wire _404;
    wire _403;
    wire _405;
    wire _400;
    wire _399;
    wire _401;
    wire _396;
    wire _395;
    wire _397;
    wire _392;
    wire _391;
    wire _393;
    wire [3:0] _406;
    wire _386;
    wire _385;
    wire _387;
    wire _382;
    wire _381;
    wire _383;
    wire _378;
    wire _377;
    wire _379;
    wire _374;
    wire _373;
    wire _375;
    wire [3:0] _388;
    wire _368;
    wire _367;
    wire _369;
    wire _364;
    wire _363;
    wire _365;
    wire _360;
    wire _359;
    wire _361;
    wire _354;
    wire _353;
    wire _352;
    wire _351;
    reg _355;
    wire _356;
    wire _350;
    wire _349;
    wire _357;
    wire [3:0] _370;
    wire _343;
    wire _342;
    wire _344;
    wire _339;
    wire _338;
    wire _340;
    wire _335;
    wire _334;
    wire _336;
    wire _316;
    wire _315;
    wire _332;
    wire [3:0] _345;
    wire [3:0] _346;
    wire _310;
    wire [3:0] _371;
    wire _308;
    wire [3:0] _389;
    wire [1:0] _304;
    wire _306;
    wire [3:0] _407;
    wire [3:0] _302;
    wire _303;
    wire [3:0] _408;
    wire [3:0] _300;
    wire _301;
    wire [3:0] _409;
    wire _299;
    wire [3:0] _432;
    wire [3:0] _433;
    wire [3:0] _434;
    wire [3:0] _435;
    wire [3:0] _16;
    reg [3:0] _297;
    wire [2:0] _443;
    wire _444;
    wire _442;
    wire _445;
    wire [7:0] _453;
    wire [1:0] _449;
    wire _451;
    wire _452;
    wire [7:0] _474;
    wire [1:0] _475;
    wire _477;
    wire _478;
    wire [7:0] _480;
    wire _472;
    wire _471;
    wire _470;
    wire _468;
    wire _469;
    wire _466;
    wire _467;
    wire _463;
    wire _464;
    wire _465;
    wire _460;
    wire _461;
    wire _462;
    wire _457;
    wire _456;
    wire _458;
    wire [2:0] _454;
    wire _455;
    wire _459;
    wire [7:0] _473;
    wire [1:0] _481;
    wire _483;
    wire [3:0] _446;
    wire _447;
    wire _448;
    wire _484;
    wire [7:0] _486;
    wire [7:0] _487;
    wire _490;
    wire _488;
    wire _489;
    wire _491;
    wire _492;
    wire _493;
    wire _494;
    wire _495;
    wire _496;
    wire _497;
    wire _501;
    wire _499;
    wire _498;
    wire _500;
    wire _502;
    wire _503;
    wire _507;
    wire [8:0] _917;
    wire [8:0] _32;
    wire [8:0] _572;
    wire [8:0] _437;
    wire [1:0] _510;
    wire _512;
    wire [3:0] _508;
    wire _509;
    wire _513;
    wire [8:0] _516;
    wire [8:0] _517;
    wire [8:0] _518;
    wire [8:0] _520;
    wire [8:0] _33;
    reg [8:0] _438;
    wire _571;
    wire [8:0] _573;
    wire [8:0] _570;
    wire [8:0] _574;
    wire [8:0] _568;
    wire _565;
    wire [8:0] _567;
    wire [3:0] _563;
    wire _564;
    wire [8:0] _569;
    wire _562;
    wire [8:0] _575;
    wire [8:0] _514;
    wire [8:0] _515;
    wire [15:0] _556;
    wire _557;
    wire _558;
    wire [15:0] _552;
    wire _553;
    wire _554;
    wire _549;
    wire _548;
    wire _547;
    wire _546;
    wire _545;
    wire _544;
    wire _543;
    wire _542;
    reg _550;
    wire _538;
    wire _537;
    wire _536;
    wire _535;
    wire _534;
    wire _533;
    wire _532;
    wire _531;
    reg _539;
    wire _540;
    wire [3:0] _529;
    wire _530;
    wire _541;
    wire [3:0] _527;
    wire _528;
    wire _551;
    wire [3:0] _525;
    wire _526;
    wire _555;
    wire _524;
    wire _559;
    wire _522;
    wire _560;
    wire [8:0] _576;
    wire [8:0] _34;
    reg [8:0] _441;
    wire [8:0] _577;
    wire [8:0] _578;
    wire _201;
    wire [3:0] _198;
    wire _199;
    wire _200;
    wire _202;
    wire _209;
    wire [3:0] _132;
    wire _133;
    wire _134;
    wire _167;
    wire _196;
    wire [14:0] _899;
    wire [15:0] _900;
    wire [7:0] _36;
    wire [8:0] _585;
    wire [7:0] _587;
    wire [7:0] _588;
    wire [7:0] _589;
    wire [7:0] _591;
    wire [7:0] _37;
    reg [7:0] _97;
    wire [8:0] _584;
    wire [8:0] _586;
    wire _894;
    wire [14:0] _893;
    wire [15:0] _895;
    wire [15:0] _39;
    wire [11:0] _829;
    wire [15:0] _830;
    wire [2:0] _827;
    wire _828;
    wire [15:0] _831;
    wire [15:0] _825;
    wire [7:0] _820;
    wire [15:0] _821;
    wire [15:0] _819;
    wire [15:0] _822;
    wire _811;
    wire [1:0] _812;
    wire [3:0] _813;
    wire [7:0] _814;
    wire [15:0] _815;
    wire [15:0] _816;
    wire [15:0] _807;
    wire [15:0] _805;
    wire [15:0] _803;
    wire [15:0] _801;
    wire [15:0] _799;
    wire [14:0] _796;
    wire [15:0] _797;
    wire [14:0] _793;
    wire [15:0] _794;
    wire _655;
    wire [2:0] _653;
    wire _654;
    wire _656;
    wire [7:0] _566;
    wire [15:0] _649;
    wire _650;
    wire _651;
    wire [16:0] _643;
    wire [16:0] _642;
    wire [16:0] _644;
    wire _645;
    wire [16:0] _638;
    wire [16:0] _637;
    wire [16:0] _639;
    wire _640;
    wire _635;
    wire _633;
    wire _631;
    wire _629;
    wire _628;
    wire _630;
    wire _626;
    wire _632;
    wire [3:0] _623;
    wire _624;
    wire _634;
    wire [3:0] _621;
    wire _622;
    wire _636;
    wire _620;
    wire _641;
    wire _618;
    wire _646;
    wire _164;
    wire _165;
    wire _162;
    wire _160;
    wire _159;
    wire _158;
    wire _157;
    wire _156;
    wire _155;
    wire _154;
    wire _153;
    wire [2:0] _152;
    reg _161;
    wire _163;
    wire _149;
    wire _148;
    wire _147;
    wire _146;
    wire _145;
    wire _144;
    wire _143;
    wire _142;
    wire [2:0] _137;
    reg _150;
    wire _151;
    wire [4:0] _135;
    wire [1:0] _136;
    reg _166;
    wire _613;
    wire _193;
    wire _194;
    wire _191;
    wire _189;
    wire _188;
    wire _187;
    wire _186;
    wire _185;
    wire _184;
    wire _183;
    wire _592;
    wire [7:0] _593;
    wire [7:0] _594;
    wire [7:0] _595;
    wire [7:0] _40;
    reg [7:0] _106;
    wire _182;
    wire [2:0] _181;
    reg _190;
    wire _192;
    wire _178;
    wire _177;
    wire _176;
    wire _175;
    wire _174;
    wire _173;
    wire _172;
    wire [7:0] _141;
    wire _171;
    wire [2:0] _170;
    reg _179;
    wire _180;
    wire [4:0] _168;
    wire [1:0] _169;
    reg _195;
    wire _614;
    wire _609;
    wire _610;
    wire _607;
    wire _611;
    wire _605;
    wire _612;
    wire _603;
    wire _615;
    wire [3:0] _600;
    wire _601;
    wire _647;
    wire _599;
    wire _652;
    wire _597;
    wire _657;
    wire _658;
    wire _659;
    wire _660;
    wire _41;
    reg _140;
    wire _787;
    wire _788;
    wire [15:0] _790;
    wire [14:0] _785;
    wire [15:0] _786;
    wire [15:0] _791;
    wire [7:0] _782;
    wire [7:0] _781;
    wire [15:0] _783;
    wire [15:0] _779;
    wire _777;
    wire [15:0] _780;
    wire _775;
    wire [15:0] _784;
    wire _773;
    wire [15:0] _792;
    wire _771;
    wire [15:0] _795;
    wire _769;
    wire [15:0] _798;
    wire _767;
    wire [15:0] _800;
    wire _765;
    wire [15:0] _802;
    wire _763;
    wire [15:0] _804;
    wire _761;
    wire [15:0] _806;
    wire _759;
    wire [15:0] _808;
    wire _757;
    wire [15:0] _809;
    wire [14:0] _750;
    wire [15:0] _751;
    wire [14:0] _748;
    wire [15:0] _749;
    wire [15:0] _752;
    wire [14:0] _745;
    wire [15:0] _746;
    wire [14:0] _742;
    wire [15:0] _743;
    wire [6:0] _739;
    wire _328;
    wire _327;
    wire _326;
    wire _329;
    wire _325;
    wire _330;
    wire _320;
    wire _319;
    wire _318;
    wire [3:0] _43;
    wire _317;
    wire [1:0] _313;
    reg _321;
    wire _331;
    wire [7:0] _740;
    wire _710;
    wire [15:0] _833;
    wire [15:0] _834;
    wire [15:0] _835;
    wire _662;
    wire [15:0] _663;
    wire [15:0] _664;
    wire [15:0] _836;
    wire [15:0] _838;
    wire [15:0] _44;
    reg [15:0] _261;
    wire _844;
    wire [15:0] _845;
    wire [15:0] _846;
    wire [15:0] _847;
    wire _840;
    wire [15:0] _841;
    wire [15:0] _842;
    wire [15:0] _848;
    wire [15:0] _850;
    wire [15:0] _45;
    reg [15:0] _264;
    wire _856;
    wire [15:0] _857;
    wire [15:0] _858;
    wire [15:0] _859;
    wire _852;
    wire [15:0] _853;
    wire [15:0] _854;
    wire [15:0] _860;
    wire [15:0] _862;
    wire [15:0] _46;
    reg [15:0] _267;
    reg [15:0] _324;
    wire [7:0] _738;
    wire [15:0] _741;
    wire _737;
    wire [15:0] _744;
    wire [15:0] _747;
    wire _312;
    wire [15:0] _753;
    wire [7:0] _48;
    wire [7:0] _50;
    wire [7:0] _734;
    wire [15:0] _735;
    wire [15:0] _731;
    wire [3:0] _727;
    wire _728;
    wire [15:0] _732;
    wire _726;
    wire [15:0] _736;
    wire _724;
    wire [15:0] _754;
    wire _722;
    wire [15:0] _755;
    wire _720;
    wire [15:0] _810;
    wire _718;
    wire [15:0] _817;
    wire _716;
    wire [15:0] _823;
    wire _714;
    wire [15:0] _826;
    wire _712;
    wire [15:0] _832;
    wire _505;
    wire _707;
    wire [1:0] _708;
    wire _876;
    wire [15:0] _877;
    wire [2:0] _703;
    wire _704;
    wire _702;
    wire _705;
    wire _697;
    wire [3:0] _616;
    wire _695;
    wire _691;
    wire _692;
    wire _688;
    wire _689;
    wire _52;
    wire _54;
    wire _56;
    wire _205;
    wire _204;
    wire _206;
    wire _207;
    wire _208;
    wire _203;
    wire _685;
    wire _686;
    wire _683;
    wire _682;
    wire _684;
    wire _680;
    wire _687;
    wire _678;
    wire _690;
    wire _676;
    wire _693;
    wire _674;
    wire _696;
    wire _672;
    wire _698;
    wire _670;
    wire _699;
    wire _668;
    wire _700;
    wire _666;
    wire _706;
    wire [15:0] _878;
    wire [15:0] _879;
    wire [1:0] _323;
    wire _863;
    wire _864;
    wire [1:0] _865;
    wire [1:0] _867;
    wire [1:0] _57;
    reg [1:0] _88;
    wire _872;
    wire [15:0] _873;
    wire _322;
    wire _868;
    wire _869;
    wire _870;
    wire _58;
    reg _91;
    wire [15:0] _874;
    wire [15:0] _880;
    wire [15:0] _882;
    wire [15:0] _59;
    reg [15:0] _270;
    wire [1:0] _347;
    reg [15:0] _419;
    wire [2:0] _884;
    wire _885;
    wire _883;
    wire _886;
    wire [15:0] _887;
    wire _61;
    wire [15:0] _888;
    wire [15:0] _62;
    reg [15:0] _274;
    wire [15:0] _896;
    wire [15:0] _890;
    wire [15:0] _892;
    wire _582;
    wire _580;
    wire _579;
    wire _581;
    wire _583;
    wire [15:0] _897;
    wire _239;
    wire _237;
    wire _240;
    wire [15:0] _898;
    wire [2:0] _218;
    wire _235;
    wire [3:0] _131;
    wire _217;
    wire _233;
    wire _236;
    wire [15:0] _901;
    wire [15:0] _902;
    wire [15:0] _904;
    wire [15:0] _63;
    reg [15:0] _127;
    wire _129;
    wire [15:0] _65;
    wire _123;
    wire _124;
    wire _130;
    wire _197;
    wire _210;
    wire _121;
    wire _118;
    wire gnd;
    wire _905;
    wire _66;
    reg _94;
    wire _68;
    wire _120;
    wire _906;
    wire _907;
    wire _908;
    wire _909;
    wire _70;
    wire _910;
    wire _911;
    wire _71;
    reg _100;
    wire _73;
    wire _116;
    wire vdd;
    wire _75;
    wire _84;
    wire _77;
    wire [7:0] _79;
    wire [7:0] _912;
    wire [7:0] _913;
    wire [7:0] _914;
    wire _81;
    wire [7:0] _916;
    wire [7:0] _82;
    reg [7:0] _103;
    wire _115;
    wire _117;
    wire _119;
    wire _122;
    wire _211;
    wire _506;
    wire [8:0] _918;
    assign _113 = { _88,
                    _91,
                    _94,
                    _97,
                    _100,
                    _103,
                    _106,
                    _109,
                    _112 };
    assign _250 = 1'b0;
    assign _227 = _123 | _109;
    assign _221 = 3'b011;
    assign _222 = _218 == _221;
    assign _219 = 3'b010;
    assign _220 = _218 == _219;
    assign _223 = _220 | _222;
    assign _224 = _217 & _223;
    assign _212 = _65[0:0];
    assign _213 = ~ _212;
    assign _214 = _199 & _213;
    assign _215 = _133 | _214;
    assign _225 = _215 | _224;
    assign _226 = ~ _225;
    assign _228 = _226 & _227;
    assign _229 = _211 ? _228 : _109;
    assign _230 = _119 ? _229 : _109;
    assign _232 = _81 ? gnd : _230;
    assign _2 = _232;
    always @(posedge _77 or posedge _84) begin
        if (_84)
            _109 <= _250;
        else
            _109 <= _2;
    end
    assign _245 = _112 | _129;
    assign _242 = _211 & _123;
    assign _241 = _236 | _240;
    assign _243 = _241 | _242;
    assign _244 = ~ _243;
    assign _246 = _244 & _245;
    assign _247 = _119 ? _246 : _112;
    assign _248 = _81 ? gnd : _247;
    assign _3 = _248;
    always @(posedge _77 or posedge _84) begin
        if (_84)
            _112 <= _250;
        else
            _112 <= _3;
    end
    assign _253 = _123 & _112;
    assign _254 = _253 & _109;
    assign _255 = _254 ? vdd : _252;
    assign _256 = _211 ? _255 : _252;
    assign _5 = clr_late;
    assign _252 = _5 ? gnd : _251;
    assign _257 = _119 ? _256 : _252;
    assign _258 = _81 ? gnd : _257;
    assign _6 = _258;
    always @(posedge _77 or posedge _84) begin
        if (_84)
            _251 <= _250;
        else
            _251 <= _6;
    end
    assign _271 = { _261,
                    _264,
                    _267,
                    _270 };
    assign _276 = 4'b0000;
    assign _287 = _65[3:0];
    assign _288 = _287 & _284;
    assign _285 = ~ _284;
    assign _286 = _277 & _285;
    assign _289 = _286 | _288;
    assign _281 = 2'b01;
    assign _280 = _65[9:8];
    assign _282 = _280 == _281;
    assign _278 = 4'b1010;
    assign _279 = _131 == _278;
    assign _283 = _279 & _282;
    assign _290 = _283 ? _289 : _277;
    assign _291 = _211 ? _290 : _277;
    assign _292 = _119 ? _291 : _277;
    assign _294 = _81 ? _276 : _292;
    assign _12 = _294;
    always @(posedge _77 or posedge _84) begin
        if (_84)
            _277 <= _276;
        else
            _277 <= _12;
    end
    assign _15 = oinit;
    assign _428 = _65[3:0];
    assign _429 = _428 & _284;
    assign _426 = ~ _284;
    assign _427 = _297 & _426;
    assign _430 = _427 | _429;
    assign _424 = _297 ^ _284;
    assign _420 = _419[3:0];
    assign _421 = _420 & _284;
    assign _284 = _65[7:4];
    assign _417 = ~ _284;
    assign _418 = _297 & _417;
    assign _422 = _418 | _421;
    assign _415 = 2'b11;
    assign _416 = _410 == _415;
    assign _423 = _416 ? _422 : _297;
    assign _413 = 2'b10;
    assign _414 = _410 == _413;
    assign _425 = _414 ? _424 : _423;
    assign _411 = 2'b00;
    assign _410 = _65[9:8];
    assign _412 = _410 == _411;
    assign _431 = _412 ? _430 : _425;
    assign _404 = _346[0:0];
    assign _403 = _347 == _411;
    assign _405 = _403 ? gnd : _404;
    assign _400 = _346[1:1];
    assign _399 = _347 == _281;
    assign _401 = _399 ? gnd : _400;
    assign _396 = _346[2:2];
    assign _395 = _347 == _413;
    assign _397 = _395 ? gnd : _396;
    assign _392 = _346[3:3];
    assign _391 = _347 == _415;
    assign _393 = _391 ? gnd : _392;
    assign _406 = { _393,
                    _397,
                    _401,
                    _405 };
    assign _386 = _346[0:0];
    assign _385 = _347 == _411;
    assign _387 = _385 ? vdd : _386;
    assign _382 = _346[1:1];
    assign _381 = _347 == _281;
    assign _383 = _381 ? vdd : _382;
    assign _378 = _346[2:2];
    assign _377 = _347 == _413;
    assign _379 = _377 ? vdd : _378;
    assign _374 = _346[3:3];
    assign _373 = _347 == _415;
    assign _375 = _373 ? vdd : _374;
    assign _388 = { _375,
                    _379,
                    _383,
                    _387 };
    assign _368 = _346[0:0];
    assign _367 = _347 == _411;
    assign _369 = _367 ? _356 : _368;
    assign _364 = _346[1:1];
    assign _363 = _347 == _281;
    assign _365 = _363 ? _356 : _364;
    assign _360 = _346[2:2];
    assign _359 = _347 == _413;
    assign _361 = _359 ? _356 : _360;
    assign _354 = _297[3:3];
    assign _353 = _297[2:2];
    assign _352 = _297[1:1];
    assign _351 = _297[0:0];
    always @* begin
        case (_347)
        0:
            _355 <= _351;
        1:
            _355 <= _352;
        2:
            _355 <= _353;
        default:
            _355 <= _354;
        endcase
    end
    assign _356 = ~ _355;
    assign _350 = _346[3:3];
    assign _349 = _347 == _415;
    assign _357 = _349 ? _356 : _350;
    assign _370 = { _357,
                    _361,
                    _365,
                    _369 };
    assign _343 = _297[0:0];
    assign _342 = _313 == _411;
    assign _344 = _342 ? _331 : _343;
    assign _339 = _297[1:1];
    assign _338 = _313 == _281;
    assign _340 = _338 ? _331 : _339;
    assign _335 = _297[2:2];
    assign _334 = _313 == _413;
    assign _336 = _334 ? _331 : _335;
    assign _316 = _297[3:3];
    assign _315 = _313 == _415;
    assign _332 = _315 ? _331 : _316;
    assign _345 = { _332,
                    _336,
                    _340,
                    _344 };
    assign _346 = _312 ? _345 : _297;
    assign _310 = _304 == _415;
    assign _371 = _310 ? _370 : _346;
    assign _308 = _304 == _413;
    assign _389 = _308 ? _388 : _371;
    assign _304 = _65[3:2];
    assign _306 = _304 == _281;
    assign _407 = _306 ? _406 : _389;
    assign _302 = 4'b1100;
    assign _303 = _131 == _302;
    assign _408 = _303 ? _407 : _297;
    assign _300 = 4'b1011;
    assign _301 = _131 == _300;
    assign _409 = _301 ? _407 : _408;
    assign _299 = _131 == _278;
    assign _432 = _299 ? _431 : _409;
    assign _433 = _211 ? _432 : _297;
    assign _434 = _119 ? _433 : _297;
    assign _435 = _81 ? _15 : _434;
    assign _16 = _435;
    always @(posedge _77 or posedge _84) begin
        if (_84)
            _297 <= _276;
        else
            _297 <= _16;
    end
    assign _443 = 3'b001;
    assign _444 = _218 == _443;
    assign _442 = _211 & _217;
    assign _445 = _442 & _444;
    assign _453 = 8'b00000000;
    assign _449 = _65[9:8];
    assign _451 = _449 == _413;
    assign _452 = _448 & _451;
    assign _474 = _452 ? _473 : _453;
    assign _475 = _65[9:8];
    assign _477 = _475 == _281;
    assign _478 = _448 & _477;
    assign _480 = _478 ? _473 : _453;
    assign _472 = _468 & _466;
    assign _471 = _468 & _464;
    assign _470 = _468 & _461;
    assign _468 = ~ _455;
    assign _469 = _468 & _458;
    assign _466 = _463 & _460;
    assign _467 = _455 & _466;
    assign _463 = ~ _456;
    assign _464 = _463 & _457;
    assign _465 = _455 & _464;
    assign _460 = ~ _457;
    assign _461 = _456 & _460;
    assign _462 = _455 & _461;
    assign _457 = _454[0:0];
    assign _456 = _454[1:1];
    assign _458 = _456 & _457;
    assign _454 = _65[2:0];
    assign _455 = _454[2:2];
    assign _459 = _455 & _458;
    assign _473 = { _459,
                    _462,
                    _465,
                    _467,
                    _469,
                    _470,
                    _471,
                    _472 };
    assign _481 = _65[9:8];
    assign _483 = _481 == _411;
    assign _446 = 4'b1110;
    assign _447 = _131 == _446;
    assign _448 = _211 & _447;
    assign _484 = _448 & _483;
    assign _486 = _484 ? _473 : _453;
    assign _487 = _324[7:0];
    assign _490 = ~ _52;
    assign _488 = _211 & _199;
    assign _489 = _488 & _203;
    assign _491 = _489 & _490;
    assign _492 = _211 & _199;
    assign _493 = _492 & _203;
    assign _494 = _493 & _52;
    assign _495 = _211 & _199;
    assign _496 = _495 & _206;
    assign _497 = _496 & _54;
    assign _501 = ~ _206;
    assign _499 = ~ _203;
    assign _498 = _211 & _199;
    assign _500 = _498 & _499;
    assign _502 = _500 & _501;
    assign _503 = _502 & _56;
    assign _507 = _506 & _322;
    assign _917 = _419[8:0];
    assign _32 = entry;
    assign _572 = _419[8:0];
    assign _437 = 9'b000000000;
    assign _510 = _65[10:9];
    assign _512 = _510 == _281;
    assign _508 = 4'b0001;
    assign _509 = _131 == _508;
    assign _513 = _509 & _512;
    assign _516 = _513 ? _515 : _438;
    assign _517 = _211 ? _516 : _438;
    assign _518 = _119 ? _517 : _438;
    assign _520 = _81 ? _437 : _518;
    assign _33 = _520;
    always @(posedge _77 or posedge _84) begin
        if (_84)
            _438 <= _437;
        else
            _438 <= _33;
    end
    assign _571 = _65[9:9];
    assign _573 = _571 ? _572 : _438;
    assign _570 = _65[8:0];
    assign _574 = _322 ? _573 : _570;
    assign _568 = { _322,
                    _566 };
    assign _565 = _441[8:8];
    assign _567 = { _565,
                    _566 };
    assign _563 = 4'b0010;
    assign _564 = _131 == _563;
    assign _569 = _564 ? _568 : _567;
    assign _562 = _131 == _508;
    assign _575 = _562 ? _574 : _569;
    assign _514 = 9'b000000001;
    assign _515 = _441 + _514;
    assign _556 = 16'b0000000000000001;
    assign _557 = _324 == _556;
    assign _558 = ~ _557;
    assign _552 = 16'b0000000000000000;
    assign _553 = _324 == _552;
    assign _554 = _553 ^ _322;
    assign _549 = _141[7:7];
    assign _548 = _141[6:6];
    assign _547 = _141[5:5];
    assign _546 = _141[4:4];
    assign _545 = _141[3:3];
    assign _544 = _141[2:2];
    assign _543 = _141[1:1];
    assign _542 = _141[0:0];
    always @* begin
        case (_218)
        0:
            _550 <= _542;
        1:
            _550 <= _543;
        2:
            _550 <= _544;
        3:
            _550 <= _545;
        4:
            _550 <= _546;
        5:
            _550 <= _547;
        6:
            _550 <= _548;
        default:
            _550 <= _549;
        endcase
    end
    assign _538 = _141[7:7];
    assign _537 = _141[6:6];
    assign _536 = _141[5:5];
    assign _535 = _141[4:4];
    assign _534 = _141[3:3];
    assign _533 = _141[2:2];
    assign _532 = _141[1:1];
    assign _531 = _141[0:0];
    always @* begin
        case (_218)
        0:
            _539 <= _531;
        1:
            _539 <= _532;
        2:
            _539 <= _533;
        3:
            _539 <= _534;
        4:
            _539 <= _535;
        5:
            _539 <= _536;
        6:
            _539 <= _537;
        default:
            _539 <= _538;
        endcase
    end
    assign _540 = ~ _539;
    assign _529 = 4'b0101;
    assign _530 = _131 == _529;
    assign _541 = _530 ? _540 : gnd;
    assign _527 = 4'b0100;
    assign _528 = _131 == _527;
    assign _551 = _528 ? _550 : _541;
    assign _525 = 4'b0011;
    assign _526 = _131 == _525;
    assign _555 = _526 ? _554 : _551;
    assign _524 = _131 == _563;
    assign _559 = _524 ? _558 : _555;
    assign _522 = _131 == _508;
    assign _560 = _522 ? vdd : _559;
    assign _576 = _560 ? _575 : _515;
    assign _34 = _578;
    always @(posedge _77 or posedge _84) begin
        if (_84)
            _441 <= _437;
        else
            _441 <= _34;
    end
    assign _577 = _211 ? _576 : _441;
    assign _578 = _81 ? _32 : _577;
    assign _201 = _65[0:0];
    assign _198 = 4'b1101;
    assign _199 = _131 == _198;
    assign _200 = ~ _199;
    assign _202 = _200 | _201;
    assign _209 = _202 | _208;
    assign _132 = 4'b1001;
    assign _133 = _131 == _132;
    assign _134 = ~ _133;
    assign _167 = _134 | _166;
    assign _196 = _167 | _195;
    assign _899 = _274[15:1];
    assign _900 = { gnd,
                    _899 };
    assign _36 = frac;
    assign _585 = { gnd,
                    _36 };
    assign _587 = _586[7:0];
    assign _588 = _583 ? _587 : _97;
    assign _589 = _119 ? _588 : _97;
    assign _591 = _81 ? _453 : _589;
    assign _37 = _591;
    always @(posedge _77 or posedge _84) begin
        if (_84)
            _97 <= _453;
        else
            _97 <= _37;
    end
    assign _584 = { gnd,
                    _97 };
    assign _586 = _584 + _585;
    assign _894 = _586[8:8];
    assign _893 = 15'b000000000000000;
    assign _895 = { _893,
                    _894 };
    assign _39 = p_wd;
    assign _829 = 12'b000000000000;
    assign _830 = { _829,
                    _43 };
    assign _827 = 3'b101;
    assign _828 = _218 == _827;
    assign _831 = _828 ? _127 : _830;
    assign _825 = _324 - _556;
    assign _820 = _324[7:0];
    assign _821 = { _566,
                    _820 };
    assign _819 = { _453,
                    _566 };
    assign _822 = _322 ? _821 : _819;
    assign _811 = _566[7:7];
    assign _812 = { _811,
                    _811 };
    assign _813 = { _812,
                    _812 };
    assign _814 = { _813,
                    _813 };
    assign _815 = { _814,
                    _566 };
    assign _816 = _324 + _815;
    assign _807 = _644[15:0];
    assign _805 = _639[15:0];
    assign _803 = _324 & _419;
    assign _801 = _324 | _419;
    assign _799 = _324 ^ _419;
    assign _796 = _419[14:0];
    assign _797 = { _796,
                    gnd };
    assign _793 = _419[15:1];
    assign _794 = { gnd,
                    _793 };
    assign _655 = _65[0:0];
    assign _653 = 3'b111;
    assign _654 = _218 == _653;
    assign _656 = _654 ? _655 : _140;
    assign _566 = _65[7:0];
    assign _649 = { _453,
                    _566 };
    assign _650 = _324 == _649;
    assign _651 = _322 ? _650 : _140;
    assign _643 = { gnd,
                    _419 };
    assign _642 = { gnd,
                    _324 };
    assign _644 = _642 + _643;
    assign _645 = _644[16:16];
    assign _638 = { gnd,
                    _419 };
    assign _637 = { gnd,
                    _324 };
    assign _639 = _637 - _638;
    assign _640 = _639[16:16];
    assign _635 = _419[15:15];
    assign _633 = _419[0:0];
    assign _631 = _324 == _419;
    assign _629 = _324 < _419;
    assign _628 = _616 == _302;
    assign _630 = _628 ? _629 : _140;
    assign _626 = _616 == _300;
    assign _632 = _626 ? _631 : _630;
    assign _623 = 4'b0111;
    assign _624 = _616 == _623;
    assign _634 = _624 ? _633 : _632;
    assign _621 = 4'b0110;
    assign _622 = _616 == _621;
    assign _636 = _622 ? _635 : _634;
    assign _620 = _616 == _563;
    assign _641 = _620 ? _640 : _636;
    assign _618 = _616 == _508;
    assign _646 = _618 ? _645 : _641;
    assign _164 = ~ _161;
    assign _165 = _164 & _150;
    assign _162 = ~ _150;
    assign _160 = _106[7:7];
    assign _159 = _106[6:6];
    assign _158 = _106[5:5];
    assign _157 = _106[4:4];
    assign _156 = _106[3:3];
    assign _155 = _106[2:2];
    assign _154 = _106[1:1];
    assign _153 = _106[0:0];
    assign _152 = _135[4:2];
    always @* begin
        case (_152)
        0:
            _161 <= _153;
        1:
            _161 <= _154;
        2:
            _161 <= _155;
        3:
            _161 <= _156;
        4:
            _161 <= _157;
        5:
            _161 <= _158;
        6:
            _161 <= _159;
        default:
            _161 <= _160;
        endcase
    end
    assign _163 = _161 & _162;
    assign _149 = _141[7:7];
    assign _148 = _141[6:6];
    assign _147 = _141[5:5];
    assign _146 = _141[4:4];
    assign _145 = _141[3:3];
    assign _144 = _141[2:2];
    assign _143 = _141[1:1];
    assign _142 = _141[0:0];
    assign _137 = _135[4:2];
    always @* begin
        case (_137)
        0:
            _150 <= _142;
        1:
            _150 <= _143;
        2:
            _150 <= _144;
        3:
            _150 <= _145;
        4:
            _150 <= _146;
        5:
            _150 <= _147;
        6:
            _150 <= _148;
        default:
            _150 <= _149;
        endcase
    end
    assign _151 = ~ _150;
    assign _135 = _65[9:5];
    assign _136 = _135[1:0];
    always @* begin
        case (_136)
        0:
            _166 <= _151;
        1:
            _166 <= _150;
        2:
            _166 <= _163;
        default:
            _166 <= _165;
        endcase
    end
    assign _613 = ~ _166;
    assign _193 = ~ _190;
    assign _194 = _193 & _179;
    assign _191 = ~ _179;
    assign _189 = _106[7:7];
    assign _188 = _106[6:6];
    assign _187 = _106[5:5];
    assign _186 = _106[4:4];
    assign _185 = _106[3:3];
    assign _184 = _106[2:2];
    assign _183 = _106[1:1];
    assign _592 = ~ _120;
    assign _593 = _592 ? _141 : _106;
    assign _594 = _119 ? _593 : _106;
    assign _595 = _81 ? _141 : _594;
    assign _40 = _595;
    always @(posedge _77 or posedge _84) begin
        if (_84)
            _106 <= _453;
        else
            _106 <= _40;
    end
    assign _182 = _106[0:0];
    assign _181 = _168[4:2];
    always @* begin
        case (_181)
        0:
            _190 <= _182;
        1:
            _190 <= _183;
        2:
            _190 <= _184;
        3:
            _190 <= _185;
        4:
            _190 <= _186;
        5:
            _190 <= _187;
        6:
            _190 <= _188;
        default:
            _190 <= _189;
        endcase
    end
    assign _192 = _190 & _191;
    assign _178 = _141[7:7];
    assign _177 = _141[6:6];
    assign _176 = _141[5:5];
    assign _175 = _141[4:4];
    assign _174 = _141[3:3];
    assign _173 = _141[2:2];
    assign _172 = _141[1:1];
    assign _141 = { _140,
                    _52,
                    _56,
                    _129,
                    _43 };
    assign _171 = _141[0:0];
    assign _170 = _168[4:2];
    always @* begin
        case (_170)
        0:
            _179 <= _171;
        1:
            _179 <= _172;
        2:
            _179 <= _173;
        3:
            _179 <= _174;
        4:
            _179 <= _175;
        5:
            _179 <= _176;
        6:
            _179 <= _177;
        default:
            _179 <= _178;
        endcase
    end
    assign _180 = ~ _179;
    assign _168 = _65[4:0];
    assign _169 = _168[1:0];
    always @* begin
        case (_169)
        0:
            _195 <= _180;
        1:
            _195 <= _179;
        2:
            _195 <= _192;
        default:
            _195 <= _194;
        endcase
    end
    assign _614 = _195 & _613;
    assign _609 = _131 == _198;
    assign _610 = _609 ? _208 : _140;
    assign _607 = _131 == _302;
    assign _611 = _607 ? _331 : _610;
    assign _605 = _131 == _300;
    assign _612 = _605 ? _331 : _611;
    assign _603 = _131 == _132;
    assign _615 = _603 ? _614 : _612;
    assign _600 = 4'b1000;
    assign _601 = _131 == _600;
    assign _647 = _601 ? _646 : _615;
    assign _599 = _131 == _623;
    assign _652 = _599 ? _651 : _647;
    assign _597 = _131 == _276;
    assign _657 = _597 ? _656 : _652;
    assign _658 = _211 ? _657 : _140;
    assign _659 = _119 ? _658 : _140;
    assign _660 = _81 ? gnd : _659;
    assign _41 = _660;
    always @(posedge _77 or posedge _84) begin
        if (_84)
            _140 <= _250;
        else
            _140 <= _41;
    end
    assign _787 = _324[0:0];
    assign _788 = _787 ^ _140;
    assign _790 = _788 ? _419 : _552;
    assign _785 = _324[15:1];
    assign _786 = { gnd,
                    _785 };
    assign _791 = _786 ^ _790;
    assign _782 = _419[15:8];
    assign _781 = _419[7:0];
    assign _783 = { _781,
                    _782 };
    assign _779 = ~ _419;
    assign _777 = _616 == _278;
    assign _780 = _777 ? _779 : _552;
    assign _775 = _616 == _132;
    assign _784 = _775 ? _783 : _780;
    assign _773 = _616 == _600;
    assign _792 = _773 ? _791 : _784;
    assign _771 = _616 == _623;
    assign _795 = _771 ? _794 : _792;
    assign _769 = _616 == _621;
    assign _798 = _769 ? _797 : _795;
    assign _767 = _616 == _529;
    assign _800 = _767 ? _799 : _798;
    assign _765 = _616 == _527;
    assign _802 = _765 ? _801 : _800;
    assign _763 = _616 == _525;
    assign _804 = _763 ? _803 : _802;
    assign _761 = _616 == _563;
    assign _806 = _761 ? _805 : _804;
    assign _759 = _616 == _508;
    assign _808 = _759 ? _807 : _806;
    assign _757 = _616 == _276;
    assign _809 = _757 ? _419 : _808;
    assign _750 = _324[14:0];
    assign _751 = { _750,
                    gnd };
    assign _748 = _324[15:1];
    assign _749 = { gnd,
                    _748 };
    assign _752 = _322 ? _751 : _749;
    assign _745 = _324[14:0];
    assign _746 = { _745,
                    _331 };
    assign _742 = _324[15:1];
    assign _743 = { _331,
                    _742 };
    assign _739 = _324[7:1];
    assign _328 = _324[15:15];
    assign _327 = _324[7:7];
    assign _326 = _65[7:7];
    assign _329 = _326 ? _328 : _327;
    assign _325 = _324[0:0];
    assign _330 = _322 ? _329 : _325;
    assign _320 = _43[3:3];
    assign _319 = _43[2:2];
    assign _318 = _43[1:1];
    assign _43 = in;
    assign _317 = _43[0:0];
    assign _313 = _65[5:4];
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
    assign _331 = _312 ? _330 : _321;
    assign _740 = { _331,
                    _739 };
    assign _710 = _708 == _415;
    assign _833 = _710 ? _832 : _664;
    assign _834 = _706 ? _833 : _664;
    assign _835 = _211 ? _834 : _664;
    assign _662 = _88 == _415;
    assign _663 = _662 ? _65 : _261;
    assign _664 = _91 ? _663 : _261;
    assign _836 = _119 ? _835 : _664;
    assign _838 = _81 ? _552 : _836;
    assign _44 = _838;
    always @(posedge _77 or posedge _84) begin
        if (_84)
            _261 <= _552;
        else
            _261 <= _44;
    end
    assign _844 = _708 == _413;
    assign _845 = _844 ? _832 : _842;
    assign _846 = _706 ? _845 : _842;
    assign _847 = _211 ? _846 : _842;
    assign _840 = _88 == _413;
    assign _841 = _840 ? _65 : _264;
    assign _842 = _91 ? _841 : _264;
    assign _848 = _119 ? _847 : _842;
    assign _850 = _81 ? _552 : _848;
    assign _45 = _850;
    always @(posedge _77 or posedge _84) begin
        if (_84)
            _264 <= _552;
        else
            _264 <= _45;
    end
    assign _856 = _708 == _281;
    assign _857 = _856 ? _832 : _854;
    assign _858 = _706 ? _857 : _854;
    assign _859 = _211 ? _858 : _854;
    assign _852 = _88 == _281;
    assign _853 = _852 ? _65 : _267;
    assign _854 = _91 ? _853 : _267;
    assign _860 = _119 ? _859 : _854;
    assign _862 = _81 ? _552 : _860;
    assign _46 = _862;
    always @(posedge _77 or posedge _84) begin
        if (_84)
            _267 <= _552;
        else
            _267 <= _46;
    end
    always @* begin
        case (_323)
        0:
            _324 <= _270;
        1:
            _324 <= _267;
        2:
            _324 <= _264;
        default:
            _324 <= _261;
        endcase
    end
    assign _738 = _324[15:8];
    assign _741 = { _738,
                    _740 };
    assign _737 = _65[7:7];
    assign _744 = _737 ? _743 : _741;
    assign _747 = _322 ? _746 : _744;
    assign _312 = _131 == _300;
    assign _753 = _312 ? _752 : _747;
    assign _48 = up_data;
    assign _50 = tx_data;
    assign _734 = _206 ? _48 : _50;
    assign _735 = { _453,
                    _734 };
    assign _731 = _419 + _556;
    assign _727 = 4'b1111;
    assign _728 = _131 == _727;
    assign _732 = _728 ? _731 : _552;
    assign _726 = _131 == _198;
    assign _736 = _726 ? _735 : _732;
    assign _724 = _131 == _302;
    assign _754 = _724 ? _753 : _736;
    assign _722 = _131 == _300;
    assign _755 = _722 ? _753 : _754;
    assign _720 = _131 == _600;
    assign _810 = _720 ? _809 : _755;
    assign _718 = _131 == _623;
    assign _817 = _718 ? _816 : _810;
    assign _716 = _131 == _621;
    assign _823 = _716 ? _822 : _817;
    assign _714 = _131 == _563;
    assign _826 = _714 ? _825 : _823;
    assign _712 = _131 == _276;
    assign _832 = _712 ? _831 : _826;
    assign _505 = _131 == _727;
    assign _707 = _217 | _505;
    assign _708 = _707 ? _347 : _323;
    assign _876 = _708 == _411;
    assign _877 = _876 ? _832 : _874;
    assign _703 = 3'b110;
    assign _704 = _218 == _703;
    assign _702 = _218 == _827;
    assign _705 = _702 | _704;
    assign _697 = ~ _322;
    assign _616 = _65[7:4];
    assign _695 = _616 < _300;
    assign _691 = _65[6:6];
    assign _692 = ~ _691;
    assign _688 = _65[6:6];
    assign _689 = ~ _688;
    assign _52 = rx_nf;
    assign _54 = up_ne;
    assign _56 = tx_ne;
    assign _205 = ~ _203;
    assign _204 = _65[1:1];
    assign _206 = _204 & _205;
    assign _207 = _206 ? _54 : _56;
    assign _208 = _203 ? _52 : _207;
    assign _203 = _65[10:10];
    assign _685 = ~ _203;
    assign _686 = _685 & _208;
    assign _683 = _65[4:4];
    assign _682 = _131 == _727;
    assign _684 = _682 ? _683 : gnd;
    assign _680 = _131 == _198;
    assign _687 = _680 ? _686 : _684;
    assign _678 = _131 == _302;
    assign _690 = _678 ? _689 : _687;
    assign _676 = _131 == _300;
    assign _693 = _676 ? _692 : _690;
    assign _674 = _131 == _600;
    assign _696 = _674 ? _695 : _693;
    assign _672 = _131 == _623;
    assign _698 = _672 ? _697 : _696;
    assign _670 = _131 == _621;
    assign _699 = _670 ? vdd : _698;
    assign _668 = _131 == _563;
    assign _700 = _668 ? vdd : _699;
    assign _666 = _131 == _276;
    assign _706 = _666 ? _705 : _700;
    assign _878 = _706 ? _877 : _874;
    assign _879 = _211 ? _878 : _874;
    assign _323 = _65[9:8];
    assign _863 = ~ _322;
    assign _864 = _506 & _863;
    assign _865 = _864 ? _323 : _88;
    assign _867 = _81 ? _411 : _865;
    assign _57 = _867;
    always @(posedge _77 or posedge _84) begin
        if (_84)
            _88 <= _411;
        else
            _88 <= _57;
    end
    assign _872 = _88 == _411;
    assign _873 = _872 ? _65 : _270;
    assign _322 = _65[10:10];
    assign _868 = ~ _322;
    assign _869 = _506 & _868;
    assign _870 = _81 ? gnd : _869;
    assign _58 = _870;
    always @(posedge _77 or posedge _84) begin
        if (_84)
            _91 <= _250;
        else
            _91 <= _58;
    end
    assign _874 = _91 ? _873 : _270;
    assign _880 = _119 ? _879 : _874;
    assign _882 = _81 ? _552 : _880;
    assign _59 = _882;
    always @(posedge _77 or posedge _84) begin
        if (_84)
            _270 <= _552;
        else
            _270 <= _59;
    end
    assign _347 = _65[1:0];
    always @* begin
        case (_347)
        0:
            _419 <= _270;
        1:
            _419 <= _267;
        2:
            _419 <= _264;
        default:
            _419 <= _261;
        endcase
    end
    assign _884 = 3'b100;
    assign _885 = _218 == _884;
    assign _883 = _211 & _217;
    assign _886 = _883 & _885;
    assign _887 = _886 ? _419 : _274;
    assign _61 = p_we;
    assign _888 = _61 ? _39 : _887;
    assign _62 = _888;
    always @(posedge _77 or posedge _84) begin
        if (_84)
            _274 <= _552;
        else
            _274 <= _62;
    end
    assign _896 = _274 + _895;
    assign _890 = _127 - _556;
    assign _892 = _129 ? _552 : _890;
    assign _582 = ~ _240;
    assign _580 = ~ _236;
    assign _579 = _211 & _123;
    assign _581 = _579 & _580;
    assign _583 = _581 & _582;
    assign _897 = _583 ? _896 : _892;
    assign _239 = _218 == _221;
    assign _237 = _211 & _217;
    assign _240 = _237 & _239;
    assign _898 = _240 ? _419 : _897;
    assign _218 = _65[10:8];
    assign _235 = _218 == _219;
    assign _131 = _65[14:11];
    assign _217 = _131 == _276;
    assign _233 = _211 & _217;
    assign _236 = _233 & _235;
    assign _901 = _236 ? _900 : _898;
    assign _902 = _119 ? _901 : _127;
    assign _904 = _81 ? _552 : _902;
    assign _63 = _904;
    always @(posedge _77 or posedge _84) begin
        if (_84)
            _127 <= _552;
        else
            _127 <= _63;
    end
    assign _129 = _127 == _552;
    assign _65 = ir;
    assign _123 = _65[15:15];
    assign _124 = ~ _123;
    assign _130 = _124 | _129;
    assign _197 = _130 & _196;
    assign _210 = _197 & _209;
    assign _121 = ~ _120;
    assign _118 = ~ _81;
    assign gnd = 1'b0;
    assign _905 = _68 | _506;
    assign _66 = _905;
    always @(posedge _77 or posedge _84) begin
        if (_84)
            _94 <= _250;
        else
            _94 <= _66;
    end
    assign _68 = hmem;
    assign _120 = _68 | _94;
    assign _906 = ~ _120;
    assign _907 = _115 & _906;
    assign _908 = ~ _907;
    assign _909 = _100 & _908;
    assign _70 = step;
    assign _910 = _70 | _909;
    assign _911 = _81 ? gnd : _910;
    assign _71 = _911;
    always @(posedge _77 or posedge _84) begin
        if (_84)
            _100 <= _250;
        else
            _100 <= _71;
    end
    assign _73 = run;
    assign _116 = _73 | _100;
    assign vdd = 1'b1;
    assign _75 = rst_n;
    assign _84 = ~ _75;
    assign _77 = clk;
    assign _79 = presc;
    assign _912 = 8'b00000001;
    assign _913 = _103 - _912;
    assign _914 = _115 ? _79 : _913;
    assign _81 = erst;
    assign _916 = _81 ? _453 : _914;
    assign _82 = _916;
    always @(posedge _77 or posedge _84) begin
        if (_84)
            _103 <= _453;
        else
            _103 <= _82;
    end
    assign _115 = _103 == _453;
    assign _117 = _115 & _116;
    assign _119 = _117 & _118;
    assign _122 = _119 & _121;
    assign _211 = _122 & _210;
    assign _506 = _211 & _505;
    assign _918 = _506 ? _917 : _578;
    assign m_addr = _918;
    assign m_we = _507;
    assign m_wd = _324;
    assign tx_pop = _503;
    assign up_pop = _497;
    assign rx_push = _494;
    assign rx_drop = _491;
    assign rx_data = _487;
    assign f_clr = _486;
    assign f_set = _480;
    assign f_tgl = _474;
    assign halt = _445;
    assign pc = _441;
    assign link = _438;
    assign out = _297;
    assign oe = _277;
    assign p = _274;
    assign t = _127;
    assign regs = _271;
    assign c = _140;
    assign late = _251;
    assign dbg = _113;

endmodule
