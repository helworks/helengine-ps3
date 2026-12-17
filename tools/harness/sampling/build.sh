#!/bin/bash
set -eu
cd "$(dirname "$0")"
gcc -O3 -std=gnu11 -Wall -Wextra -Werror -pthread sampler.c -o "${1:?absolute executable path}" \
  $(pkg-config --cflags --libs xext x11 libavcodec libavformat libavutil)
