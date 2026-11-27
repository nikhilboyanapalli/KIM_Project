# ============================================================
# KIM — Root Makefile
# Provides unified build, run, test, and clean targets
# ============================================================

.PHONY: all build run test code clean setup help

all: build

help:
	@echo "KIM — Advanced Keyboard Interrupt Handler System"
	@echo "Available commands:"
	@echo "  make setup   - Verify prerequisites and install dependencies"
	@echo "  make build   - Compile the xv6 kernel and user programs"
	@echo "  make run     - Launch xv6 in QEMU and open the Python GUI"
	@echo "  make test    - Run the complete 32-test automated verification suite"
	@echo "  make code    - Display source code evidence for Screenshot 6"
	@echo "  make clean   - Remove all compiled objects, images, and logs"

setup:
	@bash setup.sh

build:
	@$(MAKE) -C xv6 xv6.img fs.img

run:
	@bash run_kim.sh

test:
	@bash tests/test_qemu.sh

code:
	@bash scripts/show_kernel_code.sh

clean:
	@bash scripts/clean.sh
