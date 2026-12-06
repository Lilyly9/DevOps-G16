CFLAGS = -O3 -g3

OBJS = main.o helper.o sqlite3.o

app: $(OBJS)
	gcc $(CFLAGS) $(OBJS) -o app -lm -lpthread -ldl

sqlite3: shell.o sqlite3.o
	gcc $(CFLAGS) sqlite3.o shell.o -o sqlite3 -lm -lpthread -ldl

sqlite3-static: shell.o sqlite3.o
	gcc $(CFLAGS) -static sqlite3.o shell.o -o sqlite3-static -lm -lpthread -ldl

libsqlite3.a: sqlite3.o
	ar rcs libsqlite3.a sqlite3.o

libsqlite3.so: sqlite3.c
	gcc $(CFLAGS) -fPIC -shared sqlite3.c -o libsqlite3.so -lm -lpthread -ldl

main.o: main.c config.h
	gcc $(CFLAGS) -c main.c -o main.o

helper.o: helper.c sqlite3.h
	gcc $(CFLAGS) -c helper.c -o helper.o

sqlite3.o: sqlite3.c
	gcc $(CFLAGS) -c sqlite3.c -o sqlite3.o

shell.o: shell.c sqlite3.h
	gcc $(CFLAGS) -c shell.c -o shell.o

.PHONY: all clean test
all: app sqlite3 sqlite3-static libsqlite3.a libsqlite3.so

clean:
	rm -f app sqlite3 sqlite3-static app.exe sqlite3.exe main.o helper.o sqlite3.o shell.o libsqlite3.a libsqlite3.so

test: app
	sh tests/smoke.sh
