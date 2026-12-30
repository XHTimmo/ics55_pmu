// 25..60 kHz boot island. CPU boot clock is the actual LSI, never a TB source.
// Retimed falling-edge enable guarantees whole LSI pulses during normal mode changes.
module pmu_island(
    input wire osc, reset_n, av_ok, ref_ok, pvd, pg, por_n, uv_n, empty,
    input wire takeover, external_short, clear_fault, idle_ack, wake,
    input wire [1:0] mode_req,
    output wire buf_en, watch_en, ldo_en, low, link, dump, cpu_reset_n,
    output wire core_clk, isolate, fault, mode_valid, quiesce,
    output wire [1:0] mode,
    output wire [3:0] phase, reason
);
    wire request;
    reg open;
    always @(negedge osc or negedge reset_n) begin
        if (!reset_n) open<=0;
        else open<=request;
    end
    assign core_clk=osc && open;
    ics55_pmu #(.BG_TICKS(7),.REF_TICKS(3),.PVD_TICKS(3),.RAIL_TICKS(7),
        .GOOD_TICKS(3),.TIMEOUT_TICKS(18),.STOP_TICKS(2),.WAKE_TICKS(3),.DISCHARGE_TICKS(4)) ctrl(
        .clk_aon(osc),.clk_core(core_clk),.aon_reset_n(reset_n),.avdd_ok(av_ok),
        .reverse_trip(takeover),.short_trip(external_short),.reference_ok(ref_ok),
        .pvd_good(pvd),.pg(pg),.por_n(por_n),.core_uv_n(uv_n),.core_empty(empty),
        .mode_req(mode_req),.idle_ack(idle_ack),.wake(wake),.clear_fault(clear_fault),
        .vref_en(buf_en),.pvd_en(watch_en),.ldo_en(ldo_en),.ldo_low(low),.connect_core(link),
        .discharge(dump),.core_reset_n(cpu_reset_n),.isolate(isolate),.core_clk_req(request),
        .quiesce(quiesce),.mode(mode),.mode_valid(mode_valid),.fault(fault),.reason(reason),.phase(phase));
endmodule
