// Logical macro connectivity. Voltage-domain interfaces and AON monitors
// are explicit integration inputs, not generated digital power rails.
module ics55_pmu_top (
    input wire clk_aon,clk_core,aon_reset_n,avdd_ok,reverse_trip,short_trip,
    input wire reference_ok,pvd_good,pg,por_n,core_uv_n,core_empty,
    input wire [1:0] mode_req,
    input wire idle_ack,wake,clear_fault,
    output wire vref_en,pvd_en,ldo_en,ldo_low,connect_core,discharge,core_reset_n,
    output wire isolate,core_clk_req,quiesce,mode_valid,fault,
    output wire [1:0] mode,
    output wire [3:0] reason,phase,
    output wire [7:0] pvd_select
);
    // PLS=1 (2.87/2.70 V), backed up by the independent AVDD supervisor.
    assign pvd_select=8'h02;
    ics55_pmu controller(.*);
endmodule
