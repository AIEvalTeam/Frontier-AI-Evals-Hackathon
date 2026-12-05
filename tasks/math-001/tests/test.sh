#!/bin/bash
mkdir -p /logs/verifier

if [ "$(cat /output/answer.txt 2>/dev/null)" = "391" ]; then
    echo 1 > /logs/verifier/reward.txt
else
    echo 0 > /logs/verifier/reward.txt
fi
