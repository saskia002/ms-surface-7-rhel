#!/bin/sh
# The private archive inside the initramfs exists only on personalized media.
if getargbool 0 rd.romulus.live; then
    sl7_dir=/usr/lib/firmware/updates/qcom/x1e80100/microsoft
    if [ -f "$sl7_dir/qcadsp8380.mbn" ]; then
        mkdir -p "$NEWROOT$sl7_dir"
        cp -a "$sl7_dir/." "$NEWROOT$sl7_dir/"
    fi
    unset sl7_dir
fi
