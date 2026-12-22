CFLAGS = -std=c11 -D_POSIX_C_SOURCE=200809L -Wall -Wextra -Wconversion -Werror -O2 -I../firmware
CHECKS = -fsanitize=address,undefined
SOURCES = device.c ../firmware/pump_control.c ../firmware/move_control.c
HEADERS = device.h ../firmware/pump_control.h ../firmware/move_control.h

fleet: fleet.c $(SOURCES) $(HEADERS)
	$(CC) $(CFLAGS) -o $@ fleet.c $(SOURCES) -lm

test: test_device
	./test_device

test_device: test_device.c $(SOURCES) $(HEADERS)
	$(CC) $(CFLAGS) $(CHECKS) -o $@ test_device.c $(SOURCES) -lm

clean:
	rm -f fleet test_device

.PHONY: test clean
