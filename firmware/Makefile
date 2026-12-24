CFLAGS = -std=c11 -Wall -Wextra -Wconversion -Werror
CHECKS = -fsanitize=address,undefined

test: test_pump test_move test_vision
	./test_pump
	./test_move
	./test_vision

test_pump: test_pump_control.c pump_control.c pump_control.h
	$(CC) $(CFLAGS) $(CHECKS) -o $@ test_pump_control.c pump_control.c

test_move: test_move_control.c move_control.c move_control.h
	$(CC) $(CFLAGS) $(CHECKS) -o $@ test_move_control.c move_control.c -lm

test_vision: test_vision.c vision.c vision.h vision_weights.h
	$(CC) $(CFLAGS) $(CHECKS) -O2 -o $@ test_vision.c vision.c -lm

# Needs clang. FUZZ_SECONDS=600 looks longer.
FUZZ_SECONDS ?= 60
fuzz: fuzz_order
	./fuzz_order -max_total_time=$(FUZZ_SECONDS) -max_len=80 -print_final_stats=1

fuzz_order: fuzz_order.c move_control.c move_control.h
	clang $(CFLAGS) $(CHECKS),fuzzer -fno-sanitize-recover=all -g -O1 -o $@ fuzz_order.c move_control.c -lm

clean:
	rm -f test_pump test_move test_vision fuzz_order

.PHONY: test fuzz clean
