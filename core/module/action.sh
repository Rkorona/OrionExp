#!/system/bin/sh
MODDIR=${0%/*}
DATA=/data/adb/orion_expansion
mkdir -p "$DATA" && chmod 700 "$DATA" || exit 1
"$MODDIR/bin/orionctl" diagnostics > "$DATA/diagnostics.json" || exit 1
cat "$DATA/diagnostics.json"
echo
echo "Saved to $DATA/diagnostics.json"
