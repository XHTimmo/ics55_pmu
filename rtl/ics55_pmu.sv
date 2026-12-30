// Always-on supervisor, 1 MHz nominal. This block must NOT use VCORE for power.
// All external health inputs are qualified, level-shifted AON-domain signals.
module ics55_pmu #(
    parameter integer BG_TICKS=110, REF_TICKS=25, PVD_TICKS=20,
    parameter integer RAIL_TICKS=100, GOOD_TICKS=16, TIMEOUT_TICKS=260,
    parameter integer STOP_TICKS=5, WAKE_TICKS=20, DISCHARGE_TICKS=30
) (
    input wire clk_aon, clk_core, aon_reset_n,
    input wire avdd_ok, reverse_trip, short_trip,
    input wire reference_ok, pvd_good, pg, por_n, core_uv_n, core_empty,
    input wire [1:0] mode_req,       // AON mailbox: 0 RUN, 1 SLEEP, 2 STOP, 3 STANDBY
    input wire idle_ack, wake, clear_fault,
    output wire vref_en, pvd_en, ldo_en, ldo_low, connect_core, discharge,
    output wire core_reset_n, isolate, core_clk_req, quiesce,
    output wire [1:0] mode, output wire mode_valid,
    output wire fault, output reg [3:0] reason,
    output wire [3:0] phase
);
    localparam [3:0] COLD=0, BUFFER=1, WATCH=2, RAMP=3, QUALIFY=4, RUN=5,
                     DRAIN=6, SLEEP=7, STOP=8, RESUME=9, CUT=10, STANDBY=11, LOCK=12;
    localparam [3:0] F_TIMEOUT=1, F_REF=2, F_UV=3, F_RAIL=4, F_SHORT=5,
                     F_REVERSE=6, F_PREBIAS=7, F_IDLE=8;
    reg [3:0] state;
    reg [15:0] ticks, wait_count;
    reg [1:0] target;
    reg buffer_cmd, watch_cmd, rail_cmd, low_cmd, arm_ref, arm_uv, arm_rail;
    reg released, clk_cmd, isolation_cmd, wake_saved, request_armed;
    wire supply_n=aon_reset_n && avdd_ok;
    wire safe_n;
    // AON autonomous start. Supply loss always forces a complete cold restart.
    por_sync start_sync(.clk(clk_aon),.por_n(supply_n),.reset_n(safe_n));
    wire ref_bad=arm_ref && !reference_ok;
    wire uv_bad=arm_uv && !pvd_good;
    wire rail_bad=arm_rail && (!pg || !por_n || !core_uv_n);
    wire immediate=reverse_trip || short_trip || ref_bad || uv_bad || rail_bad;
    // Asynchronously capture a narrow fault even if both clocks are stopped.
    // Clear only once the FSM has removed all enables, never at a PG rebound.
    wire trip_n=supply_n && !immediate;
    reg tripped;
    always @(posedge clk_aon or negedge trip_n) begin
        if (!trip_n) tripped<=1;
        else if (state==COLD || (state==LOCK && clear_fault)) tripped<=0;
    end
    // Preserve short event classes through power-down. After masking, the
    // reference and PG signals also fall; they cannot identify the first trip.
    wire clear_events=state==COLD || (state==LOCK && clear_fault && empty && !immediate);
    wire [4:0] trip_sources={reverse_trip,short_trip,rail_bad,uv_bad,ref_bad};
    wire [4:0] captured;
    genvar f;
    generate for (f=0;f<5;f=f+1) begin: cause
        reg seen;
        wire set_async=trip_sources[f];
        always @(posedge clk_aon or posedge set_async) begin
            if (set_async) seen<=1;
            else if (clear_events) seen<=0;
        end
        assign captured[f]=seen;
    end endgenerate
    wire [4:0] causes=trip_sources | captured;
    wire permit=safe_n && !immediate && !tripped;
    assign vref_en=permit && buffer_cmd;
    assign pvd_en=permit && watch_cmd;
    assign ldo_en=permit && rail_cmd;
    assign connect_core=ldo_en;
    // Keep the shunt off for two AON cycles after opening the pass devices.
    // During cold start the reservoir is discharged before the buffer starts.
    reg [1:0] separated;
    always @(posedge clk_aon or negedge safe_n) begin
        if (!safe_n) separated<=0;
        else separated<={separated[0],!rail_cmd};
    end
    assign discharge=safe_n && (&separated) && !buffer_cmd && !rail_cmd;
    assign ldo_low=ldo_en && low_cmd;
    assign isolate=!permit || isolation_cmd;
    assign core_clk_req=permit && clk_cmd;
    assign quiesce=state==DRAIN || state==SLEEP || state==STOP || state==CUT || state==STANDBY;
    assign mode_valid=permit && (state==RUN || state==SLEEP || state==STOP || state==STANDBY);
    assign mode=state==SLEEP ? 2'd1 : state==STOP ? 2'd2 : state==STANDBY ? 2'd3 : 2'd0;
    assign phase=state;
    assign fault=state==LOCK || (safe_n && (immediate || (tripped && state!=COLD)));
    // POR/PG are not startup prerequisites for the LDO. Reset may be released
    // only after stable power AND two edges of the destination clock.
    wire release_n=permit && released && reference_ok && pvd_good && pg && por_n && core_uv_n;
    wire synchronized_n;
    por_sync cpu_sync(.clk(clk_core),.por_n(release_n),.reset_n(synchronized_n));
    // Explicit low clamp also covers a simulator starting with POR already low
    // and no destination clock edges. Deassertion still depends on both flops.
    assign core_reset_n=release_n && synchronized_n;

    (* ASYNC_REG="TRUE" *) reg [5:0] sync1,sync2;
    wire ref_ready=sync2[0], supply_good=sync2[1], rails_good=sync2[2] && sync2[3];
    wire empty=sync2[4], wake_seen=sync2[5];
    always @(posedge clk_aon or negedge safe_n) begin
        if(!safe_n) begin sync1<=0; sync2<=0; end
        else begin
            sync1<={wake,core_empty,por_n && core_uv_n,pg,pvd_good,reference_ok};
            sync2<=sync1;
        end
    end

    task automatic off_commands;
        begin
            buffer_cmd<=0; watch_cmd<=0; rail_cmd<=0; low_cmd<=0;
            arm_ref<=0; arm_uv<=0; arm_rail<=0; released<=0;
            isolation_cmd<=1; clk_cmd<=0;
        end
    endtask
    task automatic enter(input [3:0] next_state);
        begin state<=next_state; ticks<=0; wait_count<=0; end
    endtask
    task automatic lockout(input [3:0] why);
        begin off_commands(); enter(LOCK); reason<=why; end
    endtask

    always @(posedge clk_aon or negedge safe_n) begin
        if (!safe_n) begin
            off_commands(); enter(COLD); reason<=0; target<=0; wake_saved<=0; request_armed<=1;
        end else begin
            // Wake does not require the powered-down CPU to clear its old request.
            if (mode_req==0) request_armed<=1;
            if (ticks!=16'hffff) ticks<=ticks+1'b1;
            if (wait_count!=16'hffff) wait_count<=wait_count+1'b1;
            if (state!=LOCK && (immediate || (tripped && state!=COLD))) begin
                lockout(causes[4] ? F_REVERSE : causes[3] ? F_SHORT :
                        causes[2] ? F_RAIL : causes[1] ? F_UV : F_REF);
            end else case(state)
                COLD: begin
                    if (ticks>=BG_TICKS-1 && empty && permit) begin
                        buffer_cmd<=1; enter(BUFFER);
                    end else if (wait_count>=TIMEOUT_TICKS-1) lockout(F_PREBIAS);
                end
                BUFFER: begin
                    if (ticks>=REF_TICKS-1 && ref_ready) begin
                        watch_cmd<=1; arm_ref<=1; enter(WATCH);
                    end else if (wait_count>=TIMEOUT_TICKS-1) lockout(F_REF);
                end
                WATCH: begin
                    if (ticks>=PVD_TICKS-1 && supply_good && empty && core_empty) begin
                        rail_cmd<=1; arm_uv<=1; enter(RAMP);
                    end else if (wait_count>=TIMEOUT_TICKS-1) lockout(empty ? F_UV : F_PREBIAS);
                end
                RAMP: begin
                    if (ticks>=RAIL_TICKS-1 && rails_good) begin
                        // Request the CPU clock while the core remains isolated and
                        // in reset. Startup never waits for that clock to appear.
                        clk_cmd<=1;
                        enter(QUALIFY);
                    end
                    else if (wait_count>=TIMEOUT_TICKS-1) lockout(F_TIMEOUT);
                end
                QUALIFY: begin
                    if (!rails_good) lockout(F_RAIL);
                    else if (ticks>=GOOD_TICKS-1) begin
                        arm_rail<=1; clk_cmd<=1; released<=1; isolation_cmd<=0; enter(RUN);
                    end
                end
                RUN: begin
                    wake_saved<=0;
                    if (mode_req!=0 && request_armed && !wake_seen) begin
                        request_armed<=0; target<=mode_req; enter(DRAIN);
                    end
                end
                DRAIN: begin
                    if (wake_seen || mode_req==0) enter(RUN);
                    else if (idle_ack) begin
                        clk_cmd<=0;
                        if (target==1) enter(SLEEP);
                        else begin isolation_cmd<=1; enter(CUT); end
                    end else if (wait_count>=TIMEOUT_TICKS-1) lockout(F_IDLE);
                end
                SLEEP: if (wake_seen || mode_req==0) begin clk_cmd<=1; enter(RUN); end
                CUT: begin
                    if (wake_seen) wake_saved<=1;
                    if (ticks>=STOP_TICKS-1) begin
                        if (target==2) begin low_cmd<=1; enter(STOP); end
                        else begin off_commands(); enter(STANDBY); end
                    end
                end
                STOP: if (wake_seen || wake_saved || mode_req==0) begin
                    low_cmd<=0; enter(RESUME);
                end
                RESUME: if (ticks>=WAKE_TICKS-1 && rails_good) begin
                    clk_cmd<=1; isolation_cmd<=0; enter(RUN);
                end
                STANDBY: begin
                    if (wake_seen || mode_req==0) wake_saved<=1;
                    if (wake_saved && ticks>=DISCHARGE_TICKS-1) begin
                        wake_saved<=0; enter(COLD);
                    end
                end
                LOCK: if (clear_fault && !immediate && empty) begin
                    reason<=0; wake_saved<=0; enter(COLD);
                end
                default: lockout(F_TIMEOUT);
            endcase
        end
    end
endmodule
