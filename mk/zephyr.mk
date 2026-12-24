ZEPHYR_VERSION ?= v4.5.0
ZEPHYR_OUT     ?= $(abspath $(BUILD)/zephyr)
ZEPHYR_WS      ?= $(ZEPHYR_OUT)/$(ZEPHYR_VERSION)
ZEPHYR_VENV    ?= $(ZEPHYR_OUT)/venv
ZEPHYR_QEMU    ?= qemu-system-arm
ZEPHYR_WS_DONE  = $(ZEPHYR_WS)/.$(ZEPHYR_VERSION)
ZEPHYR_PY_DONE  = $(ZEPHYR_VENV)/.installed
ifneq ($(ZEPHYR_SDK),)
ZEPHYR_TC = ZEPHYR_TOOLCHAIN_VARIANT=zephyr ZEPHYR_SDK_INSTALL_DIR=$(ZEPHYR_SDK)
else
ZEPHYR_TC = ZEPHYR_TOOLCHAIN_VARIANT=gnuarmemb \
            GNUARMEMB_TOOLCHAIN_PATH=$$(dirname $$(dirname $$(command -v $(ARM_CC))))
endif
ZEPHYR_ENV = PATH=$(ZEPHYR_VENV)/bin:$$PATH ZEPHYR_BASE=$(ZEPHYR_WS)/zephyr $(ZEPHYR_TC)

# The fields are the Zephyr board, the QEMU machine and the QEMU CPU.
ZEPHYR_BOARDS = qemu_cortex_m3:lm3s6965evb:cortex-m3 \
                mps2/an521/cpu0:mps2-an521:cortex-m33

ZEPHYR_TESTS = test/zephyr test/zephyr/zero_latency

$(ZEPHYR_WS_DONE):
	uv venv -q --allow-existing $(ZEPHYR_VENV)
	VIRTUAL_ENV=$(ZEPHYR_VENV) uv pip install -q west
	$(ZEPHYR_VENV)/bin/west init -m https://github.com/zephyrproject-rtos/zephyr \
		--mr $(ZEPHYR_VERSION) -o=--depth=1 $(ZEPHYR_WS)
	cd $(ZEPHYR_WS) && $(ZEPHYR_VENV)/bin/west config manifest.project-filter -- '-.*,+cmsis_6'
	cd $(ZEPHYR_WS) && $(ZEPHYR_VENV)/bin/west update --narrow -o=--depth=1
	@touch $@

$(ZEPHYR_PY_DONE): $(ZEPHYR_WS_DONE)
	uv venv -q --allow-existing $(ZEPHYR_VENV)
	VIRTUAL_ENV=$(ZEPHYR_VENV) uv pip install -q -r $(ZEPHYR_WS)/zephyr/scripts/requirements-base.txt
	@touch $@

# ZEPHYR_BUILD takes the source directory, the board and the build directory.
ZEPHYR_BUILD = { $(ZEPHYR_ENV) cmake -S $(1) -B $(3) -GNinja -DBOARD=$(2) \
	-DZEPHYR_MODULES=$(ZEPHYR_WS)/modules/hal/cmsis_6 \
	-DCONFIG_COMPILER_WARNINGS_AS_ERRORS=y > $(3).log 2>&1 && \
	$(ZEPHYR_ENV) ninja -C $(3) >> $(3).log 2>&1 || { tail -20 $(3).log; exit 1; }; }

zephyr-check: $(ZEPHYR_PY_DONE)
	@mkdir -p $(ZEPHYR_OUT)
	@$(call ZEPHYR_BUILD,examples/zephyr,qemu_cortex_m3,$(ZEPHYR_OUT)/example)
	@echo "examples/zephyr: ok"
	@for t in $(ZEPHYR_TESTS); do for b in $(ZEPHYR_BOARDS); do \
	  board=$${b%%:*}; m=$${b#*:}; \
	  d=$(ZEPHYR_OUT)/$$(basename $$t)_$$(echo $$board | tr / _); \
	  $(call ZEPHYR_BUILD,$$t,$$board,$$d); \
	  timeout 10 $(ZEPHYR_QEMU) -machine $${m%%:*} -cpu $${m#*:} -nographic \
	    -serial mon:stdio -kernel $$d/zephyr/zephyr.elf > $$d.run 2>&1; \
	  tr -d '\r' < $$d.run | sed -n '/^ready/,/^done/p' | \
	    diff $$t/expected.txt - || { echo "$$t, $$board: unexpected output"; exit 1; }; \
	  echo "$$t, $$board: ok"; \
	done; done

.PHONY: zephyr-check
