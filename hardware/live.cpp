// In-process, causal ngspice/Verilator bridge. The DUT supplies its own clock.
#include "Vpmu_island.h"
#include <ngspice/sharedspice.h>
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>

static Vpmu_island *controller;
static bool failed=false;
static double now=0, last=-1;
static std::string scenario;
static const char *sources[]={"vbufcmd","vwatchcmd","vldocmd","vlowcmd","vlinkcmd","vdumpcmd","vrstcmd","vclkcmd","visocmd"};
struct Drive {
    double edge=-1, old=0, target=0;
    double value(double t) const {return old+(target-old)*std::clamp((t-edge-1e-9)/2e-9,0.,1.);}
    void set(double t,bool logic) {
        if (target==logic) return;
        old=value(t); target=logic; edge=t;
    }
};
static std::array<Drive,9> drive;
static int message(char *s,int,void*) {
    if(strcasestr(s,"error:") || strcasestr(s,"aborted") || strcasestr(s,"timestep too small")) failed=true;
    fprintf(stderr,"%s\n",s);return 0;
}
static int stop(int,bool,bool,int,void*) {failed=true;return 0;}
static int voltage(double *out,double t,char *name,int,void*) {
    for (int i=0;i<9;i++) if(!strcasecmp(name,sources[i])) {
        *out=drive[i].value(t);return 0;
    }
    failed=true;return 1;
}
static int sync_step(double t,double *dt,double,int,int,int,void*) {
    for (auto &d:drive) if(t-d.edge<4e-9) *dt=std::min(*dt,.25e-9);
    return 0;
}
static int sample(pvecvaluesall vec,int,int,void*) {
    auto &dut=*controller;
    double t=-1;
    const char *nets[]={"av","aon","clk","rst","valid","refok","pvdok","pgok","porlv","uvok","emptylv",
        "bg","ref","raw","core","swt","cap","cpu_reset","cpu_clk","vav#branch","uv","ready","buf","en","low","dump","isocore"};
    std::array<double,27> val{};
    unsigned found=0;
    for(int j=0;j<vec->veccount;j++) {
        auto p=vec->vecsa[j];
        if(p->is_scale) { t=p->creal;continue; }
        for (int i=0;i<27;i++) if(!strcmp(nets[i],p->name)) {
            val[i]=p->creal; found|=1u<<i; break;
        }
    }
    if(t<0 || found!=((1u<<27)-1) || t<last) {
        if(!failed) fprintf(stderr,"incomplete trace t=%g pins=%x\n",t,found);
        failed=true;return 0;
    }
    for(auto v:val) if(!std::isfinite(v)) failed=true;
    last=t;now=t*1e6;
    // Analog-to-logic conversion only at AON signal pins, with ordinary
    // CMOS threshold semantics. No thresholds on BGR, AVDD or VCORE here.
    auto pin=[&](int i){return val[i]>std::max(0.15,val[1]*.5);};
    dut.osc=pin(2);dut.reset_n=pin(3);dut.av_ok=pin(4);dut.ref_ok=pin(5);
    dut.pvd=pin(6);dut.pg=pin(7);dut.por_n=pin(8);dut.uv_n=pin(9);dut.empty=pin(10);
    dut.external_short=0;dut.takeover=scenario=="takeover" && now>=1150 && now<1350;
    dut.clear_fault=now>=1500 && now<1620;
    dut.mode_req=0;dut.wake=0;dut.idle_ack=0;
    if(scenario=="modes") {
        for (int j=0;j<3;j++) {
            const double start=1150+560*j;
            if(now>=start && now<start+300) dut.mode_req=j+1;
            if(now>=start+60 && now<start+180) dut.idle_ack=1;
            if(now>=start+260 && now<start+390) dut.wake=1;
        }
    }
    dut.eval();
    int bits[]={dut.buf_en,dut.watch_en,dut.ldo_en,dut.low,dut.link,dut.dump,dut.cpu_reset_n,dut.core_clk,!dut.isolate};
    for(int i=0;i<9;i++) drive[i].set(t,bits[i]);
    if(dut.link && dut.dump) failed=true;
    printf("%.12g",now);
    for(auto v:val) printf(",%.10g",v);
    printf(",%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d\n",dut.phase,dut.reason,dut.buf_en,dut.watch_en,
           dut.ldo_en,dut.low,dut.link,dut.dump,dut.cpu_reset_n,dut.core_clk,dut.isolate,dut.fault,dut.mode_valid,dut.mode);
    return 0;
}
int main(int argc,char **argv) {
    if(argc!=3) return 2;
    VerilatedContext ctx;ctx.threads(1);
    Vpmu_island dut(&ctx);controller=&dut;
    scenario=argv[1];
    ngSpice_Init(message,nullptr,stop,sample,[](pvecinfoall,int,void*){return 0;},nullptr,nullptr);
    int id=1;ngSpice_Init_Sync(voltage,nullptr,sync_step,&id,nullptr);
    char opt[]="set ngbehavior=hsa", source[]="source live.cir", run[]="run";
    puts("us,av,aon,clk,rst,valid,refok,pvdok,pgok,porlv,uvok,emptylv,bg,ref,raw,core,swt,cap,cpu_reset,cpu_clk,iav,uv,ready,buf,en,low,dump,isocore,phase,reason,buf_en,watch_en,ldo_en,lp_cmd,link_cmd,dump_cmd,release,core_clk,iso,fault,mode_valid,mode");
    char threads[]="set num_threads=1",seed[]="setseed 7781";
    if(ngSpice_Command(threads)||ngSpice_Command(seed)||ngSpice_Command(opt)||ngSpice_Command(source)||ngSpice_Command(run)) failed=true;
    dut.final();
    fprintf(stderr,"end_us=%.9f failed=%d\n",now,failed);
    return failed || std::abs(now-std::atof(argv[2]))>.001;
}
