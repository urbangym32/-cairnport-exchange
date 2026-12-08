#!/bin/bash
# print level + message of INFO/WARN/ERROR lines
sed 's/\x1b\[[0-9;]*m//g' "$1" | grep -E "^[0-9T:.-]+Z +(INFO|WARN|ERROR)" | grep -v "fee rate\|Falling back\|mempool" | sed -E 's/^([0-9T:.]+)[0-9]*Z +([A-Z]+).*\.rs:[0-9]+: /\1 \2 /' | cut -c1-260
