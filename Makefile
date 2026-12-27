CXX ?= g++
PYTHON ?= python3
CXXFLAGS ?= -std=c++11 -O2 -Wall -Wextra -Werror -pedantic

.PHONY: demo test scenarios firmware clean
demo: build/replay
	$(PYTHON) lab.py

build/replay: replay.cpp sensor.hpp packet.hpp
	mkdir -p build
	$(CXX) $(CXXFLAGS) replay.cpp -o $@

scenarios: build/replay
	$(PYTHON) lab.py all

test: build/replay
	$(PYTHON) -m unittest -v
	$(PYTHON) lab.py all

firmware:
	pio run

clean:
	rm -f build/replay
