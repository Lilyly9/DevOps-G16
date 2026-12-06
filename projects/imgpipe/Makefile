CFLAGS = -O0

imgpipe: main.o helper.o
	gcc $(CFLAGS) main.o helper.o -o imgpipe -lm

main.o: main.c config.h
	gcc $(CFLAGS) -c main.c -o main.o

helper.o: helper.c filter.h stb_image.h sample_image.h
	gcc $(CFLAGS) -c helper.c -o helper.o

.PHONY: clean test
clean:
	rm -f imgpipe imgpipe.exe main.o helper.o

test: imgpipe
	sh tests/smoke.sh
