* Physical mixed-signal boundary. First eleven pins are rails, external networks and CPU outputs.
* t0..t4 are AVDD-domain straps; all control and monitor pins are in the AON domain.
* diso is active-high permission, the complement of the RTL isolate request.
.subckt ics55_pmu_front av g sense store aon core cpu_reset cpu_clk isocore bg ref
+ t0 t1 t2 t3 t4 clk rst valid refok pvdok pgok porlv uvok emptylv
+ dbuf dwatch dldo dlow dlink ddump drst dclk diso
Xosc av g ck33 ics55_lsi
Xboot av g bg avvalid aon ics55_boot
Xmon av g bg ref core aon window_ok avvalid refvalid empty ics55_aon
* Spike rejection on release only. Unfiltered window_ok disarms the output immediately.
Xguardrc window_ok armed g re_ppo_sab_3t w=0.6u l=150u mr=1 flag_cc=1
Xguardcap armed g g mom_3t lf=30u nf=80 bm=1 tm=3 mr=1 shielding=0
Xguardinv window_ok bad av g pmu_inv
Xguarddis armed bad g g nmod3p3_lp w=3u l=.5u nf=1 mr=1
Xqualify armed window_ok ready av g pmu_and33
Xclock ck33 clk aon g pmu_down
Xready ready rst aon g pmu_down
Xav avvalid valid aon g pmu_down
Xrefgood refvalid refok aon g pmu_down
Xpvdgood pvd pvdok aon g pmu_down
Xpg pg pgok aon g pmu_down
Xguard uv uvok aon g pmu_down
Xempty empty emptylv aon g pmu_down
Xporlv por rst porlv aon g pmu_isolate
Xbuf dbuf buf aon av ready g pmu_up
Xwatch dwatch watch aon av ready g pmu_up
Xldo dldo en aon av ready g pmu_up
Xlow dlow low aon av ready g pmu_up
Xgate dlink pass aon av ready g pmu_up
Xshunt ddump bleed aon av ready g pmu_up
Xdrive pass swt av g pmu_power_driver
Xbleed bleed dump av g pmu_power_driver
Xisol diso aon isocore core g pmu_isolate
* STOP retains reset release. Direct clamp beats the power switch during rail loss.
Xrelease drst rst cpu_reset core g pmu_isolate
Xclk dclk core cpu_clk core g pmu_isolate
Xpm av g sense buf watch en low swt dump bg ref raw store core pvd pg por uv t0 t1 t2 t3 t4 ics55_pmu_analog
.ends ics55_pmu_front
