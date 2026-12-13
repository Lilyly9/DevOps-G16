#include <stddef.h>

#include "query.h"
#include "sqlite3.h"

static const char *SCHEMA =
    "CREATE TABLE t(x INTEGER);"
    "INSERT INTO t VALUES (1),(2),(3),(4);";

int helper(void) {
    sqlite3 *db = NULL;
    sqlite3_stmt *stmt = NULL;
    int rows = 0;

    if (sqlite3_open(":memory:", &db) != SQLITE_OK) {
        sqlite3_close(db);
        return -1;
    }
    if (sqlite3_exec(db, SCHEMA, NULL, NULL, NULL) != SQLITE_OK) {
        sqlite3_close(db);
        return -1;
    }
    if (sqlite3_prepare_v2(db, QUERY_SQL, -1, &stmt, NULL) != SQLITE_OK) {
        sqlite3_close(db);
        return -1;
    }
    while (sqlite3_step(stmt) == SQLITE_ROW) {
        rows++;
    }
    sqlite3_finalize(stmt);
    sqlite3_close(db);
    return rows;
}
