* Fast core undervoltage detector. 3.3 V domain, high when VCORE is good.
* VREF-derived threshold. Not a substitute for the independent AON supply reset.
.subckt ics55_core_guard av g ref core valid
Xtop ref set g re_ppo_sab_3t w=0.6u l=4.6u mr=1 flag_cc=1
Xbottom set g g re_ppo_sab_3t w=0.6u l=150u mr=1 flag_cc=1
Xbias bp bp av av pmod3p3_lp w=4u l=1u nf=1 mr=1
Xres bp g g re_ppo_sab_3t w=0.6u l=70u mr=1 flag_cc=1
Xtail src bp av av pmod3p3_lp w=8u l=1u nf=1 mr=1
Xleft mirror core src av pmod3p3_lp w=6u l=0.8u nf=1 mr=1
Xright sense set src av pmod3p3_lp w=6u l=0.8u nf=1 mr=1
Xm1 mirror mirror g g nmod3p3_lp w=4u l=1u nf=1 mr=1
Xm2 sense mirror g g nmod3p3_lp w=4u l=1u nf=1 mr=1
Xsecond inv bp av av pmod3p3_lp w=4u l=1u nf=1 mr=1
Xgain inv sense g g nmod3p3_lp w=4u l=1u nf=1 mr=1
Xbufp valid inv av av pmod3p3_lp w=2u l=0.5u nf=1 mr=1
Xbufn valid inv g g nmod3p3_lp w=1u l=0.5u nf=1 mr=1
.ends ics55_core_guard
