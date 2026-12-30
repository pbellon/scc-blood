// Single-line comment
/// Doc comment line

/* Outer block comment
   /* Nested level 1
      /* Nested level 2 */
      still level 1
   */
   still outer
*/
fn classify(n: i32) -> &'static str {
    let s1 = "/* not a comment */ // also not";
    let s2 = "escaped \" quote /* still string */";
    let raw = r#"/* raw string comment */
// still inside raw string
"#;
    let ch = '/'; /* inline block comment */
    if n > 0 && n < 10 {
        match n {
            1 | 2 => s1,
            _ => raw,
        }
    } else if n == 0 || ch == '/' {
        s2
    } else {
        "other"
    }
}
