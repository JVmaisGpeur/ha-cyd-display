#!/bin/sh
# Build the host simulator. Usage: build.sh <repo> <lvgl> <arduinojson> <out>
set -e
REPO=$1; LV=$2; AJ=$3; OUT=$4
mkdir -p $OUT/obj
INC="-I$(dirname $0) -I$REPO/firmware/include -I$REPO/firmware/src -I$LV/.. -I$LV -I$AJ/src -DLV_CONF_INCLUDE_SIMPLE"
for f in $(find $LV/src -name '*.c') $REPO/firmware/src/fonts/*.c; do
  o=$OUT/obj/$(echo $f | md5sum | cut -c1-12).o
  [ -f $o ] || gcc -c -O1 -w $INC $f -o $o
done
g++ -std=c++17 -O1 -Wall -Wno-unused-parameter $INC -c $REPO/firmware/src/ui.cpp -o $OUT/ui.o
g++ -std=c++17 -O1 -w $INC -c $(dirname $0)/sim.cpp -o $OUT/sim.o
g++ $OUT/obj/*.o $OUT/ui.o $OUT/sim.o -o $OUT/cyd_sim
echo built $OUT/cyd_sim
