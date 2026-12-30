// C# verbatim and doubled-quote strings
public class Demo {
    public string A = @"\"; // backslash is literal in verbatim string
    public string B = @"say ""hi"" // not a comment";
    public string C = "regular \" /* not comment */";
    public int Count(int n) => (n > 0 && n < 5) ? n : 0;
}
