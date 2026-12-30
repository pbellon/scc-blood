# Nix comment
/* Nix block comment */
{
  script = ''
    # inside indented string
    echo ''${HOME}
    echo '''not closed'''
    echo ''\n
  '';
  ok = if true then 1 else 2;
}
