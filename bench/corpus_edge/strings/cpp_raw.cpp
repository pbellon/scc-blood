// C++ raw string literals
#include <string>
const char *r1 = R"delim(/* not a comment */
// still raw string
)delim";
const char *r2 = R"(// empty delim raw)";
int f(int x) {
    if (x > 0 || x < -10) return x;
    return 0;
}
