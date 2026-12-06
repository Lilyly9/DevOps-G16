#include <stdio.h>

#include "config.h"

int helper(void);

int main(void) {
    printf("value=%d edges=%d\n", VALUE, helper());
    return 0;
}
