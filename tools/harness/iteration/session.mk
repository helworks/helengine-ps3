# The pinned PSL1GHT rules and native sources are those of the Core player.
SRC_ROOT := $(CURDIR)
BUILD_ROOT := build
GENERATED_CORE_ROOT := generated
MODE := Core
HELENGINE_DEFINES := -DHELENGINE_PS3_CLEAR_ONLY=0 -DHELENGINE_PS3_HAS_GENERATED_CORE=1 \
 -DHELENGINE_PS3_CORE_FAILURE_POINT=0 -DHELENGINE_PS3_FIXED_POSE=0 \
 -DHELENGINE_PS3_RUN_SECONDS=0 -DHELENGINE_PS3_FIXED_POSE_RADIANS=0.6f -DHELENGINE_PS3_FAILURE_POINT=0
include Makefile

CXXFLAGS := $(filter-out -g,$(CXXFLAGS)) -pipe
GENERATED_CXXFLAGS := $(filter-out -g,$(GENERATED_CXXFLAGS)) -pipe
GAMEFLAGS := $(filter-out -Wall -Wextra -O2 -include $(SRC_ROOT)/src/platform/ps3/Ps3NewlibMathCompat.hpp,$(GENERATED_CXXFLAGS)) -O0
FIXED := $(subst $(GENERATED_UNITY_OBJECT),build/engine.o,$(OBJECTS)) $(SHADER_OBJECTS)
EXTRA := $(if $(wildcard probe.cpp),build/probe.o)
STAMP = @awk '{print $$1}' /proc/uptime >> phases

.PHONY: fixed warm edit
fixed: verify-generated-core $(FIXED)
	printf '%s\n' $(FIXED) > build/objects.txt
	tar cf /slot/fixed.tar build/objects.txt $(FIXED) $(SHADER_HEADERS)

build/engine.o: engine.cpp $(SHADER_HEADERS)
	$(CXX) $(GENERATED_CXXFLAGS) -c $< -o $@

build/probe.o: probe.cpp
	$(CXX) $(CXXFLAGS) -c $< -o $@

warm: $(EXTRA)
	mkdir -p $(SELF_STAGE)
	$(CXX) $(GAMEFLAGS) -MMD -MF prefix.d -x c++-header prefix.hpp -o prefix.hpp.gch
	! grep -E '(generated|game)/(HarnessSceneComponent|HarnessState)\.(cpp|hpp)' prefix.d

# Keep the make_self and fself inputs separate from the symbol-bearing PPU ELF.
edit:
	@: > phases
	$(STAMP)
	$(CXX) $(GAMEFLAGS) -Werror=invalid-pch -include prefix.hpp -c gameplay.cpp -o build/gameplay.o
	$(STAMP)
	$(CXX) $(FIXED) build/gameplay.o $(EXTRA) $(if $(filter 1,$(FULL)),$(LDFLAGS),$(MACHDEP)) $(LIBPSL1GHT_LIB) $(LIBS) -o $(ELF)
	$(STAMP)
	$(STRIP) $(ELF) -o $(SELF_STAGE)/$(TARGET).elf
	$(SPRX) $(SELF_STAGE)/$(TARGET).elf
	$(SELF) $(SELF_STAGE)/$(TARGET).elf $(SELF_OUT)
	$(FSELF) $(SELF_STAGE)/$(TARGET).elf $(FAKE_SELF_OUT)
	$(STAMP)
