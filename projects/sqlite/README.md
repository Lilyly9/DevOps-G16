# sqlite

`sqlite` 是接入本课程 E12 双源码流程的真实上游项目：把 SQLite 3.46.1 官方 amalgamation（`sqlite3.c` 9.1 MB / 约 25 万行）编进课程 harness，程序在内存库里建表、查询并输出行数。

```sh
make app
./app
# value=1 rows=4
make test
```

`make all` 还会构建官方同名工具 `sqlite3`（shell.c）、静态库 `libsqlite3.a` 和共享库 `libsqlite3.so`。

## 结构

| 文件 | 作用 |
| --- | --- |
| `sqlite3.c` / `sqlite3.h` / `sqlite3ext.h` | 上游 amalgamation，未改动；来源见 `UPSTREAM.md` |
| `shell.c` | 上游命令行工具源码，构建为 `sqlite3` |
| `main.c` | 打印 `VALUE` 与 `helper()` 的行数 |
| `helper.c` | 用 SQLite C API 建表、查询、统计行数 |
| `config.h` | `VALUE` |
| `query.h` | 目标提交引入的查询语句头文件 |
| `Makefile` | 显式 `.o` 规则，`-O3 -g3 -flto` |

## E12 场景

目标提交让 `helper.c` 通过 `query.h` 取查询语句，但 `Makefile` 的 `helper.o` 规则没有声明 `query.h` 依赖，构建检查应报告 `MISSING(helper.o, query.h)`。补上依赖后把 `query.h` 的过滤条件从严改为宽，增量构建应重新编译并输出

```sh
./app
# value=1 rows=2
```

`e12-profile.json` 记录构建目标、预期输出和头文件变更。
