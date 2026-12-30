`timescale 1ns/1ps
module pmu_tb;
    reg clk_aon=0, clk_core=0, aon_reset_n=1, avdd_ok=1;
    reg reverse_trip=0,short_trip=0,reference_ok=0,pvd_good=0,pg=0,por_n=0,core_uv_n=1,core_empty=1;
    reg [1:0] mode_req=0;
    reg idle_ack=0,wake=0,clear_fault=0;
    wire vref_en,pvd_en,ldo_en,ldo_low,connect_core,discharge,core_reset_n,isolate,core_clk_req,quiesce,mode_valid,fault;
    wire [1:0] mode;
    wire [3:0] reason,phase;
    wire [7:0] pvd_select;
    reg stop_aon=0, block_cpu=0;
    integer boots=0, events=0, i;
    ics55_pmu_top dut(.*);
    always #500 if(!stop_aon) clk_aon=~clk_aon;
    always #10 if(core_clk_req && !block_cpu) clk_core=~clk_core; else clk_core=0;
    initial #40000000 $fatal(1,"PMU timeout phase %0d",phase);
    always @(negedge clk_aon) if(aon_reset_n) begin
        if (discharge && (connect_core || ldo_en)) $fatal(1,"shunt overlap");
        if (ldo_en && !(vref_en && pvd_en && reference_ok && pvd_good && avdd_ok)) $fatal(1,"supply order");
        if (core_reset_n && !(pg && por_n && ldo_en)) $fatal(1,"unsafe reset release");
        if (ldo_low && (!isolate || core_clk_req)) $fatal(1,"STOP sequence");
        if (connect_core!==ldo_en || pvd_select!==8'h02) $fatal(1,"integration");
        if (mode_valid && mode==3 && (!isolate || ldo_en || vref_en || core_reset_n)) $fatal(1,"standby");
    end
    task tick; begin @(posedge clk_aon); #1; end endtask
    task safe; begin
        #1;
        if (core_reset_n!==0 || isolate!==1 || connect_core!==0 || core_clk_req!==0 || ldo_en!==0)
            $fatal(1,"unsafe output phase=%d reset=%b iso=%b switch=%b clk=%b en=%b",phase,core_reset_n,isolate,connect_core,core_clk_req,ldo_en);
    end endtask
    task clear; begin
        mode_req=0; reference_ok=0; pvd_good=0; pg=0; por_n=0; core_empty=1;
        repeat(4) tick; clear_fault=1; tick; clear_fault=0; tick;
        if(fault) $fatal(1,"failure to clear");
    end endtask
    task boot; begin
        block_cpu=1;
        wait(vref_en); #1;
        if(pvd_en || ldo_en || core_reset_n) $fatal(1,"early buffer");
        repeat(12) tick; reference_ok=1;
        wait(pvd_en); repeat(6) tick; pvd_good=1;
        wait(ldo_en); core_empty=0;
        repeat(45) tick; pg=1;
        repeat(25) tick; por_n=1;
        repeat(35) tick;
        if(!core_clk_req || core_reset_n || !isolate) $fatal(1,"guard bypass");
        wait(mode_valid); #1;
        if (core_reset_n) $fatal(1,"no destination clock");
        block_cpu=0;
        @(posedge clk_core); #1; if(core_reset_n) $fatal(1,"one edge release");
        @(posedge clk_core); #1; if(!core_reset_n || isolate || mode!=0) $fatal(1,"release");
        boots=boots+1;
    end endtask
    task request(input [1:0] value); begin
        repeat(3) tick; mode_req=value; tick;
        if (!quiesce || !core_clk_req) $fatal(1,"idle handshake");
        repeat(3) tick; idle_ack=1; tick; idle_ack=0;
        wait(mode_valid && mode==value); #5;
        if (core_clk_req) $fatal(1,"clock stopped late");
        if (value==1 && (!ldo_en || ldo_low || !core_reset_n)) $fatal(1,"sleep");
        if (value==2 && (!ldo_en || !ldo_low || !core_reset_n)) $fatal(1,"stop");
        if (value==3) safe;
    end endtask
    task resume; begin
        wake=1; repeat(4) tick; mode_req=0; wake=0;
        wait(mode_valid && mode==0); tick;
        if (!core_reset_n || !core_clk_req || isolate) $fatal(1,"retention lost");
    end endtask
    initial begin
        #1; aon_reset_n=0; avdd_ok=0;
        repeat(3) tick; safe; aon_reset_n=1; avdd_ok=1;
        // Non-monotone release: none of three short supply pulses may start the LDO.
        repeat(3) begin repeat(75) tick; avdd_ok=0; safe; repeat(3) tick; avdd_ok=1; end
        boot;
        request(1); repeat(10) tick; wake=1; repeat(4) tick; wake=0;
        repeat(10) tick;
        if (mode!=0 || quiesce || !core_reset_n) $fatal(1,"repeated stale request");
        mode_req=0; tick;
        request(2); repeat(10) tick; resume;
        request(3); reference_ok=0; pvd_good=0; pg=0; por_n=0;
        repeat(8) tick; wake=1; repeat(4) tick; wake=0; mode_req=0;
        repeat(120) tick; safe; core_empty=1; boot;
        // A wake coinciding with the power transition is not lost.
        mode_req=2; tick; idle_ack=1; tick; idle_ack=0; wake=1; repeat(3) tick;
        wake=0; mode_req=0; wait(phase==5); tick;
        for(i=0;i<8;i=i+1) begin
            if(i%2==0) request(2);
            @(negedge clk_aon); stop_aon=1; block_cpu=1; #77;
            case(i)
                0: pg=0;
                1: por_n=0;
                2: reference_ok=0;
                3: pvd_good=0;
                4: reverse_trip=1;
                5: short_trip=1;
                6: core_uv_n=0;
                7: avdd_ok=0;
            endcase
            safe; #120; pg=1; por_n=1; core_uv_n=1; reference_ok=1; pvd_good=1; reverse_trip=0; short_trip=0;
            safe; #2200; safe; stop_aon=0;
            if(i<7) begin
                repeat(3) tick; if(!fault || reason==0) $fatal(1,"no sticky fault");
                case(i)
                    0,1,6: if(reason!==4) $fatal(1,"rail flag");
                    2: if(reason!==2) $fatal(1,"ref flag");
                    3: if(reason!==3) $fatal(1,"pvd flag");
                    4: if(reason!==6) $fatal(1,"reverse flag");
                    5: if(reason!==5) $fatal(1,"short flag");
                endcase
                clear_fault=1; tick; clear_fault=0;
                if(!fault) $fatal(1,"unsafe clear with prebias");
                clear;
            end else begin
                reference_ok=0; pvd_good=0; pg=0; por_n=0; core_empty=1; mode_req=0; avdd_ok=1;
            end
            events=events+1; boot;
        end
        // Busy core cannot be silently power gated.
        mode_req=3; repeat(265) tick; safe;
        if(!fault || reason!=8) $fatal(1,"idle timeout"); clear;
        // No reference, no PVD, no PG and no empty indication must fail closed.
        repeat(390) tick; safe; if(reason!=2) $fatal(1,"ref timeout"); clear;
        wait(vref_en); reference_ok=1; repeat(300) tick; safe;
        if(reason!=3) $fatal(1,"pvd timeout"); clear;
        wait(vref_en); reference_ok=1; wait(pvd_en); pvd_good=1;
        wait(ldo_en); repeat(265) tick; safe; if(reason!=1) $fatal(1,"startup timeout"); clear;
        core_empty=0; repeat(270) tick; safe; if(reason!=7) $fatal(1,"prebias"); clear;
        boot;
        $display("PASS %0d boots, %0d asynchronous faults, 4 modes, timeout and prebias protection",boots,events);
        $finish;
    end
endmodule
