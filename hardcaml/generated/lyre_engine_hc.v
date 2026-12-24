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
    wire _252;
    wire _229;
    wire [2:0] _223;
    wire _224;
    wire [2:0] _221;
    wire _222;
    wire _225;
    wire _226;
    wire _214;
    wire _215;
    wire _216;
    wire _217;
    wire _227;
    wire _228;
    wire _230;
    wire _231;
    wire _232;
    wire _234;
    wire _2;
    reg _109;
    wire _247;
    wire _244;
    wire _243;
    wire _245;
    wire _246;
    wire _248;
    wire _249;
    wire _250;
    wire _3;
    reg _112;
    wire _255;
    wire _256;
    wire _257;
    wire _258;
    wire _5;
    wire _254;
    wire _259;
    wire _260;
    wire _6;
    reg _253;
    wire [63:0] _273;
    wire [3:0] _278;
    wire [3:0] _289;
    wire [3:0] _290;
    wire [3:0] _287;
    wire [3:0] _288;
    wire [3:0] _291;
    wire [1:0] _283;
    wire [1:0] _282;
    wire _284;
    wire [3:0] _280;
    wire _281;
    wire _285;
    wire [3:0] _292;
    wire [3:0] _293;
    wire [3:0] _294;
    wire [3:0] _296;
    wire [3:0] _12;
    reg [3:0] _279;
    wire [3:0] _15;
    wire [3:0] _430;
    wire [3:0] _431;
    wire [3:0] _428;
    wire [3:0] _429;
    wire [3:0] _432;
    wire [3:0] _426;
    wire [3:0] _422;
    wire [3:0] _423;
    wire [3:0] _286;
    wire [3:0] _419;
    wire [3:0] _420;
    wire [3:0] _424;
    wire [1:0] _417;
    wire _418;
    wire [3:0] _425;
    wire [1:0] _415;
    wire _416;
    wire [3:0] _427;
    wire [1:0] _413;
    wire [1:0] _412;
    wire _414;
    wire [3:0] _433;
    wire _406;
    wire _405;
    wire _407;
    wire _402;
    wire _401;
    wire _403;
    wire _398;
    wire _397;
    wire _399;
    wire _394;
    wire _393;
    wire _395;
    wire [3:0] _408;
    wire _388;
    wire _387;
    wire _389;
    wire _384;
    wire _383;
    wire _385;
    wire _380;
    wire _379;
    wire _381;
    wire _376;
    wire _375;
    wire _377;
    wire [3:0] _390;
    wire _370;
    wire _369;
    wire _371;
    wire _366;
    wire _365;
    wire _367;
    wire _362;
    wire _361;
    wire _363;
    wire _356;
    wire _355;
    wire _354;
    wire _353;
    reg _357;
    wire _358;
    wire _352;
    wire _351;
    wire _359;
    wire [3:0] _372;
    wire _345;
    wire _344;
    wire _346;
    wire _341;
    wire _340;
    wire _342;
    wire _337;
    wire _336;
    wire _338;
    wire _318;
    wire _317;
    wire _334;
    wire [3:0] _347;
    wire [3:0] _348;
    wire _312;
    wire [3:0] _373;
    wire _310;
    wire [3:0] _391;
    wire [1:0] _306;
    wire _308;
    wire [3:0] _409;
    wire [3:0] _304;
    wire _305;
    wire [3:0] _410;
    wire [3:0] _302;
    wire _303;
    wire [3:0] _411;
    wire _301;
    wire [3:0] _434;
    wire [3:0] _435;
    wire [3:0] _436;
    wire [3:0] _437;
    wire [3:0] _16;
    reg [3:0] _299;
    wire [2:0] _445;
    wire _446;
    wire _444;
    wire _447;
    wire [7:0] _455;
    wire [1:0] _451;
    wire _453;
    wire _454;
    wire [7:0] _476;
    wire [1:0] _477;
    wire _479;
    wire _480;
    wire [7:0] _482;
    wire _474;
    wire _473;
    wire _472;
    wire _470;
    wire _471;
    wire _468;
    wire _469;
    wire _465;
    wire _466;
    wire _467;
    wire _462;
    wire _463;
    wire _464;
    wire _459;
    wire _458;
    wire _460;
    wire [2:0] _456;
    wire _457;
    wire _461;
    wire [7:0] _475;
    wire [1:0] _483;
    wire _485;
    wire [3:0] _448;
    wire _449;
    wire _450;
    wire _486;
    wire [7:0] _488;
    wire [7:0] _489;
    wire _492;
    wire _490;
    wire _491;
    wire _493;
    wire _494;
    wire _495;
    wire _496;
    wire _497;
    wire _498;
    wire _499;
    wire _503;
    wire _501;
    wire _500;
    wire _502;
    wire _504;
    wire _505;
    wire _509;
    wire [8:0] _952;
    wire [8:0] _32;
    wire [8:0] _574;
    wire [8:0] _439;
    wire [1:0] _512;
    wire _514;
    wire [3:0] _510;
    wire _511;
    wire _515;
    wire [8:0] _518;
    wire [8:0] _519;
    wire [8:0] _520;
    wire [8:0] _522;
    wire [8:0] _33;
    reg [8:0] _440;
    wire _573;
    wire [8:0] _575;
    wire [8:0] _572;
    wire [8:0] _576;
    wire [8:0] _570;
    wire _567;
    wire [8:0] _569;
    wire [3:0] _565;
    wire _566;
    wire [8:0] _571;
    wire _564;
    wire [8:0] _577;
    wire [8:0] _516;
    wire [8:0] _517;
    wire [15:0] _558;
    wire _559;
    wire _560;
    wire [15:0] _554;
    wire _555;
    wire _556;
    wire _551;
    wire _550;
    wire _549;
    wire _548;
    wire _547;
    wire _546;
    wire _545;
    wire _544;
    reg _552;
    wire _540;
    wire _539;
    wire _538;
    wire _537;
    wire _536;
    wire _535;
    wire _534;
    wire _533;
    reg _541;
    wire _542;
    wire [3:0] _531;
    wire _532;
    wire _543;
    wire [3:0] _529;
    wire _530;
    wire _553;
    wire [3:0] _527;
    wire _528;
    wire _557;
    wire _526;
    wire _561;
    wire _524;
    wire _562;
    wire [8:0] _578;
    wire [8:0] _34;
    reg [8:0] _443;
    wire [8:0] _579;
    wire [8:0] _580;
    wire _203;
    wire [3:0] _200;
    wire _201;
    wire _202;
    wire _204;
    wire _211;
    wire [3:0] _134;
    wire _135;
    wire _136;
    wire _169;
    wire _198;
    wire [14:0] _934;
    wire [15:0] _935;
    wire _926;
    wire _924;
    wire _922;
    wire _920;
    wire _918;
    wire _916;
    wire _914;
    wire _912;
    wire _910;
    wire _908;
    wire _906;
    wire _904;
    wire _902;
    wire _900;
    wire _898;
    wire _897;
    wire _899;
    wire _901;
    wire _903;
    wire _905;
    wire _907;
    wire _909;
    wire _911;
    wire _913;
    wire _915;
    wire _917;
    wire _919;
    wire _921;
    wire _923;
    wire _925;
    wire _927;
    wire _928;
    wire [7:0] _36;
    wire [8:0] _587;
    wire [7:0] _589;
    wire [7:0] _590;
    wire [7:0] _591;
    wire [7:0] _593;
    wire [7:0] _37;
    reg [7:0] _97;
    wire [8:0] _586;
    wire [8:0] _588;
    wire _896;
    wire _929;
    wire [14:0] _895;
    wire [15:0] _930;
    wire [15:0] _39;
    wire [11:0] _831;
    wire [15:0] _832;
    wire [2:0] _829;
    wire _830;
    wire [15:0] _833;
    wire [15:0] _827;
    wire [7:0] _822;
    wire [15:0] _823;
    wire [15:0] _821;
    wire [15:0] _824;
    wire _813;
    wire [1:0] _814;
    wire [3:0] _815;
    wire [7:0] _816;
    wire [15:0] _817;
    wire [15:0] _818;
    wire [15:0] _809;
    wire [15:0] _807;
    wire [15:0] _805;
    wire [15:0] _803;
    wire [15:0] _801;
    wire [14:0] _798;
    wire [15:0] _799;
    wire [14:0] _795;
    wire [15:0] _796;
    wire _657;
    wire [2:0] _655;
    wire _656;
    wire _658;
    wire [7:0] _568;
    wire [15:0] _651;
    wire _652;
    wire _653;
    wire [16:0] _645;
    wire [16:0] _644;
    wire [16:0] _646;
    wire _647;
    wire [16:0] _640;
    wire [16:0] _639;
    wire [16:0] _641;
    wire _642;
    wire _637;
    wire _635;
    wire _633;
    wire _631;
    wire _630;
    wire _632;
    wire _628;
    wire _634;
    wire [3:0] _625;
    wire _626;
    wire _636;
    wire [3:0] _623;
    wire _624;
    wire _638;
    wire _622;
    wire _643;
    wire _620;
    wire _648;
    wire _166;
    wire _167;
    wire _164;
    wire _162;
    wire _161;
    wire _160;
    wire _159;
    wire _158;
    wire _157;
    wire _156;
    wire _155;
    wire [2:0] _154;
    reg _163;
    wire _165;
    wire _151;
    wire _150;
    wire _149;
    wire _148;
    wire _147;
    wire _146;
    wire _145;
    wire _144;
    wire [2:0] _139;
    reg _152;
    wire _153;
    wire [4:0] _137;
    wire [1:0] _138;
    reg _168;
    wire _615;
    wire _195;
    wire _196;
    wire _193;
    wire _191;
    wire _190;
    wire _189;
    wire _188;
    wire _187;
    wire _186;
    wire _185;
    wire _594;
    wire [7:0] _595;
    wire [7:0] _596;
    wire [7:0] _597;
    wire [7:0] _40;
    reg [7:0] _106;
    wire _184;
    wire [2:0] _183;
    reg _192;
    wire _194;
    wire _180;
    wire _179;
    wire _178;
    wire _177;
    wire _176;
    wire _175;
    wire _174;
    wire [7:0] _143;
    wire _173;
    wire [2:0] _172;
    reg _181;
    wire _182;
    wire [4:0] _170;
    wire [1:0] _171;
    reg _197;
    wire _616;
    wire _611;
    wire _612;
    wire _609;
    wire _613;
    wire _607;
    wire _614;
    wire _605;
    wire _617;
    wire [3:0] _602;
    wire _603;
    wire _649;
    wire _601;
    wire _654;
    wire _599;
    wire _659;
    wire _660;
    wire _661;
    wire _662;
    wire _41;
    reg _142;
    wire _789;
    wire _790;
    wire [15:0] _792;
    wire [14:0] _787;
    wire [15:0] _788;
    wire [15:0] _793;
    wire [7:0] _784;
    wire [7:0] _783;
    wire [15:0] _785;
    wire [15:0] _781;
    wire _779;
    wire [15:0] _782;
    wire _777;
    wire [15:0] _786;
    wire _775;
    wire [15:0] _794;
    wire _773;
    wire [15:0] _797;
    wire _771;
    wire [15:0] _800;
    wire _769;
    wire [15:0] _802;
    wire _767;
    wire [15:0] _804;
    wire _765;
    wire [15:0] _806;
    wire _763;
    wire [15:0] _808;
    wire _761;
    wire [15:0] _810;
    wire _759;
    wire [15:0] _811;
    wire [14:0] _752;
    wire [15:0] _753;
    wire [14:0] _750;
    wire [15:0] _751;
    wire [15:0] _754;
    wire [14:0] _747;
    wire [15:0] _748;
    wire [14:0] _744;
    wire [15:0] _745;
    wire [6:0] _741;
    wire _330;
    wire _329;
    wire _328;
    wire _331;
    wire _327;
    wire _332;
    wire _322;
    wire _321;
    wire _320;
    wire [3:0] _43;
    wire _319;
    wire [1:0] _315;
    reg _323;
    wire _333;
    wire [7:0] _742;
    wire _712;
    wire [15:0] _835;
    wire [15:0] _836;
    wire [15:0] _837;
    wire _664;
    wire [15:0] _665;
    wire [15:0] _666;
    wire [15:0] _838;
    wire [15:0] _840;
    wire [15:0] _44;
    reg [15:0] _263;
    wire _846;
    wire [15:0] _847;
    wire [15:0] _848;
    wire [15:0] _849;
    wire _842;
    wire [15:0] _843;
    wire [15:0] _844;
    wire [15:0] _850;
    wire [15:0] _852;
    wire [15:0] _45;
    reg [15:0] _266;
    wire _858;
    wire [15:0] _859;
    wire [15:0] _860;
    wire [15:0] _861;
    wire _854;
    wire [15:0] _855;
    wire [15:0] _856;
    wire [15:0] _862;
    wire [15:0] _864;
    wire [15:0] _46;
    reg [15:0] _269;
    reg [15:0] _326;
    wire [7:0] _740;
    wire [15:0] _743;
    wire _739;
    wire [15:0] _746;
    wire [15:0] _749;
    wire _314;
    wire [15:0] _755;
    wire [7:0] _48;
    wire [7:0] _50;
    wire [7:0] _736;
    wire [15:0] _737;
    wire [15:0] _733;
    wire [3:0] _729;
    wire _730;
    wire [15:0] _734;
    wire _728;
    wire [15:0] _738;
    wire _726;
    wire [15:0] _756;
    wire _724;
    wire [15:0] _757;
    wire _722;
    wire [15:0] _812;
    wire _720;
    wire [15:0] _819;
    wire _718;
    wire [15:0] _825;
    wire _716;
    wire [15:0] _828;
    wire _714;
    wire [15:0] _834;
    wire _507;
    wire _709;
    wire [1:0] _710;
    wire _878;
    wire [15:0] _879;
    wire [2:0] _705;
    wire _706;
    wire _704;
    wire _707;
    wire _699;
    wire [3:0] _618;
    wire _697;
    wire _693;
    wire _694;
    wire _690;
    wire _691;
    wire _52;
    wire _54;
    wire _56;
    wire _207;
    wire _206;
    wire _208;
    wire _209;
    wire _210;
    wire _205;
    wire _687;
    wire _688;
    wire _685;
    wire _684;
    wire _686;
    wire _682;
    wire _689;
    wire _680;
    wire _692;
    wire _678;
    wire _695;
    wire _676;
    wire _698;
    wire _674;
    wire _700;
    wire _672;
    wire _701;
    wire _670;
    wire _702;
    wire _668;
    wire _708;
    wire [15:0] _880;
    wire [15:0] _881;
    wire [1:0] _325;
    wire _865;
    wire _866;
    wire [1:0] _867;
    wire [1:0] _869;
    wire [1:0] _57;
    reg [1:0] _88;
    wire _874;
    wire [15:0] _875;
    wire _324;
    wire _870;
    wire _871;
    wire _872;
    wire _58;
    reg _91;
    wire [15:0] _876;
    wire [15:0] _882;
    wire [15:0] _884;
    wire [15:0] _59;
    reg [15:0] _272;
    wire [1:0] _349;
    reg [15:0] _421;
    wire [2:0] _886;
    wire _887;
    wire _885;
    wire _888;
    wire [15:0] _889;
    wire _61;
    wire [15:0] _890;
    wire [15:0] _62;
    reg [15:0] _276;
    wire [15:0] _931;
    wire [15:0] _892;
    wire [15:0] _894;
    wire _584;
    wire _582;
    wire _581;
    wire _583;
    wire _585;
    wire [15:0] _932;
    wire _241;
    wire _239;
    wire _242;
    wire [15:0] _933;
    wire [2:0] _220;
    wire _237;
    wire [3:0] _133;
    wire _219;
    wire _235;
    wire _238;
    wire [15:0] _936;
    wire [15:0] _937;
    wire [15:0] _939;
    wire [15:0] _63;
    reg [15:0] _129;
    wire _131;
    wire [15:0] _65;
    wire _125;
    wire _126;
    wire _132;
    wire _199;
    wire _212;
    wire _123;
    wire _121;
    wire _117;
    wire gnd;
    wire _940;
    wire _66;
    reg _94;
    wire _68;
    wire _116;
    wire _941;
    wire _942;
    wire _943;
    wire _944;
    wire _70;
    wire _945;
    wire _946;
    wire _71;
    reg _100;
    wire _118;
    wire _73;
    wire _119;
    wire vdd;
    wire _75;
    wire _84;
    wire _77;
    wire [7:0] _79;
    wire [7:0] _947;
    wire [7:0] _948;
    wire [7:0] _949;
    wire _81;
    wire [7:0] _951;
    wire [7:0] _82;
    reg [7:0] _103;
    wire _115;
    wire _120;
    wire _122;
    wire _124;
    wire _213;
    wire _508;
    wire [8:0] _953;
    assign _113 = { _88,
                    _91,
                    _94,
                    _97,
                    _100,
                    _103,
                    _106,
                    _109,
                    _112 };
    assign _252 = 1'b0;
    assign _229 = _125 | _109;
    assign _223 = 3'b011;
    assign _224 = _220 == _223;
    assign _221 = 3'b010;
    assign _222 = _220 == _221;
    assign _225 = _222 | _224;
    assign _226 = _219 & _225;
    assign _214 = _65[0:0];
    assign _215 = ~ _214;
    assign _216 = _201 & _215;
    assign _217 = _135 | _216;
    assign _227 = _217 | _226;
    assign _228 = ~ _227;
    assign _230 = _228 & _229;
    assign _231 = _213 ? _230 : _109;
    assign _232 = _122 ? _231 : _109;
    assign _234 = _81 ? gnd : _232;
    assign _2 = _234;
    always @(posedge _77 or posedge _84) begin
        if (_84)
            _109 <= _252;
        else
            _109 <= _2;
    end
    assign _247 = _112 | _131;
    assign _244 = _213 & _125;
    assign _243 = _238 | _242;
    assign _245 = _243 | _244;
    assign _246 = ~ _245;
    assign _248 = _246 & _247;
    assign _249 = _122 ? _248 : _112;
    assign _250 = _81 ? gnd : _249;
    assign _3 = _250;
    always @(posedge _77 or posedge _84) begin
        if (_84)
            _112 <= _252;
        else
            _112 <= _3;
    end
    assign _255 = _125 & _112;
    assign _256 = _255 & _109;
    assign _257 = _256 ? vdd : _254;
    assign _258 = _213 ? _257 : _254;
    assign _5 = clr_late;
    assign _254 = _5 ? gnd : _253;
    assign _259 = _122 ? _258 : _254;
    assign _260 = _81 ? gnd : _259;
    assign _6 = _260;
    always @(posedge _77 or posedge _84) begin
        if (_84)
            _253 <= _252;
        else
            _253 <= _6;
    end
    assign _273 = { _263,
                    _266,
                    _269,
                    _272 };
    assign _278 = 4'b0000;
    assign _289 = _65[3:0];
    assign _290 = _289 & _286;
    assign _287 = ~ _286;
    assign _288 = _279 & _287;
    assign _291 = _288 | _290;
    assign _283 = 2'b01;
    assign _282 = _65[9:8];
    assign _284 = _282 == _283;
    assign _280 = 4'b1010;
    assign _281 = _133 == _280;
    assign _285 = _281 & _284;
    assign _292 = _285 ? _291 : _279;
    assign _293 = _213 ? _292 : _279;
    assign _294 = _122 ? _293 : _279;
    assign _296 = _81 ? _278 : _294;
    assign _12 = _296;
    always @(posedge _77 or posedge _84) begin
        if (_84)
            _279 <= _278;
        else
            _279 <= _12;
    end
    assign _15 = oinit;
    assign _430 = _65[3:0];
    assign _431 = _430 & _286;
    assign _428 = ~ _286;
    assign _429 = _299 & _428;
    assign _432 = _429 | _431;
    assign _426 = _299 ^ _286;
    assign _422 = _421[3:0];
    assign _423 = _422 & _286;
    assign _286 = _65[7:4];
    assign _419 = ~ _286;
    assign _420 = _299 & _419;
    assign _424 = _420 | _423;
    assign _417 = 2'b11;
    assign _418 = _412 == _417;
    assign _425 = _418 ? _424 : _299;
    assign _415 = 2'b10;
    assign _416 = _412 == _415;
    assign _427 = _416 ? _426 : _425;
    assign _413 = 2'b00;
    assign _412 = _65[9:8];
    assign _414 = _412 == _413;
    assign _433 = _414 ? _432 : _427;
    assign _406 = _348[0:0];
    assign _405 = _349 == _413;
    assign _407 = _405 ? gnd : _406;
    assign _402 = _348[1:1];
    assign _401 = _349 == _283;
    assign _403 = _401 ? gnd : _402;
    assign _398 = _348[2:2];
    assign _397 = _349 == _415;
    assign _399 = _397 ? gnd : _398;
    assign _394 = _348[3:3];
    assign _393 = _349 == _417;
    assign _395 = _393 ? gnd : _394;
    assign _408 = { _395,
                    _399,
                    _403,
                    _407 };
    assign _388 = _348[0:0];
    assign _387 = _349 == _413;
    assign _389 = _387 ? vdd : _388;
    assign _384 = _348[1:1];
    assign _383 = _349 == _283;
    assign _385 = _383 ? vdd : _384;
    assign _380 = _348[2:2];
    assign _379 = _349 == _415;
    assign _381 = _379 ? vdd : _380;
    assign _376 = _348[3:3];
    assign _375 = _349 == _417;
    assign _377 = _375 ? vdd : _376;
    assign _390 = { _377,
                    _381,
                    _385,
                    _389 };
    assign _370 = _348[0:0];
    assign _369 = _349 == _413;
    assign _371 = _369 ? _358 : _370;
    assign _366 = _348[1:1];
    assign _365 = _349 == _283;
    assign _367 = _365 ? _358 : _366;
    assign _362 = _348[2:2];
    assign _361 = _349 == _415;
    assign _363 = _361 ? _358 : _362;
    assign _356 = _299[3:3];
    assign _355 = _299[2:2];
    assign _354 = _299[1:1];
    assign _353 = _299[0:0];
    always @* begin
        case (_349)
        0:
            _357 <= _353;
        1:
            _357 <= _354;
        2:
            _357 <= _355;
        default:
            _357 <= _356;
        endcase
    end
    assign _358 = ~ _357;
    assign _352 = _348[3:3];
    assign _351 = _349 == _417;
    assign _359 = _351 ? _358 : _352;
    assign _372 = { _359,
                    _363,
                    _367,
                    _371 };
    assign _345 = _299[0:0];
    assign _344 = _315 == _413;
    assign _346 = _344 ? _333 : _345;
    assign _341 = _299[1:1];
    assign _340 = _315 == _283;
    assign _342 = _340 ? _333 : _341;
    assign _337 = _299[2:2];
    assign _336 = _315 == _415;
    assign _338 = _336 ? _333 : _337;
    assign _318 = _299[3:3];
    assign _317 = _315 == _417;
    assign _334 = _317 ? _333 : _318;
    assign _347 = { _334,
                    _338,
                    _342,
                    _346 };
    assign _348 = _314 ? _347 : _299;
    assign _312 = _306 == _417;
    assign _373 = _312 ? _372 : _348;
    assign _310 = _306 == _415;
    assign _391 = _310 ? _390 : _373;
    assign _306 = _65[3:2];
    assign _308 = _306 == _283;
    assign _409 = _308 ? _408 : _391;
    assign _304 = 4'b1100;
    assign _305 = _133 == _304;
    assign _410 = _305 ? _409 : _299;
    assign _302 = 4'b1011;
    assign _303 = _133 == _302;
    assign _411 = _303 ? _409 : _410;
    assign _301 = _133 == _280;
    assign _434 = _301 ? _433 : _411;
    assign _435 = _213 ? _434 : _299;
    assign _436 = _122 ? _435 : _299;
    assign _437 = _81 ? _15 : _436;
    assign _16 = _437;
    always @(posedge _77 or posedge _84) begin
        if (_84)
            _299 <= _278;
        else
            _299 <= _16;
    end
    assign _445 = 3'b001;
    assign _446 = _220 == _445;
    assign _444 = _213 & _219;
    assign _447 = _444 & _446;
    assign _455 = 8'b00000000;
    assign _451 = _65[9:8];
    assign _453 = _451 == _415;
    assign _454 = _450 & _453;
    assign _476 = _454 ? _475 : _455;
    assign _477 = _65[9:8];
    assign _479 = _477 == _283;
    assign _480 = _450 & _479;
    assign _482 = _480 ? _475 : _455;
    assign _474 = _470 & _468;
    assign _473 = _470 & _466;
    assign _472 = _470 & _463;
    assign _470 = ~ _457;
    assign _471 = _470 & _460;
    assign _468 = _465 & _462;
    assign _469 = _457 & _468;
    assign _465 = ~ _458;
    assign _466 = _465 & _459;
    assign _467 = _457 & _466;
    assign _462 = ~ _459;
    assign _463 = _458 & _462;
    assign _464 = _457 & _463;
    assign _459 = _456[0:0];
    assign _458 = _456[1:1];
    assign _460 = _458 & _459;
    assign _456 = _65[2:0];
    assign _457 = _456[2:2];
    assign _461 = _457 & _460;
    assign _475 = { _461,
                    _464,
                    _467,
                    _469,
                    _471,
                    _472,
                    _473,
                    _474 };
    assign _483 = _65[9:8];
    assign _485 = _483 == _413;
    assign _448 = 4'b1110;
    assign _449 = _133 == _448;
    assign _450 = _213 & _449;
    assign _486 = _450 & _485;
    assign _488 = _486 ? _475 : _455;
    assign _489 = _326[7:0];
    assign _492 = ~ _52;
    assign _490 = _213 & _201;
    assign _491 = _490 & _205;
    assign _493 = _491 & _492;
    assign _494 = _213 & _201;
    assign _495 = _494 & _205;
    assign _496 = _495 & _52;
    assign _497 = _213 & _201;
    assign _498 = _497 & _208;
    assign _499 = _498 & _54;
    assign _503 = ~ _208;
    assign _501 = ~ _205;
    assign _500 = _213 & _201;
    assign _502 = _500 & _501;
    assign _504 = _502 & _503;
    assign _505 = _504 & _56;
    assign _509 = _508 & _324;
    assign _952 = _421[8:0];
    assign _32 = entry;
    assign _574 = _421[8:0];
    assign _439 = 9'b000000000;
    assign _512 = _65[10:9];
    assign _514 = _512 == _283;
    assign _510 = 4'b0001;
    assign _511 = _133 == _510;
    assign _515 = _511 & _514;
    assign _518 = _515 ? _517 : _440;
    assign _519 = _213 ? _518 : _440;
    assign _520 = _122 ? _519 : _440;
    assign _522 = _81 ? _439 : _520;
    assign _33 = _522;
    always @(posedge _77 or posedge _84) begin
        if (_84)
            _440 <= _439;
        else
            _440 <= _33;
    end
    assign _573 = _65[9:9];
    assign _575 = _573 ? _574 : _440;
    assign _572 = _65[8:0];
    assign _576 = _324 ? _575 : _572;
    assign _570 = { _324,
                    _568 };
    assign _567 = _443[8:8];
    assign _569 = { _567,
                    _568 };
    assign _565 = 4'b0010;
    assign _566 = _133 == _565;
    assign _571 = _566 ? _570 : _569;
    assign _564 = _133 == _510;
    assign _577 = _564 ? _576 : _571;
    assign _516 = 9'b000000001;
    assign _517 = _443 + _516;
    assign _558 = 16'b0000000000000001;
    assign _559 = _326 == _558;
    assign _560 = ~ _559;
    assign _554 = 16'b0000000000000000;
    assign _555 = _326 == _554;
    assign _556 = _555 ^ _324;
    assign _551 = _143[7:7];
    assign _550 = _143[6:6];
    assign _549 = _143[5:5];
    assign _548 = _143[4:4];
    assign _547 = _143[3:3];
    assign _546 = _143[2:2];
    assign _545 = _143[1:1];
    assign _544 = _143[0:0];
    always @* begin
        case (_220)
        0:
            _552 <= _544;
        1:
            _552 <= _545;
        2:
            _552 <= _546;
        3:
            _552 <= _547;
        4:
            _552 <= _548;
        5:
            _552 <= _549;
        6:
            _552 <= _550;
        default:
            _552 <= _551;
        endcase
    end
    assign _540 = _143[7:7];
    assign _539 = _143[6:6];
    assign _538 = _143[5:5];
    assign _537 = _143[4:4];
    assign _536 = _143[3:3];
    assign _535 = _143[2:2];
    assign _534 = _143[1:1];
    assign _533 = _143[0:0];
    always @* begin
        case (_220)
        0:
            _541 <= _533;
        1:
            _541 <= _534;
        2:
            _541 <= _535;
        3:
            _541 <= _536;
        4:
            _541 <= _537;
        5:
            _541 <= _538;
        6:
            _541 <= _539;
        default:
            _541 <= _540;
        endcase
    end
    assign _542 = ~ _541;
    assign _531 = 4'b0101;
    assign _532 = _133 == _531;
    assign _543 = _532 ? _542 : gnd;
    assign _529 = 4'b0100;
    assign _530 = _133 == _529;
    assign _553 = _530 ? _552 : _543;
    assign _527 = 4'b0011;
    assign _528 = _133 == _527;
    assign _557 = _528 ? _556 : _553;
    assign _526 = _133 == _565;
    assign _561 = _526 ? _560 : _557;
    assign _524 = _133 == _510;
    assign _562 = _524 ? vdd : _561;
    assign _578 = _562 ? _577 : _517;
    assign _34 = _580;
    always @(posedge _77 or posedge _84) begin
        if (_84)
            _443 <= _439;
        else
            _443 <= _34;
    end
    assign _579 = _213 ? _578 : _443;
    assign _580 = _81 ? _32 : _579;
    assign _203 = _65[0:0];
    assign _200 = 4'b1101;
    assign _201 = _133 == _200;
    assign _202 = ~ _201;
    assign _204 = _202 | _203;
    assign _211 = _204 | _210;
    assign _134 = 4'b1001;
    assign _135 = _133 == _134;
    assign _136 = ~ _135;
    assign _169 = _136 | _168;
    assign _198 = _169 | _197;
    assign _934 = _276[15:1];
    assign _935 = { gnd,
                    _934 };
    assign _926 = _276[0:0];
    assign _924 = _276[1:1];
    assign _922 = _276[2:2];
    assign _920 = _276[3:3];
    assign _918 = _276[4:4];
    assign _916 = _276[5:5];
    assign _914 = _276[6:6];
    assign _912 = _276[7:7];
    assign _910 = _276[8:8];
    assign _908 = _276[9:9];
    assign _906 = _276[10:10];
    assign _904 = _276[11:11];
    assign _902 = _276[12:12];
    assign _900 = _276[13:13];
    assign _898 = _276[14:14];
    assign _897 = _276[15:15];
    assign _899 = _897 & _898;
    assign _901 = _899 & _900;
    assign _903 = _901 & _902;
    assign _905 = _903 & _904;
    assign _907 = _905 & _906;
    assign _909 = _907 & _908;
    assign _911 = _909 & _910;
    assign _913 = _911 & _912;
    assign _915 = _913 & _914;
    assign _917 = _915 & _916;
    assign _919 = _917 & _918;
    assign _921 = _919 & _920;
    assign _923 = _921 & _922;
    assign _925 = _923 & _924;
    assign _927 = _925 & _926;
    assign _928 = ~ _927;
    assign _36 = frac;
    assign _587 = { gnd,
                    _36 };
    assign _589 = _588[7:0];
    assign _590 = _585 ? _589 : _97;
    assign _591 = _122 ? _590 : _97;
    assign _593 = _81 ? _455 : _591;
    assign _37 = _593;
    always @(posedge _77 or posedge _84) begin
        if (_84)
            _97 <= _455;
        else
            _97 <= _37;
    end
    assign _586 = { gnd,
                    _97 };
    assign _588 = _586 + _587;
    assign _896 = _588[8:8];
    assign _929 = _896 & _928;
    assign _895 = 15'b000000000000000;
    assign _930 = { _895,
                    _929 };
    assign _39 = p_wd;
    assign _831 = 12'b000000000000;
    assign _832 = { _831,
                    _43 };
    assign _829 = 3'b101;
    assign _830 = _220 == _829;
    assign _833 = _830 ? _129 : _832;
    assign _827 = _326 - _558;
    assign _822 = _326[7:0];
    assign _823 = { _568,
                    _822 };
    assign _821 = { _455,
                    _568 };
    assign _824 = _324 ? _823 : _821;
    assign _813 = _568[7:7];
    assign _814 = { _813,
                    _813 };
    assign _815 = { _814,
                    _814 };
    assign _816 = { _815,
                    _815 };
    assign _817 = { _816,
                    _568 };
    assign _818 = _326 + _817;
    assign _809 = _646[15:0];
    assign _807 = _641[15:0];
    assign _805 = _326 & _421;
    assign _803 = _326 | _421;
    assign _801 = _326 ^ _421;
    assign _798 = _421[14:0];
    assign _799 = { _798,
                    gnd };
    assign _795 = _421[15:1];
    assign _796 = { gnd,
                    _795 };
    assign _657 = _65[0:0];
    assign _655 = 3'b111;
    assign _656 = _220 == _655;
    assign _658 = _656 ? _657 : _142;
    assign _568 = _65[7:0];
    assign _651 = { _455,
                    _568 };
    assign _652 = _326 == _651;
    assign _653 = _324 ? _652 : _142;
    assign _645 = { gnd,
                    _421 };
    assign _644 = { gnd,
                    _326 };
    assign _646 = _644 + _645;
    assign _647 = _646[16:16];
    assign _640 = { gnd,
                    _421 };
    assign _639 = { gnd,
                    _326 };
    assign _641 = _639 - _640;
    assign _642 = _641[16:16];
    assign _637 = _421[15:15];
    assign _635 = _421[0:0];
    assign _633 = _326 == _421;
    assign _631 = _326 < _421;
    assign _630 = _618 == _304;
    assign _632 = _630 ? _631 : _142;
    assign _628 = _618 == _302;
    assign _634 = _628 ? _633 : _632;
    assign _625 = 4'b0111;
    assign _626 = _618 == _625;
    assign _636 = _626 ? _635 : _634;
    assign _623 = 4'b0110;
    assign _624 = _618 == _623;
    assign _638 = _624 ? _637 : _636;
    assign _622 = _618 == _565;
    assign _643 = _622 ? _642 : _638;
    assign _620 = _618 == _510;
    assign _648 = _620 ? _647 : _643;
    assign _166 = ~ _163;
    assign _167 = _166 & _152;
    assign _164 = ~ _152;
    assign _162 = _106[7:7];
    assign _161 = _106[6:6];
    assign _160 = _106[5:5];
    assign _159 = _106[4:4];
    assign _158 = _106[3:3];
    assign _157 = _106[2:2];
    assign _156 = _106[1:1];
    assign _155 = _106[0:0];
    assign _154 = _137[4:2];
    always @* begin
        case (_154)
        0:
            _163 <= _155;
        1:
            _163 <= _156;
        2:
            _163 <= _157;
        3:
            _163 <= _158;
        4:
            _163 <= _159;
        5:
            _163 <= _160;
        6:
            _163 <= _161;
        default:
            _163 <= _162;
        endcase
    end
    assign _165 = _163 & _164;
    assign _151 = _143[7:7];
    assign _150 = _143[6:6];
    assign _149 = _143[5:5];
    assign _148 = _143[4:4];
    assign _147 = _143[3:3];
    assign _146 = _143[2:2];
    assign _145 = _143[1:1];
    assign _144 = _143[0:0];
    assign _139 = _137[4:2];
    always @* begin
        case (_139)
        0:
            _152 <= _144;
        1:
            _152 <= _145;
        2:
            _152 <= _146;
        3:
            _152 <= _147;
        4:
            _152 <= _148;
        5:
            _152 <= _149;
        6:
            _152 <= _150;
        default:
            _152 <= _151;
        endcase
    end
    assign _153 = ~ _152;
    assign _137 = _65[9:5];
    assign _138 = _137[1:0];
    always @* begin
        case (_138)
        0:
            _168 <= _153;
        1:
            _168 <= _152;
        2:
            _168 <= _165;
        default:
            _168 <= _167;
        endcase
    end
    assign _615 = ~ _168;
    assign _195 = ~ _192;
    assign _196 = _195 & _181;
    assign _193 = ~ _181;
    assign _191 = _106[7:7];
    assign _190 = _106[6:6];
    assign _189 = _106[5:5];
    assign _188 = _106[4:4];
    assign _187 = _106[3:3];
    assign _186 = _106[2:2];
    assign _185 = _106[1:1];
    assign _594 = ~ _116;
    assign _595 = _594 ? _143 : _106;
    assign _596 = _122 ? _595 : _106;
    assign _597 = _81 ? _143 : _596;
    assign _40 = _597;
    always @(posedge _77 or posedge _84) begin
        if (_84)
            _106 <= _455;
        else
            _106 <= _40;
    end
    assign _184 = _106[0:0];
    assign _183 = _170[4:2];
    always @* begin
        case (_183)
        0:
            _192 <= _184;
        1:
            _192 <= _185;
        2:
            _192 <= _186;
        3:
            _192 <= _187;
        4:
            _192 <= _188;
        5:
            _192 <= _189;
        6:
            _192 <= _190;
        default:
            _192 <= _191;
        endcase
    end
    assign _194 = _192 & _193;
    assign _180 = _143[7:7];
    assign _179 = _143[6:6];
    assign _178 = _143[5:5];
    assign _177 = _143[4:4];
    assign _176 = _143[3:3];
    assign _175 = _143[2:2];
    assign _174 = _143[1:1];
    assign _143 = { _142,
                    _52,
                    _56,
                    _131,
                    _43 };
    assign _173 = _143[0:0];
    assign _172 = _170[4:2];
    always @* begin
        case (_172)
        0:
            _181 <= _173;
        1:
            _181 <= _174;
        2:
            _181 <= _175;
        3:
            _181 <= _176;
        4:
            _181 <= _177;
        5:
            _181 <= _178;
        6:
            _181 <= _179;
        default:
            _181 <= _180;
        endcase
    end
    assign _182 = ~ _181;
    assign _170 = _65[4:0];
    assign _171 = _170[1:0];
    always @* begin
        case (_171)
        0:
            _197 <= _182;
        1:
            _197 <= _181;
        2:
            _197 <= _194;
        default:
            _197 <= _196;
        endcase
    end
    assign _616 = _197 & _615;
    assign _611 = _133 == _200;
    assign _612 = _611 ? _210 : _142;
    assign _609 = _133 == _304;
    assign _613 = _609 ? _333 : _612;
    assign _607 = _133 == _302;
    assign _614 = _607 ? _333 : _613;
    assign _605 = _133 == _134;
    assign _617 = _605 ? _616 : _614;
    assign _602 = 4'b1000;
    assign _603 = _133 == _602;
    assign _649 = _603 ? _648 : _617;
    assign _601 = _133 == _625;
    assign _654 = _601 ? _653 : _649;
    assign _599 = _133 == _278;
    assign _659 = _599 ? _658 : _654;
    assign _660 = _213 ? _659 : _142;
    assign _661 = _122 ? _660 : _142;
    assign _662 = _81 ? gnd : _661;
    assign _41 = _662;
    always @(posedge _77 or posedge _84) begin
        if (_84)
            _142 <= _252;
        else
            _142 <= _41;
    end
    assign _789 = _326[0:0];
    assign _790 = _789 ^ _142;
    assign _792 = _790 ? _421 : _554;
    assign _787 = _326[15:1];
    assign _788 = { gnd,
                    _787 };
    assign _793 = _788 ^ _792;
    assign _784 = _421[15:8];
    assign _783 = _421[7:0];
    assign _785 = { _783,
                    _784 };
    assign _781 = ~ _421;
    assign _779 = _618 == _280;
    assign _782 = _779 ? _781 : _554;
    assign _777 = _618 == _134;
    assign _786 = _777 ? _785 : _782;
    assign _775 = _618 == _602;
    assign _794 = _775 ? _793 : _786;
    assign _773 = _618 == _625;
    assign _797 = _773 ? _796 : _794;
    assign _771 = _618 == _623;
    assign _800 = _771 ? _799 : _797;
    assign _769 = _618 == _531;
    assign _802 = _769 ? _801 : _800;
    assign _767 = _618 == _529;
    assign _804 = _767 ? _803 : _802;
    assign _765 = _618 == _527;
    assign _806 = _765 ? _805 : _804;
    assign _763 = _618 == _565;
    assign _808 = _763 ? _807 : _806;
    assign _761 = _618 == _510;
    assign _810 = _761 ? _809 : _808;
    assign _759 = _618 == _278;
    assign _811 = _759 ? _421 : _810;
    assign _752 = _326[14:0];
    assign _753 = { _752,
                    gnd };
    assign _750 = _326[15:1];
    assign _751 = { gnd,
                    _750 };
    assign _754 = _324 ? _753 : _751;
    assign _747 = _326[14:0];
    assign _748 = { _747,
                    _333 };
    assign _744 = _326[15:1];
    assign _745 = { _333,
                    _744 };
    assign _741 = _326[7:1];
    assign _330 = _326[15:15];
    assign _329 = _326[7:7];
    assign _328 = _65[7:7];
    assign _331 = _328 ? _330 : _329;
    assign _327 = _326[0:0];
    assign _332 = _324 ? _331 : _327;
    assign _322 = _43[3:3];
    assign _321 = _43[2:2];
    assign _320 = _43[1:1];
    assign _43 = in;
    assign _319 = _43[0:0];
    assign _315 = _65[5:4];
    always @* begin
        case (_315)
        0:
            _323 <= _319;
        1:
            _323 <= _320;
        2:
            _323 <= _321;
        default:
            _323 <= _322;
        endcase
    end
    assign _333 = _314 ? _332 : _323;
    assign _742 = { _333,
                    _741 };
    assign _712 = _710 == _417;
    assign _835 = _712 ? _834 : _666;
    assign _836 = _708 ? _835 : _666;
    assign _837 = _213 ? _836 : _666;
    assign _664 = _88 == _417;
    assign _665 = _664 ? _65 : _263;
    assign _666 = _91 ? _665 : _263;
    assign _838 = _122 ? _837 : _666;
    assign _840 = _81 ? _554 : _838;
    assign _44 = _840;
    always @(posedge _77 or posedge _84) begin
        if (_84)
            _263 <= _554;
        else
            _263 <= _44;
    end
    assign _846 = _710 == _415;
    assign _847 = _846 ? _834 : _844;
    assign _848 = _708 ? _847 : _844;
    assign _849 = _213 ? _848 : _844;
    assign _842 = _88 == _415;
    assign _843 = _842 ? _65 : _266;
    assign _844 = _91 ? _843 : _266;
    assign _850 = _122 ? _849 : _844;
    assign _852 = _81 ? _554 : _850;
    assign _45 = _852;
    always @(posedge _77 or posedge _84) begin
        if (_84)
            _266 <= _554;
        else
            _266 <= _45;
    end
    assign _858 = _710 == _283;
    assign _859 = _858 ? _834 : _856;
    assign _860 = _708 ? _859 : _856;
    assign _861 = _213 ? _860 : _856;
    assign _854 = _88 == _283;
    assign _855 = _854 ? _65 : _269;
    assign _856 = _91 ? _855 : _269;
    assign _862 = _122 ? _861 : _856;
    assign _864 = _81 ? _554 : _862;
    assign _46 = _864;
    always @(posedge _77 or posedge _84) begin
        if (_84)
            _269 <= _554;
        else
            _269 <= _46;
    end
    always @* begin
        case (_325)
        0:
            _326 <= _272;
        1:
            _326 <= _269;
        2:
            _326 <= _266;
        default:
            _326 <= _263;
        endcase
    end
    assign _740 = _326[15:8];
    assign _743 = { _740,
                    _742 };
    assign _739 = _65[7:7];
    assign _746 = _739 ? _745 : _743;
    assign _749 = _324 ? _748 : _746;
    assign _314 = _133 == _302;
    assign _755 = _314 ? _754 : _749;
    assign _48 = up_data;
    assign _50 = tx_data;
    assign _736 = _208 ? _48 : _50;
    assign _737 = { _455,
                    _736 };
    assign _733 = _421 + _558;
    assign _729 = 4'b1111;
    assign _730 = _133 == _729;
    assign _734 = _730 ? _733 : _554;
    assign _728 = _133 == _200;
    assign _738 = _728 ? _737 : _734;
    assign _726 = _133 == _304;
    assign _756 = _726 ? _755 : _738;
    assign _724 = _133 == _302;
    assign _757 = _724 ? _755 : _756;
    assign _722 = _133 == _602;
    assign _812 = _722 ? _811 : _757;
    assign _720 = _133 == _625;
    assign _819 = _720 ? _818 : _812;
    assign _718 = _133 == _623;
    assign _825 = _718 ? _824 : _819;
    assign _716 = _133 == _565;
    assign _828 = _716 ? _827 : _825;
    assign _714 = _133 == _278;
    assign _834 = _714 ? _833 : _828;
    assign _507 = _133 == _729;
    assign _709 = _219 | _507;
    assign _710 = _709 ? _349 : _325;
    assign _878 = _710 == _413;
    assign _879 = _878 ? _834 : _876;
    assign _705 = 3'b110;
    assign _706 = _220 == _705;
    assign _704 = _220 == _829;
    assign _707 = _704 | _706;
    assign _699 = ~ _324;
    assign _618 = _65[7:4];
    assign _697 = _618 < _302;
    assign _693 = _65[6:6];
    assign _694 = ~ _693;
    assign _690 = _65[6:6];
    assign _691 = ~ _690;
    assign _52 = rx_nf;
    assign _54 = up_ne;
    assign _56 = tx_ne;
    assign _207 = ~ _205;
    assign _206 = _65[1:1];
    assign _208 = _206 & _207;
    assign _209 = _208 ? _54 : _56;
    assign _210 = _205 ? _52 : _209;
    assign _205 = _65[10:10];
    assign _687 = ~ _205;
    assign _688 = _687 & _210;
    assign _685 = _65[4:4];
    assign _684 = _133 == _729;
    assign _686 = _684 ? _685 : gnd;
    assign _682 = _133 == _200;
    assign _689 = _682 ? _688 : _686;
    assign _680 = _133 == _304;
    assign _692 = _680 ? _691 : _689;
    assign _678 = _133 == _302;
    assign _695 = _678 ? _694 : _692;
    assign _676 = _133 == _602;
    assign _698 = _676 ? _697 : _695;
    assign _674 = _133 == _625;
    assign _700 = _674 ? _699 : _698;
    assign _672 = _133 == _623;
    assign _701 = _672 ? vdd : _700;
    assign _670 = _133 == _565;
    assign _702 = _670 ? vdd : _701;
    assign _668 = _133 == _278;
    assign _708 = _668 ? _707 : _702;
    assign _880 = _708 ? _879 : _876;
    assign _881 = _213 ? _880 : _876;
    assign _325 = _65[9:8];
    assign _865 = ~ _324;
    assign _866 = _508 & _865;
    assign _867 = _866 ? _325 : _88;
    assign _869 = _81 ? _413 : _867;
    assign _57 = _869;
    always @(posedge _77 or posedge _84) begin
        if (_84)
            _88 <= _413;
        else
            _88 <= _57;
    end
    assign _874 = _88 == _413;
    assign _875 = _874 ? _65 : _272;
    assign _324 = _65[10:10];
    assign _870 = ~ _324;
    assign _871 = _508 & _870;
    assign _872 = _81 ? gnd : _871;
    assign _58 = _872;
    always @(posedge _77 or posedge _84) begin
        if (_84)
            _91 <= _252;
        else
            _91 <= _58;
    end
    assign _876 = _91 ? _875 : _272;
    assign _882 = _122 ? _881 : _876;
    assign _884 = _81 ? _554 : _882;
    assign _59 = _884;
    always @(posedge _77 or posedge _84) begin
        if (_84)
            _272 <= _554;
        else
            _272 <= _59;
    end
    assign _349 = _65[1:0];
    always @* begin
        case (_349)
        0:
            _421 <= _272;
        1:
            _421 <= _269;
        2:
            _421 <= _266;
        default:
            _421 <= _263;
        endcase
    end
    assign _886 = 3'b100;
    assign _887 = _220 == _886;
    assign _885 = _213 & _219;
    assign _888 = _885 & _887;
    assign _889 = _888 ? _421 : _276;
    assign _61 = p_we;
    assign _890 = _61 ? _39 : _889;
    assign _62 = _890;
    always @(posedge _77 or posedge _84) begin
        if (_84)
            _276 <= _554;
        else
            _276 <= _62;
    end
    assign _931 = _276 + _930;
    assign _892 = _129 - _558;
    assign _894 = _131 ? _554 : _892;
    assign _584 = ~ _242;
    assign _582 = ~ _238;
    assign _581 = _213 & _125;
    assign _583 = _581 & _582;
    assign _585 = _583 & _584;
    assign _932 = _585 ? _931 : _894;
    assign _241 = _220 == _223;
    assign _239 = _213 & _219;
    assign _242 = _239 & _241;
    assign _933 = _242 ? _421 : _932;
    assign _220 = _65[10:8];
    assign _237 = _220 == _221;
    assign _133 = _65[14:11];
    assign _219 = _133 == _278;
    assign _235 = _213 & _219;
    assign _238 = _235 & _237;
    assign _936 = _238 ? _935 : _933;
    assign _937 = _122 ? _936 : _129;
    assign _939 = _81 ? _554 : _937;
    assign _63 = _939;
    always @(posedge _77 or posedge _84) begin
        if (_84)
            _129 <= _554;
        else
            _129 <= _63;
    end
    assign _131 = _129 == _554;
    assign _65 = ir;
    assign _125 = _65[15:15];
    assign _126 = ~ _125;
    assign _132 = _126 | _131;
    assign _199 = _132 & _198;
    assign _212 = _199 & _211;
    assign _123 = ~ _116;
    assign _121 = ~ _81;
    assign _117 = ~ _116;
    assign gnd = 1'b0;
    assign _940 = _68 | _508;
    assign _66 = _940;
    always @(posedge _77 or posedge _84) begin
        if (_84)
            _94 <= _252;
        else
            _94 <= _66;
    end
    assign _68 = hmem;
    assign _116 = _68 | _94;
    assign _941 = ~ _116;
    assign _942 = _115 & _941;
    assign _943 = ~ _942;
    assign _944 = _100 & _943;
    assign _70 = step;
    assign _945 = _70 | _944;
    assign _946 = _81 ? gnd : _945;
    assign _71 = _946;
    always @(posedge _77 or posedge _84) begin
        if (_84)
            _100 <= _252;
        else
            _100 <= _71;
    end
    assign _118 = _100 & _117;
    assign _73 = run;
    assign _119 = _73 | _118;
    assign vdd = 1'b1;
    assign _75 = rst_n;
    assign _84 = ~ _75;
    assign _77 = clk;
    assign _79 = presc;
    assign _947 = 8'b00000001;
    assign _948 = _103 - _947;
    assign _949 = _115 ? _79 : _948;
    assign _81 = erst;
    assign _951 = _81 ? _455 : _949;
    assign _82 = _951;
    always @(posedge _77 or posedge _84) begin
        if (_84)
            _103 <= _455;
        else
            _103 <= _82;
    end
    assign _115 = _103 == _455;
    assign _120 = _115 & _119;
    assign _122 = _120 & _121;
    assign _124 = _122 & _123;
    assign _213 = _124 & _212;
    assign _508 = _213 & _507;
    assign _953 = _508 ? _952 : _580;
    assign m_addr = _953;
    assign m_we = _509;
    assign m_wd = _326;
    assign tx_pop = _505;
    assign up_pop = _499;
    assign rx_push = _496;
    assign rx_drop = _493;
    assign rx_data = _489;
    assign f_clr = _488;
    assign f_set = _482;
    assign f_tgl = _476;
    assign halt = _447;
    assign pc = _443;
    assign link = _440;
    assign out = _299;
    assign oe = _279;
    assign p = _276;
    assign t = _129;
    assign regs = _273;
    assign c = _142;
    assign late = _253;
    assign dbg = _113;

endmodule
