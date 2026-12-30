/* C multi-line header
 * second line
 */
#include <stdio.h>

// Line-spliced single-line comment \
int still_commented_out = 1;

int compute(int x, int y) {
    const char *a = "/* fake comment */ // fake";
    const char *b = "escaped \" // still string \\";
    char q = '"'; // trailing comment
    int acc = 0; /* start multiline
       continuation of comment
    */ acc += (x > 0 && y > 0) ? x : y;
    for (int i = 0; i < x; i++) {
        if (i == 2 || i == 4) {
            acc += (int)a[0] + (int)b[0] + (int)q;
        }
    }
    switch (acc) {
    case 0:
        return 1;
    default:
        return acc;
    }
}
