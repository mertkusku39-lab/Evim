#!/bin/bash
# Kart programini derler: bash esp32/derle.sh <arduino-cli yolu>   (esp32 cekirdegi 3.1.3)
set -e
cd "$(dirname "$0")"; O=/tmp/isi-derle; rm -rf $O
"$1" compile -b esp32:esp32:esp32:PartitionScheme=min_spiffs --output-dir $O isi-pompasi 2>&1 | grep -v "^Error init\|^Downloading"
mkdir -p hazir; cp $O/isi-pompasi.ino.bin hazir/program.bin; cp $O/isi-pompasi.ino.bootloader.bin hazir/bootloader.bin; cp $O/isi-pompasi.ino.partitions.bin hazir/partitions.bin
cp "$(find ~/.arduino15 -name boot_app0.bin | head -1)" hazir/boot_app0.bin
grep -oP '#define SURUM "\K\d+' isi-pompasi/program.cpp | tr -d '\n' > hazir/surum.txt; ls -la hazir
