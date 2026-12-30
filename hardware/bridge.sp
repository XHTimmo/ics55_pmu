* OD33 interfaces. Commands are driven from the live low-voltage AON domain.
.subckt pmu_inv a y v g
Xp y a v v pmod3p3_lp w=2u l=.5u nf=1 mr=1
Xn y a g g nmod3p3_lp w=1u l=.5u nf=1 mr=1
.ends pmu_inv
.subckt pmu_and33 a b y av g
Xpa n a av av pmod3p3_lp w=3u l=.5u nf=1 mr=1
Xpb n b av av pmod3p3_lp w=3u l=.5u nf=1 mr=1
Xna n a m g nmod3p3_lp w=3u l=.5u nf=1 mr=1
Xnb m b g g nmod3p3_lp w=3u l=.5u nf=1 mr=1
Xout n y av g pmu_inv
.ends pmu_and33
.subckt pmu_lv_inv a y v g
Xp y a v v pm1p2_svt_lp w=1u l=.12u nf=1 mr=1
Xn y a g g nm1p2_svt_lp w=.5u l=.12u nf=1 mr=1
.ends pmu_lv_inv
.subckt pmu_down a y low g
* OD gate only faces AVDD; the second inverter restores polarity on VAON.
Xp b a low low pmod3p3_lp w=3u l=.5u nf=1 mr=1
Xn b a g g nmod3p3_lp w=1u l=.5u nf=1 mr=1
Xrestore b y low g pmu_lv_inv
.ends pmu_down
.subckt pmu_up d y low high ready g
* Weak cross-coupled high-side PMOS pair. Force output low during AON reset.
Xinv d db low g pmu_lv_inv
Xpd q qb high high pmod3p3_lp w=.5u l=2u nf=1 mr=1
Xpb qb q high high pmod3p3_lp w=.5u l=2u nf=1 mr=1
Xnd q d g g nmod3p3_lp w=10u l=.5u nf=1 mr=4
Xnb qb db g g nmod3p3_lp w=10u l=.5u nf=1 mr=4
Xna n qb m g nmod3p3_lp w=3u l=.5u nf=1 mr=1
Xnr m ready g g nmod3p3_lp w=3u l=.5u nf=1 mr=1
Xpa n qb high high pmod3p3_lp w=3u l=.5u nf=1 mr=1
Xpr n ready high high pmod3p3_lp w=3u l=.5u nf=1 mr=1
Xlast n y high g pmu_inv
.ends pmu_up
.subckt pmu_power_driver a gate av g
* Tapered four-stage non-inverting driver. Last stage drives the link and cap FETs.
Xp1 b a av av pmod3p3_lp w=8u l=.5u nf=1 mr=1
Xn1 b a g g nmod3p3_lp w=4u l=.5u nf=1 mr=1
Xp2 c b av av pmod3p3_lp w=8u l=.5u nf=1 mr=4
Xn2 c b g g nmod3p3_lp w=4u l=.5u nf=1 mr=4
Xp3 e c av av pmod3p3_lp w=8u l=.5u nf=1 mr=16
Xn3 e c g g nmod3p3_lp w=4u l=.5u nf=1 mr=16
Xp4 gate e av av pmod3p3_lp w=8u l=.5u nf=1 mr=64
Xn4 gate e g g nmod3p3_lp w=4u l=.5u nf=1 mr=64
.ends pmu_power_driver
.subckt pmu_isolate d en y core g
* Both inputs are 1.2 V signals; receiving logic is in the core domain.
Xpa n d core core pm1p2_svt_lp w=1u l=.12u nf=1 mr=1
Xpb n en core core pm1p2_svt_lp w=1u l=.12u nf=1 mr=1
Xna n d m g nm1p2_svt_lp w=1u l=.12u nf=1 mr=1
Xnb m en g g nm1p2_svt_lp w=1u l=.12u nf=1 mr=1
Xinv n y core g pmu_lv_inv
.ends pmu_isolate
