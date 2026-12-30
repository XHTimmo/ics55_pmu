// Mixed-signal integration: bind this black box to hardware/island.sp in LVS/AMS.
// PDK power pins of the mapped pmu_island cells must be connected to aon/g.
(* blackbox *) module ics55_pmu_front(
    inout wire av, g, sense, store, aon, core,
    output wire cpu_reset, cpu_clk, isocore, bg, \ref ,
    input wire t0,t1,t2,t3,t4,
    output wire clk,rst,valid,refok,pvdok,pgok,porlv,uvok,emptylv,
    input wire dbuf,dwatch,dldo,dlow,dlink,ddump,drst,dclk,diso
);
endmodule

module ics55_pmu_system(
    inout wire avdd, g, sense, store, aon, vcore,
    input wire [4:0] trim,
    input wire [1:0] mode_req,
    input wire idle_ack, wake, clear_fault, takeover, external_short,
    output wire core_reset_n, boot_clock, core_data_allowed,
    output wire fault, mode_valid, quiesce, isolate,
    output wire [1:0] mode,
    output wire [3:0] phase, reason
);
    wire clk, rst, valid, refok, pvdok, pgok, porlv, uvok, emptylv;
    wire dbuf, dwatch, dldo, dlow, dlink, ddump, drst, dclk;
    ics55_pmu_front front(
        .av(avdd),.g(g),.sense(sense),.store(store),.aon(aon),.core(vcore),
        .cpu_reset(core_reset_n),.cpu_clk(boot_clock),.isocore(core_data_allowed),
        .bg(),.\ref (),.t0(trim[0]),.t1(trim[1]),.t2(trim[2]),.t3(trim[3]),.t4(trim[4]),
        .clk(clk),.rst(rst),.valid(valid),.refok(refok),.pvdok(pvdok),.pgok(pgok),
        .porlv(porlv),.uvok(uvok),.emptylv(emptylv),.dbuf(dbuf),.dwatch(dwatch),
        .dldo(dldo),.dlow(dlow),.dlink(dlink),.ddump(ddump),.drst(drst),.dclk(dclk),.diso(~isolate));
    pmu_island controller(
        .osc(clk),.reset_n(rst),.av_ok(valid),.ref_ok(refok),.pvd(pvdok),.pg(pgok),
        .por_n(porlv),.uv_n(uvok),.empty(emptylv),.takeover(takeover),
        .external_short(external_short),.clear_fault(clear_fault),.idle_ack(idle_ack),
        .wake(wake),.mode_req(mode_req),.buf_en(dbuf),.watch_en(dwatch),.ldo_en(dldo),
        .low(dlow),.link(dlink),.dump(ddump),.cpu_reset_n(drst),.core_clk(dclk),
        .isolate(isolate),.fault(fault),.mode_valid(mode_valid),.quiesce(quiesce),
        .mode(mode),.phase(phase),.reason(reason));
endmodule
