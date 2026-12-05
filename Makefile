CXX ?= c++
CXXFLAGS ?= -O2 -g0
QT_FLAGS = $(shell pkg-config --cflags Qt6Widgets)
QT_LIBS = $(shell pkg-config --libs Qt6Widgets)
CPPFLAGS += -Wall -Wextra -Wpedantic -std=c++17 -fPIC
.PHONY: all rust dashboard test fmt lint clean
all: rust dashboard

rust:
	cargo build --locked --release

dashboard: build/agy-proxy-dashboard
build/agy-proxy-dashboard: dashboard/main.cpp dashboard/window.cpp dashboard/window.h
	@pkg-config --exists Qt6Widgets
	@mkdir -p build
	$(CXX) $(CPPFLAGS) $(CXXFLAGS) $(QT_FLAGS) dashboard/main.cpp dashboard/window.cpp -o $@ $(QT_LIBS)

build/dashboard-test: tests/dashboard.cpp dashboard/window.cpp dashboard/window.h
	@mkdir -p build
	$(CXX) $(CPPFLAGS) $(CXXFLAGS) $(QT_FLAGS) -Idashboard tests/dashboard.cpp dashboard/window.cpp -o $@ $(QT_LIBS)

test: all build/dashboard-test
	cargo test --locked --all-targets
	python3 tests/system.py
fmt:
	cargo fmt --all
	clang-format -i dashboard/*.cpp dashboard/*.h tests/dashboard.cpp
lint:
	cargo fmt --all --check
	cargo clippy --locked --all-targets -- -D warnings
	clang-format --dry-run --Werror dashboard/*.cpp dashboard/*.h tests/dashboard.cpp
clean:
	cargo clean
	rm -f build/agy-proxy-dashboard build/dashboard-test
