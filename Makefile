PYTHON ?= python3
POR ?= ../ics55_por
-include local.mk
IVERILOG ?= iverilog
VVP ?= vvp
YOSYS ?= yosys
NGSPICE ?= ngspice
JOBS ?= 6
export VVP MODEL NGSPICE JOBS
export PYTHONPATH := $(CURDIR):$(abspath ../ics55_ldo):$(abspath ../ics55_bgr):$(abspath ../ics55_cmp):$(abspath ../ics55_analoglib):$(PYTHONPATH)
RTL := $(POR)/rtl/por_sync.v rtl/ics55_pmu.sv rtl/ics55_pmu_top.sv
IV := $(IVERILOG) $(IVFLAGS) -g2012
.PHONY: test rtl synth trace replay normal pex reverse guard loss negative cosim verify

test: rtl replay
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

verify: test normal pex reverse guard loss negative cosim
	$(PYTHON) summarize.py
	$(PYTHON) plot.py
