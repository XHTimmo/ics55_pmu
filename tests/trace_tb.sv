`timescale 1ns/1ps
// Input file is a change list in ns, not a periodic resampling of analog edges.
module trace_tb;
    reg clk_aon=0,clk_core=0,aon_reset_n=1,avdd_ok=1;
    reg core_uv_n=0,reverse_trip=0,short_trip=0,reference_ok=0,pvd_good=0,pg=0,por_n=0,core_empty=1;
    reg [1:0] mode_req=0;
    reg idle_ack=0,wake=0,clear_fault=0;
    wire vref_en,pvd_en,ldo_en,ldo_low,connect_core,discharge,core_reset_n,isolate,core_clk_req,quiesce,mode_valid,fault;
    wire [1:0] mode;
    wire [3:0] reason,phase;
    wire [7:0] pvd_select;
    ics55_pmu_top dut(.*);
    always #500 clk_aon=~clk_aon;
    always #10 if(core_clk_req) clk_core=~clk_core; else clk_core=0;
    integer fd,outfile,when_ns,last=0,n;
    reg [13:0] signals;
    wire [19:0] status={phase,reason,vref_en,pvd_en,ldo_en,ldo_low,connect_core,discharge,
                        core_reset_n,isolate,core_clk_req,mode_valid,fault,quiesce};
    initial begin
        fd=$fopen("events.txt","r"); outfile=$fopen("control.txt","w");
        if(!fd || !outfile) $fatal(1,"trace I/O");
        #1; aon_reset_n=0; avdd_ok=0;
        #500; aon_reset_n=1; last=501;
        while(!$feof(fd)) begin
            n=$fscanf(fd,"%d %b",when_ns,signals);
            if(n==2) begin
                if(when_ns<last) $fatal(1,"nonmonotone");
                #(when_ns-last);
                {core_uv_n,avdd_ok,reference_ok,pvd_good,pg,por_n,core_empty,short_trip,reverse_trip,
                 mode_req,idle_ack,wake,clear_fault}=signals;
                last=when_ns;
            end else if(!$feof(fd)) $fatal(1,"bad trace record");
        end
        #5; $finish;
    end
    always @(status) if ($time>=1) begin
        #0.1;
        if (discharge && connect_core) $fatal(1,"discharge overlap");
        if (core_reset_n && !(pg && por_n && pvd_good && reference_ok && avdd_ok && ldo_en))
            $fatal(1,"release during invalid supply");
        $fdisplay(outfile,"%0d %05h",$time,status);
    end
endmodule
