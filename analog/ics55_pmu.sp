* Signal voltages are local to their respective domains. AVDD first, common GND.
* PLS=1: use the external 30k/10k divider on sense. RC branch goes on store.
* Independent AON and qualified analog drive levels are required; see README.
.subckt ics55_pmu_analog avdd g sense refen pvden ldoen low link dump bg ref raw store core supplyok pg por_n uv_n t0 t1 t2 t3 t4
Xbg avdd g bg t0 t1 t2 t3 t4 ics55_bgr
Xref avdd g bg refen ref ics55_vref
Xwatch avdd g ref sense pvden supplyok g avdd g g g g g g ics55_pvd
Xreg avdd g ref ldoen low raw pg ics55_ldo
* GND-referenced body: no PMOS well diode from a prebiased core to AVDD.
Xlink raw link core g nmod3p3_lp w=10u l=0.5u nf=1 mr=400
* Isolate the 470 nF reservoir as well as VCORE. Discharge it only after break.
Xcap raw link store g nmod3p3_lp w=10u l=0.5u nf=1 mr=600
Xdump store dump g g nmod3p3_lp w=10u l=0.5u nf=1 mr=8
* Passive fallbacks. Fast turn-off needs an active AON driver, not these bleeds.
Xleak link g g re_ppo_sab_3t w=0.6u l=150u mr=1 flag_cc=1
Xbleed core g g re_ppo_sab_3t w=0.6u l=105u mr=1 flag_cc=1
Xreset core avdd g por_n ics55_por_rc
Xguard avdd g ref core uv_n ics55_core_guard
.ends ics55_pmu_analog
