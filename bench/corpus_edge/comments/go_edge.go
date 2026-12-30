// Package edge tests Go lexer cases.
package edge

/* Block comment
   spanning lines
*/
func Walk(xs []int) int {
    raw := `/* not a comment */
// also not a comment`
    esc := "quote \" // not a comment"
    r := '"'
    sum := len(raw) + len(esc) + int(r)
    for _, x := range xs {
        if x > 0 && x < 100 {
            sum += x
        } else if x < 0 || x == 999 {
            sum -= 1
        }
    }
    return sum
}
