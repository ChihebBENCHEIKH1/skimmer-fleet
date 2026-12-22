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

clean:
	rm -f test_pump test_move test_vision

.PHONY: test clean
