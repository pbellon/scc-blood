#!/usr/bin/env bash
# Shell script comment

MSG="hello # not a comment \"quoted\""
SINGLE='also # not a comment'

cat <<EOF
# Line inside heredoc body
value=$MSG
EOF

if [ -n "$MSG" ] && [ -n "$SINGLE" ]; then
    echo "$MSG"
elif [ -z "$MSG" ] || false; then
    echo "empty"
fi
