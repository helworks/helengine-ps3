# Incremental deployment needs only the debug SELF and the unstripped ELF.
.PHONY: debug-edit
debug-edit:
	@: > phases
	$(STAMP)
	$(CXX) $(GAMEFLAGS) -Werror=invalid-pch -include prefix.hpp -c gameplay.cpp -o build/gameplay.o
	$(STAMP)
	$(CXX) $(FIXED) build/gameplay.o $(EXTRA) $(if $(filter 1,$(FULL)),$(LDFLAGS),$(MACHDEP)) $(LIBPSL1GHT_LIB) $(LIBS) -o $(ELF)
	$(STAMP)
	$(STRIP) $(ELF) -o $(SELF_STAGE)/$(TARGET).elf
	$(SPRX) $(SELF_STAGE)/$(TARGET).elf
	$(FSELF) $(SELF_STAGE)/$(TARGET).elf $(FAKE_SELF_OUT)
	$(STAMP)
