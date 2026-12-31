[ "$ARCH" = "arm64" ] || abort "! Only arm64 is supported (found: $ARCH)"
set_perm "$MODPATH/bin/orionctl" 0 0 0755
