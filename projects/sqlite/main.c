#include <stdio.h>

#include "config.h"

int helper(void);

int main(void) {
    printf("value=%d rows=%d\n", VALUE, helper());
    return 0;
}
