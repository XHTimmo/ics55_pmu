`timescale 1ns/1ps
// Replay the ordered pin changes seen at accepted ngspice steps. Deliberately
// rescale to 10 ns per change: functional comparison, not an SDF timing check.
module island_tb;
    reg [15:0] stimulus;
    wire osc, reset_n, av_ok, ref_ok, pvd, pg, por_n, uv_n, empty;
    wire takeover, external_short, clear_fault, idle_ack, wake;
    wire [1:0] mode_req;
    assign {osc,reset_n,av_ok,ref_ok,pvd,pg,por_n,uv_n,empty,takeover,
            external_short,clear_fault,idle_ack,wake,mode_req}=stimulus;
    wire buf_en,watch_en,ldo_en,low,link,dump,cpu_reset_n,core_clk,isolate,fault,mode_valid,quiesce;
    wire [1:0] mode;
    wire [3:0] phase,reason;
    pmu_island dut(.*);
    wire [20:0] result={buf_en,watch_en,ldo_en,low,link,dump,cpu_reset_n,core_clk,isolate,fault,mode_valid,mode,phase,reason};
    reg [20:0] expected;
    reg [15:0] next_pins;
    string filename;
    integer fd,rc,n=0;
    real t;
    initial begin
        if (!$value$plusargs("TRACE=%s",filename)) $fatal(1,"TRACE required");
        fd=$fopen(filename,"r"); if (!fd) $fatal(1,"missing events");
        stimulus='1; #10; stimulus=0; #10;
        while(!$feof(fd)) begin
            rc=$fscanf(fd,"%f %h %h",t,next_pins,expected);
            if(rc==3) begin
                stimulus=next_pins; #10; n=n+1;
                if(result!==expected) $fatal(1,"%s: %f us pins=%h got %h expected %h",filename,t,stimulus,result,expected);
                if(link && dump) $fatal(1,"contention");
            end else if(!$feof(fd)) $fatal(1,"corrupt trace");
        end
        if(n<25 || phase!==5 || !cpu_reset_n) $fatal(1,"incomplete startup");
        $display("PASS %s %0d changes",filename,n);
        $finish;
    end
endmodule
