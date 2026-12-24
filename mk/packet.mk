PACKET_INC = -I$(FLEXLIB)/arch -I$(FLEXLIB)/utils/include
PACKET_FU  = $(addprefix $(FLEXLIB)/utils/src/,fu_cobs.c fu_crc.c fu_crc_tab.c)

packet-check:
	@test -f "$(FLEXLIB)/flexutils.mk" || { echo "Pass the folder of flexlib as FLEXLIB=<path>."; exit 1; }
	@mkdir -p $(HOST_BUILD)
	$(HOST_CC) $(HOST_CFLAGS) $(PACKET_INC) -Itest/host -include test/host/test_trap.h \
		test/packet/main.c src/ftr_packet.c $(LIB_SRCS) $(PACKET_FU) -o $(HOST_BUILD)/test_packet
	./$(HOST_BUILD)/test_packet
	FTR_PACKETS=$(abspath $(HOST_BUILD)/test_packet) $(PYTHON) -B test/tools/test_link.py
	@for c in "$(CPU_m0)" "$(CPU_m3)" "$(CPU_m33)"; do \
		$(ARM_CC) $$c -mthumb $(LINT) $(PACKET_INC) src/ftr_packet.c || exit 1; \
	done
	$(ARM_CC) $(CPU_m3) -mthumb $(LINT) $(PACKET_INC) -DFTR_KEEP_LATEST src/ftr_packet.c

.PHONY: packet-check
