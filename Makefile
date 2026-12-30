PYTHON ?= python3
POR ?= ../ics55_por
-include local.mk
IVERILOG ?= iverilog
VVP ?= vvp
YOSYS ?= yosys
NGSPICE ?= ngspice
JOBS ?= 6
VERILATOR ?= verilator
NG_PREFIX ?= /usr/local
PDK ?= $(HOME)/icsprout55-pdk
STA ?= sta
YOSYS_MAP ?= $(YOSYS)
export VVP MODEL NGSPICE JOBS PDK STA YOSYS_MAP
export PYTHONPATH := $(CURDIR):$(abspath ../ics55_ldo):$(abspath ../ics55_bgr):$(abspath ../ics55_cmp):$(abspath ../ics55_analoglib):$(PYTHONPATH)
RTL := $(POR)/rtl/por_sync.v rtl/ics55_pmu.sv rtl/ics55_pmu_top.sv
IV := $(IVERILOG) $(IVFLAGS) -g2012
.PHONY: test rtl synth trace replay normal pex reverse guard loss negative cosim verify

test: rtl replay island-replay
	$(PYTHON) -m unittest discover -s tests -v

rtl:
	mkdir -p build
	$(IV) -s pmu_tb -o build/pmu.vvp $(RTL) tests/pmu_tb.sv
	$(VVP) build/pmu.vvp

synth:
	mkdir -p build
	$(YOSYS) -ql build/synth.log -p 'read_verilog -sv $(RTL); synth -top ics55_pmu_top; check -assert; write_verilog -noattr build/gate.v'
	$(IV) -s pmu_tb -o build/gate.vvp build/gate.v tests/pmu_tb.sv
	$(VVP) build/gate.vvp

trace: synth
	$(IV) -s trace_tb -o build/trace.vvp $(RTL) tests/trace_tb.sv
	$(IV) -s trace_tb -o build/gate_trace.vvp build/gate.v tests/trace_tb.sv

replay: trace
	$(PYTHON) tests/replay.py

normal pex reverse:
	$(PYTHON) analog_test.py $@

guard:
	$(PYTHON) guard.py
loss:
	$(PYTHON) loss.py
negative:
	$(PYTHON) loss.py --negative
cosim: trace
	$(PYTHON) cosim.py
	$(PYTHON) tests/replay.py --export

.PHONY: live live-pex live-mapped island island-replay island-map island-check island-verify cdl cdl-boot cdl-check
island: build/liveobj/Vpmu_island
build/liveobj/Vpmu_island: $(RTL) rtl/pmu_island.sv hardware/live.cpp
	mkdir -p build
	$(VERILATOR) --cc --exe --build --Mdir build/liveobj -j 4 -Wno-fatal --top-module pmu_island $(RTL) rtl/pmu_island.sv $(abspath hardware/live.cpp) -CFLAGS '-I$(NG_PREFIX)/include -std=c++17' -LDFLAGS '-L$(NG_PREFIX)/lib -Wl,-rpath,$(NG_PREFIX)/lib -lngspice'

live live-pex: island
	$(PYTHON) live.py $@

island-check:
	$(PYTHON) live_check.py

island-replay:
	mkdir -p build
	$(YOSYS) -ql build/system.log -p 'read_verilog -sv $(RTL) rtl/pmu_island.sv hardware/pmu_top.sv; hierarchy -check -top ics55_pmu_system; synth -top ics55_pmu_system; check -assert; write_json build/system.json'
	$(PYTHON) assembly.py
	$(IV) -s island_tb -o build/island_rtl.vvp $(RTL) rtl/pmu_island.sv tests/island_tb.sv
	@set -e; for f in reports/island_events/*.txt; do $(VVP) build/island_rtl.vvp +TRACE=$$f; done

island-map:
	$(PYTHON) hardware/map.py
	$(IV) -s island_tb -o build/island_mapped.vvp tests/island_tb.sv build/9t.v build/9t-models.v
	@set -e; for f in reports/island_events/*.txt; do $(VVP) build/island_mapped.vvp +TRACE=$$f; done

live-mapped: island-map
	$(VERILATOR) --cc --exe --build --Mdir build/mappedobj -j 4 -Wno-fatal --top-module pmu_island build/9t.v build/9t-models.v $(abspath hardware/live.cpp) -CFLAGS '-I$(NG_PREFIX)/include -std=c++17' -LDFLAGS '-L$(NG_PREFIX)/lib -Wl,-rpath,$(NG_PREFIX)/lib -lngspice'
	$(PYTHON) live.py live-mapped

cdl: island-map
	$(PYTHON) hardware/transistors.py
cdl-boot: island-map
	$(PYTHON) hardware/transistors.py --run
cdl-check:
	$(PYTHON) hardware/transistors.py --check

island-verify: test live live-pex live-mapped
	@set -e; for f in build/reports/island_events/*.txt; do $(VVP) build/island_mapped.vvp +TRACE=$$f; done
	$(PYTHON) hardware/evidence.py
	$(PYTHON) hardware/plot.py

verify: test normal pex reverse guard loss negative cosim
	$(PYTHON) summarize.py
	$(PYTHON) plot.py
